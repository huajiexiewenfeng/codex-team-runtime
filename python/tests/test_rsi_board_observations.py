"""Synthetic files only. Exercise the board's config and snapshot, no server."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import rsi_board_data as board


def sha(value):
    return hashlib.sha256(value).hexdigest()


def put(path,**values):
    path.write_text(json.dumps(values))
    path.chmod(0o600)
    return sha(path.read_bytes())


class Observations(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.cfg=self.root/"config.json"
        reg=self.root/"registry.json"
        put(reg,teams=[dict(id="demo",name="Demo")])
        put(self.cfg,runtimeTeam="demo",registry=str(reg),port=18999,window=str(self.root))
        self.turns={r:sha(r.encode()) for r in ("ceo","liaison","manager","worker","dynamic")}

    def make(self,n=1,first="ceo",status="direct",advance=True):
        p=self.root/"events"/f"{n:02d}"
        p.mkdir(parents=True)
        put(p/"scan.json",at=1,tick=2,allow=True,turns=self.turns,busy=["manager"])
        record=dict(status=status,seq=n,file="python/src/codex_team_context/a.py",
                    sha256="f"*64,sample="e"*64)
        route="candidate" if status=="candidate" else "review"
        if status=="direct":
            record["local_inference"]=False
        else:
            roles=["ceo","liaison"][::1 if n%2 else -1]
            record["diag"]=dict(stage="complete",**{roles[0]:"quiet",roles[1]:status})
        payload=record.copy()
        if route=="candidate":
            payload.update(roles=roles,evidence={record["file"]:record["sha256"]},
                           line=3,issue="私有材料",check="验证")
        digest=put(p/(route+".json"),**payload)
        put(p/"result.json",**record,at=2,route=route,first_role=first)
        for role,t in ((first,3),("manager",6)):
            put(p/(role+"-intent.json"),at=t,turns=self.turns if role==first else dict(self.turns,**{first:"b"*64}),busy=["worker"],
                message=sha(("msg"+role).encode()),target=sha(("tid"+role).encode()),**{route:digest})
            put(p/(role+"-transport.json"),at=t+1,exitCode=0,stdout_sha256="3"*64,stderr_sha256="4"*64)
            if role==first:
                receipt=put(p/(role+".json"),event=p.name,next=advance)
                put(p/(role+"-verified.json"),turn="b"*64,at=5,advance=advance,receipt=receipt)
                if not advance:
                    break
        if advance:
            put(p/"closed.json",event=p.name,closed=True)
        put(p/"finished.json",at=8,status="closed" if advance else "quiet")
        return p

    def view(self):
        result=board.snapshot(board.config(self.cfg))
        self.assertNotIn("私有材料",str(result))
        return result["observations"],result["teams"][0]["issues"]

    def test_direct(self):
        self.make()
        self.assertEqual(self.view(),(dict(scans=1,localComplete=0,first=1,closed=1),0))

    def test_both_roles_and_routes(self):
        for n,(role,status) in enumerate(((r,s) for r in ("ceo","liaison")
                                        for s in ("candidate","quiet","direct")),1):
            self.make(n,role,status)
        self.assertEqual(self.view(),(dict(scans=6,localComplete=4,first=6,closed=6),0))

    def test_prefixes(self):
        p=self.make(first="liaison")
        steps=["review","result","liaison-intent","liaison-transport","liaison",
               "liaison-verified","manager-intent","manager-transport","closed","finished"]
        for i in reversed(range(len(steps))):
            (p/(steps[i]+".json")).unlink()
            self.assertEqual(self.view(),(dict(scans=1,localComplete=0,first=int(i>=6),closed=0),0),i)

    def test_quiet(self):
        p=self.make(advance=False)
        self.assertEqual(self.view(),(dict(scans=1,localComplete=0,first=1,closed=0),0))
        put(p/"finished.json",at=9,status="closed")
        self.assertEqual(self.view(),(None,1))

    def test_no_send(self):
        p=self.make()
        for path in p.iterdir():
            if path.name!="scan.json":
                path.unlink()
        put(p/"result.json",at=2,seq=1,route="none",first_role=None,status="busy")
        put(p/"finished.json",at=3,status="no_send")
        self.assertEqual(self.view(),(dict(scans=1,localComplete=0,first=0,closed=0),0))
        put(p/"ceo-intent.json")
        self.assertEqual(self.view(),(None,1))

    def test_invalid(self):
        p=self.make()
        for file,changes in [
            ("scan",dict(allow=1)),("scan",dict(busy=["ceo","ceo"])),
            ("scan",dict(busy=["other"])),("scan",dict(tick=True)),
            ("review",dict(local_inference=0)),("result",dict(local_inference=0)),
            ("result",dict(seq=True)),("result",dict(at=False)),("result",dict(route="candidate")),
            ("ceo-intent",dict(busy=["ceo"])),("ceo-intent",dict(target="bad")),
            ("ceo-intent",dict(review="0"*64)),("ceo-transport",dict(exitCode=False)),
            ("ceo-transport",dict(at=2)),("ceo",dict(next=1)),
            ("ceo-verified",dict(receipt="a"*64)),("ceo-verified",dict(turn=self.turns["ceo"])),
            ("ceo-verified",dict(at=3)),("manager-intent",dict(at=4)),
            ("manager-intent",dict(busy=["manager"])),("manager-transport",dict(exitCode=1)),
            ("closed",dict(event="02")),("closed",dict(closed=1)),("finished",dict(at=6)),
            ("finished",dict(status="quiet"))]:
            with self.subTest(file=file,changes=changes):
                path=p/(file+".json")
                raw=path.read_bytes()
                put(path,**dict(json.loads(raw),**changes))
                self.assertEqual(self.view(),(None,1))
                path.write_bytes(raw)
        for file in ("review","ceo-intent","ceo-transport","ceo","ceo-verified",
                     "manager-intent","manager-transport","closed"):
            path=p/(file+".json")
            raw=path.read_bytes()
            path.unlink()
            self.assertEqual(self.view(),(None,1))
            path.write_bytes(raw)
            path.chmod(0o600)
        put(p/"liaison-verified.json")
        self.assertEqual(self.view(),(None,1))

    def test_legacy_mixed(self):
        p=self.make(3)
        put(p/"scan.json",at=1)
        self.assertEqual(self.view(),(None,1))
        for path in p.iterdir():
            if path.name not in ("scan.json","ceo.json","ceo-verified.json","finished.json","closed.json"):
                path.unlink()
        put(p/"result.json",seq=3,at=2,status="quiet",first_role="ceo",route="review",
            diag=dict(stage="complete",ceo="quiet",liaison="quiet"))
        self.assertEqual(self.view(),(None,1))
        digest=put(p/"liaison.json",event="03",next=True)
        put(p/"liaison-verified.json",turn="other",receipt=digest,advance=True,at=6)
        self.make(4,"liaison")
        self.assertEqual(self.view(),(dict(scans=2,localComplete=1,first=2,closed=2),0))

    def test_candidate_identity(self):
        p=self.make(status="candidate")
        raw=p/"candidate.json"
        digest=put(raw,**dict(json.loads(raw.read_bytes()),sample="a"*64))
        for name in ("ceo-intent","manager-intent"):
            path=p/(name+".json")
            put(path,**dict(json.loads(path.read_bytes()),candidate=digest))
        self.assertEqual(self.view(),(None,1))

    def test_api_no_socket(self):
        from email.message import Message
        from types import SimpleNamespace
        from unittest.mock import Mock
        from rsi_board import Handler
        self.make(first="liaison",status="candidate")
        headers=Message()
        headers["Host"]="127.0.0.1:18999"
        req=SimpleNamespace(server=SimpleNamespace(path=self.cfg,server_port=18999),
                            headers=headers,path="/api/rsi",requestline="GET /api/rsi HTTP/1.1",reply=Mock())
        Handler.do_GET(req)
        code,raw,mime=req.reply.call_args.args
        self.assertEqual(code,200)
        self.assertIn("application/json",mime)
        self.assertEqual(json.loads(raw)["observations"]["closed"],1)
        for value in ("私有材料","codex_team_context","e"*64):
            self.assertNotIn(value,raw.decode())

    def test_no_downgrade(self):
        p=self.make(status="quiet")
        put(p/"scan.json",at=1)
        put(p/"liaison-verified.json",turn="second",advance=True,at=6,
            receipt=put(p/"liaison.json",event="01",next=True))
        self.assertEqual(self.view(),(None,1))
