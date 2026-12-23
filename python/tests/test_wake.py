"""Offline synthetic teams. Neither the native reader nor any transport is imported."""
import ast
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from codex_team_context import discovery as ds, discovery_front as front
from codex_team_context import proposal_front, research_front
from codex_team_context.team_registry import TeamRegistry, initialize_registry
from codex_team_context.wake import Wake

ROOT = Path(__file__).resolve().parents[2]
NODE = Path(shutil.which("node")).resolve()
MANAGER = "fixture-manager"
LIAISON = "fixture-liaison"
DATA = dict(legend=dict(a="sample count"), records=[dict(ref="s1", a=1), dict(ref="s2", a=0)])
PLAN = dict(template="binary-rate-v1", question="test", hypothesis="greater", alternative="lower",
            falsifier="below", baseline="same", direction="A>B", minKnown=1, minGapBps=100)


def setup_team(root):
    tree = ast.parse((ROOT/"python/tests/test_registry_cutover.py").read_text())
    defs = [n for n in tree.body if isinstance(n, ast.FunctionDef)
            and n.name in ("legacy_bytes", "adoption_request")]
    ns = dict(ROOT=ROOT, NODE=NODE, json=json, hashlib=hashlib, subprocess=subprocess, Path=Path)
    exec(compile(ast.Module(body=defs, type_ignores=[]), "offline", "exec"), ns)
    state = root/".team/state.json"
    state.parent.mkdir()
    raw = ns["legacy_bytes"]().replace(b'"fixture-host"', b'"local"')
    state.write_bytes(raw)
    registry = root/"registry.json"
    initialize_registry(registry)
    store = TeamRegistry(registry_path=registry, node_executable=NODE, runtime_root=ROOT)
    store.manage("local", MANAGER, ns["adoption_request"](state, raw))
    cfg = dict(registry=str(registry), node=str(NODE), statePath=str(state), runtimeRoot=str(ROOT),
               teamId="legacy-team", managerTurn="manager-before", liaisonTurn="liaison-before",
               proof="synthetic", epoch=0)
    for role in ("manager", "liaison"):
        cap = store.read("local", "fixture-"+role)
        cfg[role] = dict(memberId=role, **cap["member"]["binding"])
        cfg["registryId"] = cap["registryId"]
        result = store.manage("local", MANAGER, dict(action="confirm_ready", operation_id="ready-"+role,
                               team_id="legacy-team", member_id=role, expected_revision=cap["team"]["revision"],
                               receipt=cap["onboardingReceipt"], evidence_ref="synthetic"))
        cfg["teamRevision"] = result["teamRevision"]
    file = root/"operator.json"
    file.write_bytes(ds.encode(cfg))
    file.chmod(0o600)
    now = int(time.time())
    grant = dict(goal=dict(id="G1-P01", intent="improve", metric="accuracy", floor="no misses",
                           stop="user"), revision=1, expires=now+1200, due=now+600,
                 review=True, confirmation="fixture")
    cfg["epoch"] = front.Operator(str(file)).call("grant", grant)["epoch"]
    file.write_bytes(ds.encode(cfg))
    return file, cfg


def submission(run):
    return dict(runId=run, plan=PLAN, groupRule="first vs second", valueRule="count",
                rows=[dict(ref="s1", group="A", value=1), dict(ref="s2", group="B", value=0)],
                verdict="unknown", reason="small", next="new data", refs=["s1"])


class TestWake(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.config, self.cfg = setup_team(self.root)
        self.files = {p:p.read_bytes() for p in (Path(self.cfg["registry"]), Path(self.cfg["statePath"]))}
        self.permit = self.root/"permit.json"
        self.spec = dict(eventId="trigger1", approval="test", source="synthetic", expires=int(time.time())+600,
                         goal="G1-P01", revision=1, epoch=1, teamId="legacy-team",
                         configHash=ds.digest(self.cfg), messageHash="a"*64)
        self.permit.write_bytes(ds.encode(self.spec))
        self.permit.chmod(0o600)
        env = patch.dict(os.environ, CODEX_THREAD_ID=MANAGER)
        env.start()
        self.addCleanup(env.stop)
        self.w = Wake(self.config, self.permit)
        self.q = dict(messageHash="a"*64, idleTurn=self.cfg["liaisonTurn"])

    def tearDown(self):
        for p,raw in self.files.items():
            self.assertEqual(p.read_bytes(),raw)

    def emit(self):
        self.w.operator("arm")
        self.w.operator("event",DATA)

    def test_off_expiry_pause_and_binding(self):
        self.assertRaises(ds.Denied,self.w.operator,"event",DATA)
        self.emit()
        with patch.object(front.Operator,"clock",return_value=self.spec["expires"]):
            self.assertRaisesRegex(ds.Denied,"expired",self.w.operator,"intent",self.q)
        self.assertRaises(ds.Denied,self.w.operator,"intent",dict(self.q,messageHash="b"*64))
        bad = dict(self.cfg,liaison=dict(self.cfg["liaison"],revision=2))
        path = self.root/"bad"
        path.write_bytes(ds.encode(bad))
        path.chmod(0o600)
        permit = self.root/"bad-permit"
        permit.write_bytes(ds.encode(dict(self.spec,configHash=ds.digest(bad))))
        permit.chmod(0o600)
        self.assertRaises(ds.Denied,Wake(path,permit).operator,"status")
        front.Operator(str(self.config)).call("pause",{})
        self.assertRaises(ds.Denied,self.w.operator,"intent",self.q)

    def test_once_and_unknown(self):
        self.emit()
        self.w.operator("event",DATA)
        self.assertRaises(ds.Denied,self.w.operator,"event",dict(DATA,legend=dict(a="changed")))
        def race(_):
            try:
                return Wake(self.config,self.permit).operator("intent",self.q)["sendNow"]
            except (ds.Denied, BlockingIOError):
                return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(race,range(2))),1)
        attempt=self.w.operator("status")["intent"]["attempt"]
        result=dict(attempt=attempt,outcome="unknown",evidence="unknown")
        self.w.operator("return",result)
        self.w.operator("return",result)
        self.assertRaises(ds.Denied,self.w.operator,"return",dict(result,outcome="cli-zero"))
        self.assertFalse(self.w.operator("intent",self.q)["sendNow"])
        self.assertNotIn("claim",self.w.operator("status"))

    def test_interrupted_after_commit(self):
        self.emit()
        program = """
import os,sys,json
from codex_team_context.wake import Wake
w=Wake(*sys.argv[1:])
r=w.operator('intent',json.loads(sys.stdin.read()))
if r['sendNow']:os._exit(23)
print(json.dumps(r))
"""
        def fresh():
            return subprocess.run([sys.executable,"-B","-c",program,self.config,self.permit],
                cwd=self.root, input=json.dumps(self.q), text=True,capture_output=True, timeout=30,
                env=dict(HOME=str(self.root),TMPDIR=str(self.root),CODEX_THREAD_ID=MANAGER,
                         PYTHONPATH=str(ROOT/"python/src")))
        self.assertEqual(fresh().returncode,23)
        for _ in range(2):
            self.assertFalse(json.loads(fresh().stdout)["sendNow"])
        self.assertNotIn("transport",self.w.operator("status"))

    def test_revoked_in_flight(self):
        self.emit()
        self.w.operator("intent",self.q)
        with patch.dict(os.environ,CODEX_THREAD_ID=LIAISON):
            claimed=self.w.consume("claim",{},"new")
            front.Operator(str(self.config)).call("revoke",{})
            self.assertRaises(ds.Denied,self.w.consume,"submit",submission(claimed["runId"]),"new")
            self.assertRaises(ds.Denied,self.w.consume,"claim",{},"new")

    def test_turn_and_mapping(self):
        self.emit()
        self.w.operator("intent",self.q)
        self.assertRaises(ds.Denied,self.w.consume,"claim",{},"new")
        with patch.dict(os.environ,CODEX_THREAD_ID=LIAISON):
            self.assertRaises(ds.Denied,self.w.operator,"status")
            self.assertRaises(ds.Denied,self.w.consume,"claim",{},self.cfg["liaisonTurn"])
            first=self.w.consume("claim",{},"new")
            self.assertEqual(first,Wake(self.config,self.permit).consume("claim",{},"new"))
            self.assertRaises(ds.Denied,self.w.consume,"claim",{},"late")
            q=submission(first["runId"])
            self.assertRaises(ds.Denied,self.w.consume,"submit",q,"late")
            self.assertRaises(ds.Denied,self.w.consume,"submit",dict(q,refs=["other"]),"new")
            receipt=self.w.consume("submit",q,"new")
            self.assertEqual(receipt,self.w.consume("submit",q,"new"))
            self.assertRaises(ds.Denied,self.w.consume,"submit",dict(q,reason="different"),"new")
        self.assertRaises(ds.Denied,self.w.operator,"project",dict(approval="test"))
        verify=dict(turn="new",proof="verified",submissionHash=receipt["submissionHash"])
        self.assertRaises(ds.Denied,self.w.operator,"confirm",dict(verify,turn="other"))
        self.w.operator("confirm",verify)
        package=self.w.operator("project",dict(approval="study"))
        path=self.root/"package.json"
        path.write_bytes(ds.encode(package))
        path.chmod(0o600)
        self.assertRaises(ds.Denied,self.w.link,path)
        def study(method,request):
            return research_front.run(str(self.config),str(path),method,request)
        attempt=study("freeze",q["plan"])["attempt"]
        study("check",dict(attempt=attempt))
        study("decide",dict(attempt=attempt,**{k:q[k] for k in ("verdict","reason","refs","next")}))
        self.assertEqual(self.w.link(path)["attempt"],attempt)
        self.assertRaises(ds.Denied,self.w.link,path,True)
        proposal=proposal_front.run(str(self.config),str(path),"propose",dict(
            op="example",attempt=attempt,version=1,title="trial",scope="local",criteria="check",
            risk="unknown",change="example",refs=["s1"]))
        self.assertEqual(self.w.link(path,True)["proposalId"],proposal["proposalId"])
        self.assertEqual(self.w.operator("status")["proposalId"],proposal["proposalId"])


if __name__=="__main__":
    unittest.main()
