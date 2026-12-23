"""Private synthetic domains only. Signals target this suite's own children."""
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from codex_team_context import series_clock as clock, series_wake as w

CHILD = """
import os, signal, sys
from pathlib import Path
from codex_team_context import series_clock as clock, series_wake as w
root, mode, action, *args = sys.argv[1:]
original = clock.sample
calls = 0
def sample():
    global calls
    calls += 1
    if calls == 2 and mode == 'pause':
        os.kill(os.getpid(), signal.SIGSTOP)
    return original()
clock.sample = sample
try:
    result = w.run(Path(root), action, 'series01', *args)
except ValueError as error:
    result = dict(error=str(error))
if mode == 'crash' and result.get('sendNow'):
    os.kill(os.getpid(), signal.SIGKILL)
print(w.encode(result).decode())
"""


class ClockTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / 'domain'
        env = patch.dict(os.environ, CODEX_THREAD_ID='manager')
        env.start()
        self.addCleanup(env.stop)
        self.c = dict(team='test', epoch=1, goal='goal', revision=1, binding=1,
                      manager='manager', liaison='liaison', approval='approved',
                      expires=int(time.time())+90, clockPolicy=clock.POLICY)

    def start(self):
        self.permit = w.init(self.root, self.c)
        pack, msg = self.base/'pack', self.base/'msg'
        pack.write_bytes(w.encode(dict(event='series01', records=[dict(id=str(i)) for i in range(12)])))
        msg.write_text('series01 test')
        for p in (pack, msg):
            p.chmod(0o600)
        self.attempt = self.op('stage', pack, msg)['attempt']

    def op(self, action, *args, **kw):
        return w.run(self.root, action, 'series01', *args, **kw)

    def child(self, mode='', action='send', *args, actor='manager', expire=False):
        env = dict(HOME=str(self.base), TMPDIR=str(self.base), CODEX_THREAD_ID=actor,
                   PYTHONPATH=str(Path(__file__).resolve().parents[1]/'src'))
        with subprocess.Popen([sys.executable, '-BS', '-c', CHILD, self.root, mode, action, *args],
                              cwd=self.base, env=env, stdout=subprocess.PIPE) as p:
            try:
                if mode == 'pause':
                    _, status = os.waitpid(p.pid, os.WUNTRACED)
                    self.assertTrue(os.WIFSTOPPED(status))
                    self.assertEqual(os.WSTOPSIG(status), signal.SIGSTOP)
                    self.assertLess(time.time(), self.c['expires'])
                    time.sleep(self.c['expires']-time.time()+0.1 if expire else 0.1)
                    p.send_signal(signal.SIGCONT)
                out, _ = p.communicate(timeout=10)
            finally:
                if p.poll() is None:
                    p.kill()
            if mode == 'crash':
                self.assertEqual(p.returncode, -signal.SIGKILL)
                return
            self.assertEqual(p.returncode, 0)
            return w.parse(out)

    def phase(self):
        with sqlite3.connect(self.root/'events.db') as db:
            return w.parse(db.execute('SELECT body FROM events').fetchone()[0])['phase']

    @unittest.skipUnless(sys.platform == 'darwin', 'Mac clock')
    def test_stop_continue_and_same_run(self):
        self.start()
        first = self.child('pause')
        self.assertTrue(first['sendNow'])
        self.assertEqual(first['attempt'], self.attempt)
        self.assertFalse(self.child()['sendNow'])
        self.child('', 'bind', self.attempt, 'turn', 'proof')
        self.assertIn('wrong local actor', self.child('', 'claim')['error'])
        run = self.child('', 'claim', actor='liaison')['runId']
        self.assertEqual(run, self.child('', 'claim', actor='liaison')['runId'])
        data = dict(event='series01', expected={str(i):i for i in range(12)}, faults=[],
                    hypothesis='h', falsifier='f', comparison='c', proposal='p', verification='v')
        with patch.dict(os.environ, CODEX_THREAD_ID='liaison'):
            result = self.op('submit', run, data=data)
        self.assertEqual(self.op('freeze', 'turn', result['reportSHA256'], 'done', data=data)['completed'], 1)

    @unittest.skipUnless(sys.platform == 'darwin', 'Mac clock')
    def test_stop_continue_past_expiry(self):
        self.c['expires'] = int(time.time()) + 3
        self.start()
        self.assertEqual(self.child('pause', expire=True), {'error':'expired'})
        self.assertEqual(self.child(), {'error':'expired'})
        self.assertEqual(self.phase(), 'prepared')

    @unittest.skipUnless(sys.platform == 'darwin', 'Mac clock')
    def test_kill_restart_disable_and_approval(self):
        self.start()
        self.child('crash')
        again = self.child()
        self.assertEqual((again['attempt'], again['phase'], again['sendNow']),
                         (self.attempt, 'uncertain', False))
        self.assertNotIn('prompt', again)
        p = self.root/'permit.json'
        p.write_bytes(w.encode(dict(self.c, approval='other')))
        self.assertEqual(self.child(), {'error':'permit changed'})
        p.write_bytes(w.encode(self.c))
        (self.root/'PAUSED').touch()
        self.assertEqual(self.child(), {'error':'disabled'})
        (self.root/'PAUSED').unlink()
        (self.root/'REVOKED').touch()
        self.assertEqual(self.child('', 'bind', self.attempt, 'turn', 'proof'), {'error':'disabled'})
        self.assertEqual(self.phase(), 'uncertain')

    def test_simulated_sleep_rollback_reboot(self):
        boot = '12345678-1234-1234-1234-123456789abc'
        wall = time.time_ns()
        tick = 100 * clock.NS
        def sample(seconds, elapsed, identity=boot):
            t = tick + elapsed * clock.NS
            return identity, wall + seconds * clock.NS, t, t
        with patch.object(clock, 'sample', return_value=sample(0,0)) as mock:
            self.start()
            mock.return_value = sample(15,15)
            self.assertEqual(self.op('status')['attempt'], self.attempt)
            for bad in (sample(14,16), sample(14,14), sample(16,14), sample(16,30),
                        sample(16,16,''), sample(91,91), sample(91,16)):
                mock.return_value = bad
                self.assertRaises(ValueError, self.op, 'send')
            mock.return_value = sample(16,16)
            mock.side_effect = [sample(16,16), sample(16,16), sample(16,100)]
            self.assertRaisesRegex(ValueError, 'expired', self.op, 'send')
            self.assertEqual(self.phase(), 'uncertain')
            mock.side_effect = None
            self.assertFalse(self.op('send')['sendNow'])

    def test_mark_damage_preserves_unknown(self):
        with patch.object(clock, 'sample', return_value=('12345678-1234-1234-1234-123456789abc',
                                                        time.time_ns(), 10, 10)):
            self.start()
            self.assertTrue(self.op('send')['sendNow'])
            with sqlite3.connect(self.root/'events.db') as db:
                mark = w.parse(db.execute('SELECT mark FROM clock').fetchone()[0])
                mark['last'][0] += 1
                db.execute('UPDATE clock SET mark=?', (w.encode(mark),))
            self.assertRaisesRegex(ValueError, 'clock mark changed', self.op, 'send')
            self.assertEqual(self.phase(), 'uncertain')

    def test_explicit_only_and_missing_evidence(self):
        self.assertRaises(ValueError, w.init, self.root, dict(self.c, clockPolicy=None))
        with patch.object(clock, 'sample', return_value=('12345678-1234-1234-1234-123456789abc',
                                                        time.time_ns(), 10, 10)):
            self.start()
            with sqlite3.connect(self.root/'events.db') as db:
                original = db.execute('SELECT anchor FROM clock').fetchone()[0]
                self.assertEqual(w.parse(original)['permit'], self.permit['permitSHA256'])
                db.execute('UPDATE clock SET anchor=?', (original+b' ',))
            self.assertRaisesRegex(ValueError, 'anchor', self.op, 'send')
            with sqlite3.connect(self.root/'events.db') as db:
                db.execute('DROP TABLE clock')
            self.assertRaisesRegex(ValueError, 'policy', self.op, 'send')
            del self.c['clockPolicy']
            (self.root/'permit.json').write_bytes(w.encode(self.c))
            self.assertRaisesRegex(ValueError, 'permit', self.op, 'send')

    def test_original_domain(self):
        del self.c['clockPolicy']
        with patch.object(clock, 'sample', side_effect=AssertionError):
            self.start()
            self.assertEqual(self.op('status')['envelope']['scope'], w.sha(w.encode(self.c)))
            with sqlite3.connect(self.root/'events.db') as db:
                self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='clock'").fetchone())
            (self.root/'permit.json').write_bytes(w.encode(dict(self.c, clockPolicy=clock.POLICY)))
            self.assertRaisesRegex(ValueError, 'policy', self.op, 'send')
