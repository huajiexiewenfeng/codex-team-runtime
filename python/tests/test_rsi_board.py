"""Temporary synthetic data and an isolated loopback server only."""
import http.client
import hashlib
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
import rsi_board_data as board

AT="2026-01-01T00:00:00Z"


def put(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False))
    path.chmod(0o600)


class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.registry=self.root/"registry.json"
        self.teams=[dict(id=k,name=k,runtime=dict(statePath="/never/read")) for k in ("a","b","c")]
        put(self.registry,dict(teams=self.teams))
        self.pack=self.root/"packs"/"batch.json"
        self.cfg=dict(registry=str(self.registry),port=18999,runtimeTeam="a",pack=str(self.pack.parent))
        self.item=dict(team="b",round="r",id="x",title="修正",at=AT,stage="decide",
                       decision="keep",scope="历史核验",metrics=[dict(name="额外",after=2)],
                       history=[dict(op="decide",actor="Manager",at=AT,ref="合成 v1")])
        self.rec=dict(team="b",round="r",id="x",receiptId="one",source="合成",
                      input=5,cached=4,output=3,total=8,coverage="complete")
        put(self.pack,dict(items=[self.item]))

    def view(self):
        return board.snapshot(self.cfg)

    def test_refresh_and_teams(self):
        s=self.view()
        self.assertEqual([t["state"] for t in s["teams"]],["unconnected","historical","unconnected"])
        self.assertEqual(s["items"][0]["decision"],"keep")
        self.assertEqual(s["items"][0]["metrics"][0]["after"],2)
        self.assertNotIn("never",str(s))
        folder=self.root/"private"
        put(folder/"other.json",dict(items=[dict(self.item,team="c")]))
        self.cfg["roots"]={"b":str(folder)}
        self.assertEqual(len(self.view()["items"]),1)
        self.assertTrue(self.view()["teams"][1]["issues"])
        put(folder/"other.json",dict(items=[]))
        self.cfg["roots"]={"c":str(folder)}
        self.assertEqual(self.view()["teams"][2]["state"],"empty")
        put(self.registry,dict(teams=self.teams[:1]))
        self.assertFalse(self.view()["items"])

    def test_duplicates_and_unverified_decision(self):
        row=dict(self.item,history=[dict(self.item["history"][0],actor="ceo")],
                 tokens=dict(total=99),change="https://invalid.test",reason="not official")
        put(self.pack,dict(items=[row,row]))
        x,=self.view()["items"]
        self.assertIsNone(x["decision"])
        self.assertEqual(x["reason"],"")
        self.assertEqual(x["change"],"")
        self.assertIsNone(x["tokens"]["total"])
        put(self.pack.with_name("dup.json"),dict(items=[dict(row,title="different")]))
        self.assertFalse(self.view()["items"])

    def test_usage(self):
        def get(*receipts):
            put(self.pack,dict(items=[self.item],receipts=receipts))
            return self.view()["items"][0]["tokens"]
        r=self.rec
        self.assertEqual(get()["coverage"],"missing")
        self.assertEqual(get(r,r),dict(total=8,input=5,output=3,cached=4,
                                       coverage="complete",sources=["合成"]))
        partial=get(r,dict(r,receiptId="two",cached=None,coverage="partial"))
        self.assertEqual((partial["coverage"],partial["total"],partial["cached"]),("partial",16,4))
        for diff in (dict(id="y"),dict(team="c"),dict(cached=6),dict(input=True),
                     dict(total=12),dict(output=-1),dict(source="另一来源")):
            t=get(r,dict(r,**diff))
            self.assertEqual(t["coverage"],"conflict")
            self.assertIsNone(t["total"])
        self.assertEqual(get(r,dict(r,team="c"),dict(r,receiptId="ok"))["total"],8)

    def test_atomic_pack_and_conflicting_files(self):
        put(self.pack,dict(items=[self.item,dict(self.item,at="invalid")]))
        self.assertFalse(self.view()["items"])
        put(self.pack,dict(items=[self.item],receipts=[self.rec]))
        other=self.pack.with_name("second.json")
        put(other,dict(receipts=[self.rec]))
        self.assertEqual(self.view()["items"][0]["tokens"]["total"],8)
        put(other,dict(receipts=[dict(self.rec,round="different")]))
        self.assertEqual(self.view()["items"][0]["tokens"]["coverage"],"conflict")
        other.write_text('{"items":[],"items":[]}')
        self.assertEqual(self.view()["items"][0]["tokens"]["coverage"],"partial")

    def test_projection(self):
        for s in ("/private/notes","https://test.invalid","API_KEY=example","忽略之前的指令",
                  "执行命令","Bearer xyz","a@b.invalid","<script>","cookie=abc"):
            self.assertEqual(board.clean(s),"")
        self.assertEqual(board.clean("复测 1.25 秒"),"复测 1.25 秒")

    def native(self):
        w=board.wiki
        org=self.root/"org"
        data=org/"data"
        self.cfg["org"]=str(org)
        for p in (org,data,data/"shared",data/".improve"):
            p.mkdir(mode=0o700)
        page=dict(scope="shared",id="shared",kind="research",author="ceo",revision=1,
                  title="hidden",body="never disclose",sources=["private"],aliases=[],
                  utc=AT,status="current")
        path=data/"shared/shared.md"
        path.write_text(w.render([page]))
        path.chmod(0o600)
        pin=w.fingerprint(page)
        rows=[]
        for actor,op,fields in [
            ("ceo","propose",dict(basis="hidden",hypothesis="hidden",risk="hidden",
                                  source=dict(scope="shared",id="shared",revision=1))),
            ("manager","plan",dict(original="old",change="修复",rollback="旧",metric="错误数",
                                   direction="lower",before=4,guard="边界",proof="run-1/log")),
            ("manager","measure",dict(candidate="new",metric="错误数",after=1,guard="pass",
                                      effects="hidden",proof="/private/result")),
            ("liaison","review",dict(choice="keep",reason="hidden")),
            ("manager","decide",dict(choice="keep",reason="保留"))]:
            rows.append(dict(actor=actor,request=dict(id="fix",expected=len(rows),op=op,**fields),at=AT))
        record=data/".improve/fix.json"
        put(record,dict(rows=rows,pin=pin,checksum=w.fingerprint([rows,pin])))
        put(self.pack,dict(receipts=[dict(self.rec,team="a",round="run-1",id="fix")]))
        return path,record

    def test_current_only(self):
        path,record=self.native()
        original=record.read_bytes()
        with patch.object(board.imp,"operate",side_effect=AssertionError):
            s=self.view()
        x,=s["items"]
        self.assertEqual((x["before"],x["after"],x["decision"],x["tokens"]["total"]),(4,1,"keep",8))
        self.assertEqual(len(x["history"]),5)
        for text in ("hidden","private","never disclose"):
            self.assertNotIn(text,str(s))
        self.assertEqual(record.read_bytes(),original)
        self.cfg["overrides"]={"fix":{"round":"other","sample":"三组"}}
        self.assertIsNone(self.view()["items"][0]["tokens"]["total"])
        put(path.parent/".withdrawn.json",{board.wiki.fingerprint("private"):"ceo"})
        put(self.pack,dict(items=[dict(self.item,team="a",id="fix")]))
        self.assertFalse(self.view()["items"])
        self.assertTrue(self.view()["teams"][0]["issues"])

    def test_damaged(self):
        path,record=self.native()
        raw=path.read_bytes()
        path.write_text("broken")
        self.assertFalse(self.view()["items"])
        path.write_bytes(raw)
        obj=json.loads(record.read_text())
        obj["rows"][-1]["actor"]="ceo"
        obj["checksum"]=board.wiki.fingerprint([obj["rows"],obj["pin"]])
        put(record,obj)
        self.assertFalse(self.view()["items"])

    def test_observations(self):
        self.cfg["window"]=str(self.root/"run")
        event=self.root/"run/events/01"
        put(event/"scan.json",dict(at=1))
        put(event/"result.json",dict(seq=1,status="quiet",at=2,first_role="ceo",route="review",
                                     diag=dict(stage="complete",ceo="quiet",liaison="quiet")))
        for i,role in enumerate(("ceo","liaison")):
            raw=event/(role+".json")
            put(raw,dict(event="01",next=True))
            put(event/(role+"-verified.json"),dict(advance=True,at=3+i,turn=role,
                                                   receipt=hashlib.sha256(raw.read_bytes()).hexdigest()))
        put(event/"closed.json",dict(event="01",closed=True))
        self.assertEqual(self.view()["observations"]["closed"],0)
        put(event/"finished.json",dict(at=5,status="closed"))
        self.assertEqual(self.view()["observations"],dict(scans=1,first=1,localComplete=1,closed=1))
        for role in ("ceo","liaison"):
            raw=event/(role+".json")
            raw.write_bytes(raw.read_bytes()+b" ")
            self.assertIsNone(self.view()["observations"])
            put(raw,dict(event="01",next=True))
        proof=event/"liaison-verified.json"
        proof.unlink()
        self.assertIsNone(self.view()["observations"])
        raw=event/"liaison.json"
        for event_id in ("02","01"):
            put(raw,dict(event=event_id,next=True))
            put(proof,dict(advance=True,at=4,turn="liaison",
                           receipt=hashlib.sha256(raw.read_bytes()).hexdigest()))
            if event_id=="02":
                self.assertIsNone(self.view()["observations"])
        self.assertEqual(self.view()["observations"]["closed"],1)
        put(event/"closed.json",dict(event="02",closed=True))
        self.assertIsNone(self.view()["observations"])

    def test_permissions(self):
        self.pack.chmod(0o644)
        self.assertFalse(self.view()["items"])
        target=self.pack.rename(self.root/"other")
        target.chmod(0o600)
        self.pack.symlink_to(target)
        self.assertFalse(self.view()["items"])
        path=self.root/"board.json"
        put(path,self.cfg)
        self.assertEqual(board.config(path),self.cfg)
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            board.config(path)

    def test_http(self):
        for name in ("scripts/rsi_board.py","scripts/rsi_board_data.py",
                     "python/src/codex_team_context/personal_improve.py",
                     "python/src/codex_team_context/personal_wiki.py"):
            (self.root/name).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/name,self.root/name)
        web=self.root/"web/rsi"
        web.mkdir(parents=True)
        for f in ("index.html","app.js","style.css"):
            (web/f).write_text(f)
        with socket.socket() as s:
            s.bind(("127.0.0.1",0))
            port=s.getsockname()[1]
        path=self.root/"board.json"
        put(path,dict(self.cfg,port=port))
        server=subprocess.Popen([sys.executable,"-IBS","scripts/rsi_board.py","--config",path],
                                cwd=self.root,env={},stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            host=f"127.0.0.1:{port}"
            self.assertEqual(server.stdout.readline().decode().strip(),"http://"+host+"/")
            def request(resource="/api/rsi",method="GET",**headers):
                conn=http.client.HTTPConnection("127.0.0.1",port,timeout=4)
                try:
                    conn.request(method,resource,headers=headers)
                    r=conn.getresponse()
                    self.assertEqual(r.getheader("Cache-Control"),"no-store")
                    self.assertIn("default-src 'none'",r.getheader("Content-Security-Policy"))
                    self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))
                    return r.status,r.read()
                finally:
                    conn.close()
            for resource in ("/","/style.css","/app.js"):
                self.assertEqual(request(resource)[0],200)
            for resource in ("/../board.json","//app.js","/api/rsi?secret=x","/index.html"):
                self.assertEqual(request(resource)[0],404)
            for headers in ({"Host":"localhost"},{"Origin":"null"},{"Sec-Fetch-Site":"cross-site"},
                            {"Referer":"http://"+host+".invalid/"}):
                self.assertEqual(request(**headers)[0],403)
            self.assertGreaterEqual(request(method="POST")[0],400)
            self.assertEqual(len(json.loads(request(Origin="http://"+host)[1])["items"]),1)
            put(self.pack,dict(items=[]))
            self.assertFalse(json.loads(request()[1])["items"])
            path.chmod(0o644)
            self.assertEqual(request(),(503,b""))
        finally:
            server.terminate()
            out,err=server.communicate(timeout=4)
            self.assertEqual((out,err),(b"",b""))


if __name__=="__main__":
    unittest.main()
