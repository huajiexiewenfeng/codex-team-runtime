import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

from codex_team_context import series_wake as w

SRC=Path(__file__).resolve().parents[2]/'python/src'


class TestSeries(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.db=self.base/'db'
        self.msg=self.base/'msg'
        self.pack=self.base/'pack'
        self.msg.write_text('series01 fixture')
        self.pack.write_bytes(w.encode(dict(event='series01',rules='test',
                                            records=[dict(id=str(i)) for i in range(12)])))
        for p in (self.msg,self.pack):
            p.chmod(0o600)
        env=patch.dict(os.environ,CODEX_THREAD_ID='manager')
        env.start()
        self.addCleanup(env.stop)
        self.exp=int(time.time())+300
        w.init(self.db,dict(team='test',goal='goal',epoch=2,revision=1,manager='manager',
                            liaison='liaison',binding=1,expires=self.exp,approval='approved'))
        self.stage=self.op('stage',self.pack,self.msg)

    def op(self,action,*args,**kw):
        return w.run(self.db,action,'series01',*args,**kw)

    def process(self,action,kill=False):
        code="""
import sys,os
from pathlib import Path
from codex_team_context import series_wake as w
r=w.run(Path(sys.argv[1]),sys.argv[2],'series01')
if sys.argv[3]=='kill':os.kill(os.getpid(),9)
print(w.encode(r).decode())
"""
        return subprocess.run([sys.executable,'-B','-c',code,self.db,action,'kill' if kill else 'read'],
            env=dict(PYTHONPATH=str(SRC),HOME=str(self.base),TMPDIR=str(self.base),
                     CODEX_THREAD_ID=os.environ['CODEX_THREAD_ID']),cwd=self.base,
            capture_output=True,check=False,timeout=20)

    def test_crash_and_race(self):
        self.assertEqual(self.process('status',True).returncode,-9)
        with ThreadPoolExecutor(4) as pool:
            replies=list(pool.map(lambda _:w.parse(self.process('send').stdout), range(4)))
        self.assertEqual(sum(x['sendNow'] for x in replies),1)
        self.assertEqual({x['attempt'] for x in replies},{self.stage['attempt']})
        self.op('bind',self.stage['attempt'],'turn','native')
        with patch.dict(os.environ,CODEX_THREAD_ID='liaison'):
            with ThreadPoolExecutor(4) as pool:
                runs=list(pool.map(lambda _:w.parse(self.process('claim').stdout)['runId'],range(4)))
            self.assertEqual(len(set(runs)),1)
            self.assertEqual(self.process('claim',True).returncode,-9)
            self.assertEqual(self.op('claim')['runId'],runs[0])
            self.assertRaises(ValueError,self.op,'submit','stale',data={})
        self.assertFalse(self.op('send')['sendNow'])

    def test_uncertain(self):
        self.assertEqual(self.process('send',True).returncode,-9)
        self.assertEqual(self.op('status')['phase'],'uncertain')
        self.assertFalse(self.op('send')['sendNow'])
        self.assertRaises(ValueError,self.op,'bind','bad','turn','proof')
        self.op('bind',self.stage['attempt'],'turn','proof')
        self.assertRaises(ValueError,self.op,'bind',self.stage['attempt'],'other','proof')
        self.op('stop','failed')
        self.assertEqual(self.op('status')['failedAt'],'bound')
        with patch.dict(os.environ,CODEX_THREAD_ID='liaison'):
            self.assertRaises(ValueError,self.op,'claim')

    def test_expiry_revocation(self):
        self.assertRaises(ValueError,self.op,'claim')
        with patch.object(w.time,'time',return_value=self.exp):
            self.assertRaisesRegex(ValueError,'expired',self.op,'send')
        self.op('send')
        self.op('bind',self.stage['attempt'],'turn','proof')
        with patch.dict(os.environ,CODEX_THREAD_ID='liaison'):
            run=self.op('claim')['runId']
            with patch.object(w.time,'time',return_value=self.exp+10):
                self.assertRaisesRegex(ValueError,'expired',self.op,'submit',run,data={})
            (self.db/'REVOKED').touch()
            self.assertRaisesRegex(ValueError,'disabled',self.op,'claim')

    def test_conflict_and_gap(self):
        self.assertEqual(self.stage,self.op('stage',self.pack,self.msg))
        self.pack.write_bytes(self.pack.read_bytes()+b' ')
        self.assertRaisesRegex(ValueError,'conflict',self.op,'stage',self.pack,self.msg)
        self.pack.write_bytes(self.pack.read_bytes().replace(b'series01',b'series02'))
        self.msg.write_text('series02')
        self.assertRaisesRegex(ValueError,'prefix',w.run,self.db,'stage','series02',self.pack,self.msg)
        p=self.db/'permit.json'
        p.write_bytes(p.read_bytes().replace(b'"epoch":2',b'"epoch":3'))
        self.assertRaisesRegex(ValueError,'permit changed',self.op,'send')
