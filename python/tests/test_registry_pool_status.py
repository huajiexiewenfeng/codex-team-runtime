"""Synthetic linked E04 team; real registry adapter, no native dispatch."""
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from codex_team_context import runtime_link
from codex_team_context.core import ContextError
from codex_team_context.dispatch import DispatchService
from codex_team_context.team_registry import TeamRegistry, initialize_registry

ROOT = Path(__file__).resolve().parents[2]
NODE = Path(shutil.which('node')).resolve()
LIMIT = 4 * 1024 * 1024


def fixture(directory):
    # Reuse only the pure fixture builders, as in test_worker_tools_unittest.
    ns = dict(globals())
    for file, names in [('test_registry_cutover.py', ('legacy_bytes', 'adoption_request')),
                        ('test_dispatch.py', ('dispatch_team',))]:
        tree = ast.parse(Path(__file__).with_name(file).read_text('utf8'))
        tree.body = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name in names]
        for f in tree.body:
            f.decorator_list = []
        exec(compile(tree, file, 'exec'), ns)
        ns['cutover'] = SimpleNamespace(**ns)
    try:
        registry, path, state, _, request = ns['dispatch_team'](directory)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(exc.stderr) from None
    if DispatchService(registry).handle(request).get("sendNow") is not True:
        raise AssertionError("Synthetic dispatch preparation failed")  # No native send.
    return registry, path, state


def encode(state):
    return (json.dumps(state, ensure_ascii=False, separators=(',', ':'))+'\n').encode()


def expand(state, kind, size):
    for i in range(360):
        key = 'extra-' + str(i)
        event = dict(id=key, actor='manager', at=state['updatedAt'], type=kind,
                     source=dict(kind='manual', ref='x'))
        if kind == 'openRound':
            event['roundId'] = key
            state['rounds'].append(dict(state['rounds'][0], id=key))
        state['events'].append(event)
    state['version'] = state['reporting']['intentVersion'] = len(state['events'])
    missing = size - len(encode(state))
    for event in state['events'][-360:]:
        letters = min(3998, missing // 3)
        tail = min(3999-letters, missing-3*letters)
        event['source']['ref'] += '测'*letters + 'x'*tail
        missing -= 3*letters + tail
    return encode(state)


class PoolStatus(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.reg, self.path, self.state = fixture(self.root)
        self.raw = self.state.read_bytes()

    def read(self):
        return self.reg.read('fixture-host', 'fixture-manager')

    def pool(self, actor='fixture-manager'):
        return self.reg.manage('fixture-host', actor, dict(action='pool_status', team_id='legacy-team'))

    def snapshot(self):
        return {p: (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest())
                for p in self.root.rglob('*') if p.is_file()}

    def test_boundary(self):
        for kind, size in [('small', len(self.raw)), ('reports', LIMIT-1),
                           ('reports', LIMIT), ('reports', LIMIT+1), ('openRound', LIMIT+4096)]:
            with self.subTest(kind=kind, size=size):
                raw = self.raw if kind == 'small' else expand(json.loads(self.raw), kind, size)
                self.assertEqual(len(raw), size)
                self.state.write_bytes(raw)
                before = self.snapshot()
                req = dict(action='inspect', state=json.loads(raw), statePath=str(self.state))
                if size > LIMIT:
                    with self.assertRaisesRegex(ContextError, 'exceeded 4 MiB'):
                        runtime_link.invoke_adapter(NODE, ROOT, req)
                else:
                    self.assertEqual(runtime_link.invoke_adapter(NODE, ROOT, req), req['state'])
                start = time.monotonic()
                self.assertEqual(self.read()['member']['memberId'], 'manager')
                print(kind, size, 'read OK', flush=True)
                try:
                    status = self.pool()
                    self.assertEqual((status["teamId"], status["available"]), ("legacy-team", 10))
                    print('pool OK; pair ms', round(1000*(time.monotonic()-start)))
                finally:
                    self.assertEqual(before, self.snapshot())

    def reject(self, call, code):
        before = self.snapshot()
        with self.assertRaises(ContextError) as error:
            call()
        self.assertEqual(error.exception.code, code)
        self.assertEqual(self.snapshot(), before)

    def test_receipt(self):
        version = json.loads(self.raw)['version']
        proof = dict(teamId='legacy-team', version=version, phase='active')
        for bad in (None, [], {}, dict(proof, extra=1), dict(proof, version=version+1),
                    dict(proof, version=float(version)), dict(proof, teamId='other'),
                    dict(proof, phase='prepared'), dict(proof, phase=None),
                    dict(proof, version=str(version)), dict(teamId='legacy-team', version=version)):
            for call in (self.read, self.pool):
                with patch.object(runtime_link, 'invoke_adapter', return_value=bad) as invoke:
                    self.reject(call, 'RUNTIME_FAILED')
                    invoke.assert_called_once()
                    req = invoke.call_args.args[2]
                    self.assertEqual(req, dict(action='inspect_read', state=json.loads(self.raw),
                                               statePath=str(self.state)))
        for value, fake in ((1, True), (0, False), (True, 1)):
            with patch.object(runtime_link, 'invoke_adapter', return_value=dict(proof, version=fake)):
                self.state.write_bytes(encode(dict(json.loads(self.raw), version=value)))
                for call in (self.read, self.pool):
                    self.reject(call, 'RUNTIME_FAILED')

    def test_corruption_and_role(self):
        for actor in ('fixture-worker', 'unknown'):
            self.reject(lambda: self.pool(actor), 'MANAGER_REQUIRED')
        self.state.write_bytes(self.raw.replace(b'legacy-team', b'\xff', 1))
        self.reject(self.pool, 'STATE_CORRUPT')
        state = json.loads(self.raw)
        state['events'][1]['id'] = state['events'][0]['id']
        self.state.write_bytes(encode(state))
        self.reject(self.pool, 'RUNTIME_REJECTED')
        state = json.loads(self.raw)
        state['registry']['registryPath'] = str(self.root/'other.json')
        self.state.write_bytes(encode(state))
        self.reject(self.pool, 'RUNTIME_LINK_MISMATCH')
        self.state.write_bytes(self.raw)
        for kind in ('op', 'brief'):
            obj = next(self.root.rglob(kind+'-*.json'))
            data = obj.read_bytes()
            obj.write_bytes(b'{}')
            self.reject(self.pool, 'RUNTIME_REJECTED')
            obj.unlink()
            self.reject(self.pool, 'RUNTIME_REJECTED')
            obj.write_bytes(data)
        status = self.pool()
        self.assertEqual((status["teamId"], status["available"]), ("legacy-team", 10))

    def test_locks_and_receipt(self):
        with runtime_link.state_locked(self.state):
            start = time.monotonic()
            self.reject(self.pool, 'STATE_BUSY')
            print('lock wait ms', round((time.monotonic()-start)*1000))
        original = runtime_link.invoke_adapter

        def observe(node, root, req):
            for path in (self.path, self.state):
                self.assertTrue(Path(str(path)+'.lock').exists())
            self.assertEqual(req['action'], 'inspect_read')
            proof = original(node, root, req)
            self.assertEqual(proof, dict(teamId='legacy-team', version=json.loads(self.raw)['version'],
                                         phase='active'))
            return proof

        with patch.object(runtime_link, 'invoke_adapter', side_effect=observe):
            self.assertEqual(self.pool()['teamId'], 'legacy-team')

    def test_write_boundary(self):
        status = self.pool()
        req = dict(action='reserve_dynamic', operation_id='one', team_id='legacy-team',
                   expected_revision=status['teamRevision'], expected_pool_revision=status['poolRevision'],
                   authorization_ref='synthetic', team_short_name='Test')

        def reserve():
            return self.reg.manage('fixture-host', 'fixture-manager', req)

        with patch.object(runtime_link, 'invoke_adapter', wraps=runtime_link.invoke_adapter) as invoke:
            self.state.write_bytes(expand(json.loads(self.raw), 'reports', LIMIT+1))
            self.reject(reserve, 'RUNTIME_FAILED')
            self.state.write_bytes(self.raw)
            first, replay = reserve(), reserve()
            self.assertEqual(first["reservationId"], replay["reservationId"])
            self.assertTrue(first["newReservation"] and replay["replay"])
            self.assertEqual([c.args[2]['action'] for c in invoke.call_args_list], ['inspect']*3)
        self.assertEqual(self.pool()['reserved'], 1)

    def test_prepared(self):
        state = json.loads(self.raw)
        state['registry'].update(phase='prepared', teamRevision=0, readyMemberIds=[])
        state['version'] = state['registry']['sourceVersion']
        state['events'] = state['events'][:state['version']]
        state['updatedAt'] = state['events'][-1]['at']
        state.update(tasks=[], rounds=[])
        state['reporting'].update(intentVersion=0, desired='stopped')
        self.state.write_bytes(encode(state))
        self.reject(self.pool, 'MIGRATION_PENDING')
