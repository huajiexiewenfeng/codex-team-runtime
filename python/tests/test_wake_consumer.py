"""Deterministically replace a synthetic linked state just before publication."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_wake as fixture
from codex_team_context import discovery as ds
from codex_team_context.wake_consumer import consume_checked


class Consumer(unittest.TestCase):
    def setUp(self):
        case = self.case = fixture.TestWake()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.emit()
        case.w.operator('intent', case.q)
        r = case.w.operator('status')
        self.expected = dict(event=dict(eventId=case.spec['eventId'], payloadHash=r['payloadHash']),
                             attempt=r['intent']['attempt'])
        self.state = Path(case.cfg['statePath'])
        self.message = case.root / 'message.txt'
        self.message.write_text('fixture')
        self.registry = Path(case.cfg['registry'])
        self.ledger = self.registry.with_name(self.registry.name+'.discovery') / ds.digest(
            [case.cfg['registryId'],case.cfg['teamId']]) / 'wake-v1.json'
        os.environ['CODEX_THREAD_ID'] = fixture.LIAISON
        self.calls = 0

    def replace(self):
        program = """
import {readState,transact} from %s;
import {execFileSync} from 'node:child_process';
const path=process.argv[1],options={python:process.argv[2],
  execFile:(py,args,opts)=>({stdout:execFileSync(py,['-IB','-c',
    'import sys;sys.path.insert(0,sys.argv.pop(1));from codex_team_context.runtime_link import main;sys.exit(main())',
    process.argv[3],...args.slice(5)],opts)})};
const s=await readState(path,options);
const id='ordinary-'+s.version;
const event={id,type:'openRound',roundId:id,title:id,actor:'manager',
             at:new Date().toISOString(),source:{kind:'fixture',ref:'ordinary'}};
await transact(path,s.version,event,options);
""" % json.dumps((fixture.ROOT/'src/store.mjs').as_uri())
        subprocess.run([fixture.NODE,'--input-type=module','-e',program,self.state,sys.executable,
                        fixture.ROOT/'python/src'],
                       check=True,timeout=10)
        self.assertEqual(json.loads(self.state.read_bytes())['events'][-1]['type'],'openRound')

    def inject(self, count=1, extra=None):
        original = ds.save
        def before_publish(file, fd, state, validate):
            self.calls += 1
            if self.calls <= count:
                self.replace()
                if extra:
                    extra()
            original(file, fd, state, validate)
        return patch.object(ds,'save',before_publish)

    def consume(self, method='claim', q=None):
        return consume_checked(self.case.w,method,q or {},'native',self.expected,
                               [self.message],lambda: None)

    def test_old_rejects_new_rechecks_once(self):
        raw = self.ledger.read_bytes()
        with self.inject(), self.assertRaisesRegex(ds.Denied,'snapshot changed'):
            self.case.w.consume('claim',{},'native',self.expected)
        self.assertEqual(self.ledger.read_bytes(),raw)
        for method in ('claim','submit'):
            self.calls = 0
            q = {} if method=='claim' else fixture.submission(run)
            with self.inject():
                reply = self.consume(method,q)
            self.assertEqual(self.calls,2)
            self.assertEqual(reply.pop('recovery')['rechecks'],1)
            self.assertEqual(reply,self.consume(method,q))
            run = reply['runId']
        r = json.loads(self.ledger.read_bytes())['state']['entries']['trigger1']
        self.assertEqual([x['method'] for x in r['audit']],
                         ['arm','event','intent','claim','submit'])

    def test_second_change_stops(self):
        raw = self.ledger.read_bytes()
        with self.inject(2), self.assertRaisesRegex(ds.Denied,'snapshot changed'):
            self.consume()
        self.assertEqual(self.calls,2)
        self.assertEqual(self.ledger.read_bytes(),raw)

    def test_other_drift_never_retries(self):
        for path in [self.message,self.case.config,self.case.permit,self.registry,
                     self.ledger.with_name('control.json'),self.ledger]:
            with self.subTest(path=path.name):
                self.case.w = fixture.Wake(self.case.config, self.case.permit)
                self.calls = 0
                with self.inject(extra=lambda:os.utime(path,None)), self.assertRaises(ds.Denied):
                    self.consume()
                self.assertEqual(self.calls,1)

    def test_unknown_storage(self):
        with patch.object(ds,'save',side_effect=OSError('unknown')) as save:
            self.assertRaises(OSError,self.consume)
            save.assert_called_once()

    def test_revoked(self):
        fixture.front.Operator(str(self.case.config)).call('revoke',{})
        with patch.object(ds,'save') as save:
            self.assertRaises(ds.Denied,self.consume)
            save.assert_not_called()


if __name__=='__main__':
    unittest.main(verbosity=2)
