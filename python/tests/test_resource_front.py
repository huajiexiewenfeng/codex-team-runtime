"""Real linked adapters, temporary synthetic approvals, no external transport."""
import hashlib
import json
import subprocess
import sys
import unittest

if __package__:
    from .test_discovery_front import Linked, ROOT, finish
else:
    from test_discovery_front import Linked, ROOT, finish


class ResourceTests(unittest.TestCase):
    def setUp(self):
        f = self.f = Linked().__enter__()
        self.addCleanup(f.__exit__)
        f.change("grant",f.grant)
        f.call("read",{})  # Persist the returned epoch in the operator config.
        self.path = f.root/"permit.json"
        scope = self.cli("scope",{})
        self.rows = []
        for i,purpose in enumerate(("goal","opportunity")):
            raw = ("两次出现" if not i else "三次出现").encode()
            sha = hashlib.sha256(raw).hexdigest()
            p = f.root/(sha+".txt")
            p.write_bytes(raw)
            p.chmod(0o600)
            self.rows.append(dict(id="r"+str(i), version="v1", title="note"+str(i),
                                  purpose=purpose, bytes=len(raw), sha256=sha))
        self.permit = dict(scope=scope, approval="new-proof", expires=f.grant["expires"],
                           maxBytes=24, maxReads=2, resources=self.rows)
        self.save()

    def save(self):
        self.path.write_text(json.dumps(self.permit))
        self.path.chmod(0o600)

    def cli(self,method,req,deny=False):
        args = [sys.executable,"-BS","-m","codex_team_context.resource_front",
                str(self.f.root/"operator.json"),method]
        if method in ("enable","list","fetch"):
            args.append(str(self.path))
        before = self.f.control.read_bytes()
        p = subprocess.run(args, cwd=self.f.root, env={"PYTHONPATH":str(ROOT/"python/src")},
                           input=json.dumps(req).encode(),capture_output=True,timeout=20)
        self.assertFalse(p.stderr)
        self.assertEqual(p.returncode,2 if deny else 0,p.stdout)
        out = json.loads(p.stdout)
        if deny or method in ("scope","list") or out.get("replay"):
            self.assertEqual(before,self.f.control.read_bytes())
        if deny:
            self.assertEqual(out,{"error":"unavailable"})
        return out

    def enable(self):
        token = self.cli("enable",{})["catalog"]
        return dict(op="fetch1",purpose="goal",catalog=token,id="r0",version="v1")

    def test_selection_and_meter(self):
        self.cli("list",dict(purpose="goal"),True)
        q = self.enable()
        view = self.cli("list",dict(purpose="opportunity"))
        self.assertEqual([x["id"] for x in view["resources"]],["r1"])
        self.assertNotIn("三次",str(view))
        self.cli("fetch",dict(q,id="r1"),True)
        self.cli("fetch",dict(q,version="v2"),True)
        self.cli("fetch",dict(q,path="other"),True)
        self.cli("fetch",dict(q,id="../secret"),True)
        self.cli("enable",dict(approval="fake"),True)
        result = self.cli("fetch",q)
        self.assertEqual((result["text"],result["usedReads"],result["usedBytes"]),("两次出现",1,12))
        other = dict(q,id="r1",purpose="opportunity")
        self.cli("fetch",other,True)
        self.assertEqual(self.cli("fetch",dict(other,op="fetch2"))["text"],"三次出现")
        self.assertEqual(self.enable(),q)
        self.assertEqual(self.cli("list",dict(purpose="goal"))["resources"],[])
        self.cli("fetch",dict(q,op="fetch3"),True)
        again = self.cli("fetch",q)
        self.assertTrue(again["replay"])
        self.assertEqual(again["usedReads"],2)
        self.assertEqual(again["usedBytes"],24)
        self.assertNotIn("两次出现",str(json.loads(self.f.control.read_bytes())))
        self.assertEqual(self.f.call("read",{})["completed"],0)

    def test_approval_and_close(self):
        scope = self.permit["scope"]
        for change in (dict(binding="wrong"), dict(epoch=True),dict(goal="other"),dict(revision=2)):
            self.permit["scope"] = dict(scope,**change)
            self.save()
            self.cli("enable",{},True)
        self.permit["scope"] = scope
        for change in (dict(expires=1),dict(maxBytes=True),dict(approval="confirm-1"),
                       dict(expires=self.f.grant["expires"]+1)):
            previous = self.permit.copy()
            self.permit.update(change)
            self.save()
            self.cli("enable",{},True)
            self.permit = previous
        self.save()
        q = self.enable()
        self.cli("fetch",q)
        self.path.unlink()
        self.cli("fetch",q,True)
        self.cli("close",dict(catalog=q["catalog"]))
        self.save()
        self.cli("fetch",q,True)
        self.cli("enable",{},True)

    def test_snapshot(self):
        q = self.enable()
        self.permit["maxReads"] = 4
        self.save()
        self.cli("fetch",q,True)
        self.permit["maxReads"] = 2
        self.save()
        p = self.f.root/(self.rows[0]["sha256"]+".txt")
        original = p.read_bytes()
        p.write_bytes(b"x"*len(original))
        self.cli("fetch",q,True)
        p.write_bytes(original)
        self.assertEqual(self.cli("fetch",q)["usedReads"],1)
        alt = p.rename(p.with_suffix(".moved"))
        p.symlink_to(alt)
        self.cli("fetch",q,True)

    def test_epoch(self):
        q = self.enable()
        self.cli("fetch",q)
        self.f.change("revoke",{})
        self.f.call("history",{})
        self.cli("fetch",q,True)
        self.f.change("regrant",dict(self.f.grant,confirmation="new-grant"))
        self.f.call("read",{})
        self.cli("enable",{},True)
        self.permit.update(scope=self.cli("scope",{}),approval="renewed")
        self.save()
        fresh = self.enable()
        self.cli("fetch",q,True)
        self.cli("fetch",fresh,True)
        self.assertEqual(self.cli("fetch",dict(fresh,op="renewed-op"))["usedReads"],1)

    def test_byte_limit(self):
        self.permit.update(maxBytes=11)
        self.save()
        self.cli("fetch",self.enable(),True)
        self.assertEqual(self.cli("list",dict(purpose="goal"))["remainingReads"],2)

    def test_limit_and_stop(self):
        self.permit.update(maxReads=1)
        self.save()
        q = self.enable()
        self.cli("fetch",q)
        self.cli("fetch",dict(q,op="next"),True)
        self.f.call("record",dict(finish(self.f.claim("claim"),"done"),decision="stop"))
        self.cli("list",dict(purpose="goal"),True)
        self.cli("fetch",q,True)

    def test_changed_before_commit(self):
        from unittest.mock import patch
        from codex_team_context import discovery as ds
        from codex_team_context.resource_front import Resources
        q = self.enable()
        state = self.f.control.read_bytes()
        save = ds.save

        def changed(*args):
            self.path.unlink()
            return save(*args)

        console = Resources(str(self.f.root/"operator.json"),str(self.path))
        with patch.object(ds,"save",changed), self.assertRaises(OSError):
            console.call("fetch",q)
        self.assertEqual(state,self.f.control.read_bytes())
        self.save()
        self.assertEqual(self.cli("fetch",q)["usedReads"],1)
