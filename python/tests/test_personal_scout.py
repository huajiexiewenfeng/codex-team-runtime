"""Synthetic subprocess checks, with no installed models or external configuration."""
import hashlib
import json
import os
import runpy
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


FAKE = '''
import json
from pathlib import Path

class LocalModelError(Exception):
    pass

def health(home):
    mode = (home/"mode").read_text()
    if mode == "down":
        raise LocalModelError("private diagnostic")
    return {role: {"busy": mode=="busy" and role=="liaison"} for role in ("ceo","liaison")}

def chat(home, role, system, prompt, *, max_tokens):
    data = json.loads(prompt)
    with (home/"calls").open("a") as f:
        print(json.dumps([role,data,max_tokens]),file=f)
    mode = (home/"mode").read_text()
    if "first" in data:
        if mode=="second_down":
            raise LocalModelError("private failure")
        if mode=="second_bad":
            return '{"line":false}'
        if mode=="second_busy":
            mode="race"
    if mode=="race":
        raise LocalModelError("本地模型忙，本次让路")
    if mode=="bad":
        return "private malformed"
    if mode=="changed":
        (home.parent/"lab"/data["file"]).write_text("changed")
    if mode=="quiet" or (mode=="veto" and "first" in data):
        return "安静。"
    if mode.startswith("raw:"):
        return mode[4:]
    if mode=="first_quiet" and "first" not in data:
        assert '{"quiet":true}' in system
        return '```json\\n{"quiet":true}\\n```'
    n = int(data["code"].split(":")[0])
    if mode=="wrong":
        n = 999999
    if mode=="bool":
        n = True
    if mode=="outside":
        n = 1
    return json.dumps(dict(line=n,issue=role+" 合成判断",check="用独立夹具对照"))
'''


class Scout(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.lab = self.base/"lab"
        self.home = self.base/"models"
        self.home.mkdir()
        self.calls = self.home/"calls"
        self.script = self.base/"tool dir/personal_scout.py"
        self.script.parent.mkdir()
        shutil.copyfile(Path(__file__).resolve().parents[1]/"src/codex_team_context/personal_scout.py",
                        self.script)
        self.script.with_name("local_models.py").write_text(FAKE)
        self.primary = self.lab/"python/src/codex_team_context/personal_cycle.py"
        self.primary.parent.mkdir(parents=True)
        self.primary.write_text("raise Exception('not executable')\nvalue=1\n")
        self.feedback = self.base/"feedback.md"

    def scan(self, mode="ok", seq=1, status="candidate", options=()):
        (self.home/"mode").write_text(mode)
        p = subprocess.run([sys.executable,"-IBS",self.script,self.lab,self.home,str(seq),*options],
                           capture_output=True,cwd="/",env={"PATH":"/usr/bin:/bin"},timeout=8)
        self.assertEqual((p.returncode,p.stderr),(0,b""))
        self.assertEqual(len(p.stdout.splitlines()),1)
        self.assertNotIn(b"private",p.stdout)
        self.assertNotIn(bytes(self.base),p.stdout)
        obj = json.loads(p.stdout)
        self.assertEqual(set(obj["diag"]),{"stage","ceo","liaison"})
        self.assertEqual(obj["status"],status,obj)
        if status!="candidate":
            self.assertNotIn("issue",obj)
        return obj

    def prompts(self):
        return [json.loads(line) for line in self.calls.read_text().splitlines()]

    def test_wide_cli_and_replay(self):
        self.primary.with_name("discovery.py").write_text("raise SystemExit(123)")
        self.primary.with_name("discovery_secret.py").write_text("private")
        self.assertEqual(self.scan(seq=2)["file"],str(self.primary.relative_to(self.lab)))
        flags = ("--wide",)
        obj = self.scan(seq=2,options=flags)
        self.assertTrue(obj["file"].endswith("/discovery.py"))
        sample = runpy.run_path(str(self.script))["sample"]
        data, hashes, lines, token = sample(self.lab,2,wide=True)
        self.assertEqual((token,hashes),(obj["sample"],obj["evidence"]))
        self.assertIn(obj["line"],lines)
        self.assertEqual(sample(self.lab,4,wide=True)[3],token)
        self.feedback.write_text("scout:"+token)
        self.assertEqual(self.scan(seq=4,status="quiet",options=flags)["reason"],"seen")
        for opts in (("--other",),flags*2):
            self.scan(status="unavailable",options=opts)
        self.assertEqual(len(self.prompts()),4)
        self.assertNotIn("private",self.calls.read_text())
        self.scan("changed",options=flags,status="unavailable")
        self.assertEqual(len(self.prompts()),5)

    def test_wide_evidence(self):
        sample = runpy.run_path(str(self.script))["sample"]
        self.primary.write_text("x=0\n"*2000)
        initial, hashes, lines, token = sample(self.lab,1,wide=True)
        self.assertNotIn(1,lines)
        self.primary.write_text("x=1\n"+"x=0\n"*1999)
        updated = sample(self.lab,1,wide=True)
        self.assertNotEqual(updated[1],hashes)
        self.assertEqual(updated[3],token)
        tests = self.lab/"python/tests"
        tests.mkdir()
        ref = tests/"test_personal_cycle.py"
        ref.write_text("assert x == 1")
        changed = sample(self.lab,1,wide=True)
        self.assertNotEqual(changed[3],token)
        ref.write_text("assert x == 2")
        self.assertNotEqual(sample(self.lab,1,wide=True)[3],changed[3])
        self.scan("outside",options=("--wide",),status="unavailable")
        ref.write_bytes(b"x"*131073)
        self.scan(options=("--wide",),status="unavailable")
        ref.unlink()
        ref.symlink_to(self.primary)
        self.scan(options=("--wide",),status="unavailable")
        self.assertEqual(len(self.prompts()),1)

    def test_original_fingerprint(self):
        sample = runpy.run_path(str(self.script))["sample"]
        self.primary.write_text(("x"*4000+"\n")*3)
        key = str(self.primary.relative_to(self.lab))
        hashes = {key:hashlib.sha256(self.primary.read_bytes()).hexdigest()}
        for seq,n in enumerate((2,3,1,2),1):
            data = dict(file=key,code=f"{n}: "+"x"*4000)
            expected = hashlib.sha256(json.dumps([data,hashes],sort_keys=True).encode()).hexdigest()
            self.assertEqual(sample(self.lab,seq)[3],expected)

    def test_rotation_and_roles(self):
        self.primary.with_name("personal_daily.py").write_text("second")
        self.primary.with_name("local_models.py").write_text("raise SystemExit(123)")
        self.primary.with_name("personal_secret.py").write_text("private")
        (self.lab/"settings.json").write_text("private")
        tests = self.lab/"python/tests"
        tests.mkdir()
        (tests/"test_personal_cycle.py").write_text("test context")
        a = self.scan()
        b = self.scan(seq=2)
        self.assertEqual(a["sha256"],hashlib.sha256(self.primary.read_bytes()).hexdigest())
        self.assertNotEqual(a["file"],b["file"])
        self.assertEqual(a["roles"],["ceo","liaison"])
        self.assertEqual(b["roles"],a["roles"][::-1])
        calls = self.prompts()
        self.assertEqual(len(calls),4)
        self.assertIn("test context",calls[0][1]["context"])
        self.assertEqual(calls[1][1]["first"]["issue"],"ceo 合成判断")
        self.assertEqual(a["issue"],"liaison 合成判断")
        self.assertTrue(all(row[2]==768 for row in calls))
        self.assertNotIn("private",self.calls.read_text())

    def test_feedback_and_new_evidence(self):
        self.feedback.write_text("旧内容"+"甲"*4500+"已处理")
        a = self.scan()
        history = self.prompts()[0][1]["feedback"]
        self.assertEqual(history,self.feedback.read_text()[-2500:])
        self.feedback.write_text("scout:"+a["sample"]+"\n")
        seen = self.scan(status="quiet")
        self.assertEqual(seen["reason"],"seen")
        self.assertEqual(seen["diag"],dict(stage="seen",ceo="skipped",liaison="skipped"))
        self.assertEqual(len(self.prompts()),2)
        self.primary.write_text("new evidence")
        self.assertNotEqual(self.scan()["sample"],a["sample"])

    def test_json_quiet_and_independent_review(self):
        for raw in ('{"quiet":true}', '```json\n{"quiet": true}\n```'):
            self.scan("raw:"+raw,status="quiet")
            self.assertIsNone(self.prompts()[-1][1]["first"])
        self.assertEqual(self.scan("first_quiet")["issue"],"liaison 合成判断")
        self.assertIsNone(self.prompts()[-1][1]["first"])
        self.assertEqual(len(self.prompts()),6)

    def test_invalid_quiet(self):
        for raw in ('{"quiet":1}', '{"quiet":false}', '{"quiet":"true"}',
                    '{"quiet":true,"issue":"其他"}', '{"quiet":true,"quiet":true}'):
            for answer in (raw, "```json\n"+raw+"\n```"):
                self.scan("raw:"+answer,status="unavailable")
        self.assertEqual(len(self.prompts()),10)

    def test_budget_and_windows(self):
        self.primary.write_text("repeat = 1\n"*1600)
        a,b = self.scan(),self.scan(seq=2)
        self.assertNotEqual(a["sample"],b["sample"])
        for _,data,_ in self.prompts():
            self.assertLessEqual(len(data["code"]),6200)
        self.primary.write_bytes(b"x"*131073)
        self.scan(status="unavailable")
        self.assertEqual(len(self.prompts()),4)

    def test_disagreement_and_stages(self):
        q = self.scan("veto",seq=2,status="quiet")
        self.assertEqual(q["diag"],dict(stage="complete",liaison="candidate",ceo="quiet"))
        self.assertEqual(q["lead_line"],1)
        self.assertNotIn("合成判断",str(q))
        for mode,status,stage,outcome in (
                ("second_bad","unavailable","parse","invalid"),
                ("second_down","unavailable","chat","incomplete"),
                ("second_busy","busy","chat","busy")):
            obj = self.scan(mode,seq=2,status=status)
            self.assertEqual(obj["diag"],dict(stage=stage,liaison="candidate",ceo=outcome))
            for key in ("seq","file","sha256","sample"):
                self.assertEqual(obj[key],q[key])
            self.assertNotIn("合成判断",str(obj))
        self.assertEqual(len(self.prompts()),8)
        self.assertEqual(self.scan("first_quiet")["diag"],
                         dict(stage="complete",ceo="quiet",liaison="candidate"))
        self.assertEqual(self.scan("bad",status="unavailable")["diag"],
                         dict(stage="parse",ceo="invalid",liaison="skipped"))
        self.assertEqual(self.scan("busy",status="busy")["diag"],
                         dict(stage="health",ceo="skipped",liaison="busy"))
        self.assertEqual(self.scan("changed",status="unavailable")["diag"]["stage"],"changed")

    def test_guard_is_context_only(self):
        self.primary.write_text("def main():\n    require(allowed)\n    work()\n"+
                                "# comment\n"*420+"def work():\n    return 1\n"+"# comment\n"*380)
        self.scan("outside",status="unavailable")
        data = self.prompts()[0][1]
        self.assertIn("1: def main()",data["guards"])
        self.assertIn("require(allowed)",data["guards"])
        self.assertLessEqual(len(data["guards"]),1800)
        self.assertNotIn("def main()",data["code"])

    def test_quiet_busy_bad_and_changed(self):
        self.scan("down",status="unavailable")
        self.scan("busy",status="busy")
        self.assertFalse(self.calls.exists())
        self.scan("race",status="busy")
        self.assertEqual(len(self.prompts()),1)
        for mode in ("quiet","veto"):
            self.scan(mode,status="quiet")
        for mode in ("bad","wrong","bool"):
            self.scan(mode,status="unavailable")
        count = len(self.prompts())
        self.assertEqual(self.scan("changed",status="unavailable")["reason"],"changed")
        self.assertEqual(len(self.prompts()),count+1)

    def test_reject_paths_and_seq(self):
        for seq in (0,"1.2","-1","../2"):
            self.scan(seq=seq,status="unavailable")
        target = self.primary.rename(self.base/"other")
        self.primary.symlink_to(target)
        self.scan(status="unavailable")
        self.primary.unlink()
        os.link(target,self.primary)
        self.scan(status="unavailable")
        self.primary.unlink()
        target.rename(self.primary)
        self.feedback.symlink_to(self.primary)
        self.scan(status="unavailable")
        self.feedback.unlink()
        path = self.primary.parent
        path.rename(self.base/"outside")
        path.symlink_to(self.base/"outside")
        self.scan(status="unavailable")
        self.assertFalse(self.calls.exists())


if __name__=="__main__":
    unittest.main()
