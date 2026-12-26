"""Isolated byte and lock checks against a pinned previous installer."""
from argparse import Namespace
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

SRC = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(SRC/"scripts"))
import promote_personal as ship
sys.path.pop(0)


@unittest.skipUnless(os.getenv("PROMOTE_FIXTURE"),"requires previous pinned release")
class Promote(unittest.TestCase):
    def setUp(self):
        mask = os.umask(0o077)
        self.addCleanup(os.umask,mask)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.base = root/"private space"
        self.org = root/"org"
        self.hub = self.base/"organization-cycle"
        self.daily = self.base/"ceo-daily"
        local = self.base/"l6-personal-mac"
        self.home = local/"personal-local"
        self.lib = local/"source/python/src/codex_team_context"
        models = root/"models"
        for p in (self.home,self.lib,models):
            p.mkdir(parents=True)
        (models/"models.json").write_text("{}")
        self.owner = str(uuid4())
        self.env = dict(CODEX_THREAD_ID=self.owner,HOME=str(root),TMPDIR=str(root))
        def install(name,*args):
            subprocess.run([sys.executable,"-IBS",SRC/"scripts"/name,*args],
                           env=self.env,check=True,capture_output=True,timeout=10)
        install("install_personal.py","--root",self.org,"--models",models,
                "--ceo",str(uuid4()),"--liaison",str(uuid4()),"--manager",self.owner)
        for name,path in (("install_cycle.py",self.hub),("install_learning.py",self.daily)):
            install(name,"--root",path,"--models",models)
        self.explore = self.org/"bin/explore"
        self.paths = [self.hub/"cycle",self.hub/"personal_learning.py",self.explore,
                      self.daily/"learn",self.lib/"local_wiki.py"]
        install("install_explore.py","--org",self.org,"--hub",self.hub)
        shutil.copyfile(ship.LIB/"local_wiki.py", self.paths[-1])
        self.candidate = self.snapshot()
        self.explore.unlink()
        old = Path(os.environ["PROMOTE_FIXTURE"])
        stage = root/"old"
        lib = stage/"python/src/codex_team_context"
        lib.mkdir(parents=True)
        for name in ("personal_host.py","personal_wiki.py","local_models.py"):
            shutil.copy(ship.LIB/name,lib/name)
        for name in ("personal_cycle.py","personal_learning.py","personal_explore.py"):
            shutil.copy(old/name,lib/name)
        for p,name in zip(self.paths,("personal_cycle","personal_learning",None,"personal_learning","local_wiki")):
            if name:
                p.write_bytes((ship.HEADER if not p.suffix else b"")+(old/(name+".py")).read_bytes())
        script = stage/"scripts/install_explore.py"
        script.parent.mkdir()
        shutil.copy(old/script.name,script)
        self.assertEqual(ship.sha(script.read_bytes()),"76542a1f78c8ab95b9cd33c6410a23f54163c6e6f7872c2a179fd20a7f8bc84c")
        for role in ("ceo-session","liaison-session"):
            rel = Path("skills")/role/"explore.md"
            (stage/rel).parent.mkdir(parents=True)
            shutil.copy(SRC/rel,stage/rel)
        install(script,"--org",self.org,"--hub",self.hub)
        self.old = self.snapshot()

    def snapshot(self):
        return {p:p.read_bytes() for p in self.paths if p.exists()}

    def cli(self,group="hub",action="plan",token=None,fail=False):
        cmd = [sys.executable,"-IBS",ship.__file__,"--base",self.base,"--org",self.org,"--group",group,action]
        if token:
            cmd.extend(["--approved",token,"--quiescent"])
        p = subprocess.run(cmd,env=self.env,capture_output=True,timeout=10)
        self.assertEqual(p.returncode,int(fail),p.stdout+p.stderr)
        return json.loads(p.stdout)

    def test_groups_and_exact_installers(self):
        for group in ("hub","daily","wiki"):
            token = self.cli(group)["approval"]
            self.cli(group,"apply","0"*64,True)
            self.assertEqual(self.snapshot(),self.old)
            self.cli(group,"apply",token)
            verified = self.cli(group,"verify",token)
            self.assertEqual(verified["status"],"new")
            for p,raw in self.snapshot().items():
                self.assertEqual(raw,self.candidate[p] if p.name in verified["files"] else self.old[p])
            self.cli(group,"rollback",token)
            self.assertEqual(self.snapshot(),self.old)

    def test_busy_pending_drift(self):
        resident = self.home/".resident.lock"
        resident.touch()
        for group,path in (("hub",self.hub),("hub",self.org/"data"),("daily",self.daily),
                           ("wiki",self.home),("wiki",resident)):
            fd = os.open(path,os.O_RDONLY)
            try:
                fcntl.flock(fd,fcntl.LOCK_EX)
                self.assertEqual(self.cli(group,fail=True)["reason"],"busy")
            finally:
                os.close(fd)
        for group,folder in (("hub",self.hub),("daily",self.daily)):
            state = folder/"state.json"
            state.write_text('{"items":{"a":{"pending":true}},"tickets":{}}')
            self.assertEqual(self.cli(group,fail=True)["reason"],"pending")
            self.assertIn("pending",state.read_text())
            state.write_text('{"items":{},"tickets":{}}')
        self.assertEqual(self.snapshot(),self.old)
        self.explore.write_bytes(self.old[self.explore]+b" ")
        self.assertEqual(self.cli(fail=True)["reason"],"drift")
        self.explore.unlink()
        self.explore.symlink_to(self.paths[0])
        self.cli(fail=True)

    def test_auto_restore(self):
        token = self.cli()["approval"]
        args = Namespace(base=self.base,org=self.org,group="hub",action="apply",approved=token,quiescent=True)
        real = ship.replace
        def interrupt(p,expected,data):
            if p==self.paths[1] and data==self.candidate[p]:
                raise OSError()
            real(p,expected,data)
        with patch.dict(os.environ,self.env):
            for failure in (patch.object(ship,"replace",interrupt),patch.object(ship,"verify",side_effect=ValueError)):
                with failure,self.assertRaisesRegex(ship.Refused,"restored_preoperation"):
                    ship.run(args)
                self.assertEqual(self.snapshot(),self.old)

    def test_binding_changed_after_publish(self):
        token = self.cli()["approval"]
        args = Namespace(base=self.base,org=self.org,group="hub",action="apply",approved=token,quiescent=True)
        verify = ship.verify
        def drift(files):
            verify(files)
            with (self.org/"binding.json").open("ab") as f:
                f.write(b" ")
        with patch.dict(os.environ,self.env), patch.object(ship,"verify",drift), self.assertRaisesRegex(
                ship.Refused,"restored_preoperation"):
            ship.run(args)
        self.assertEqual(self.old,self.snapshot())
        self.cli(fail=True)

    def test_mixed_recovery_and_bad_backup(self):
        token = self.cli()["approval"]
        self.cli("hub","apply",token)
        self.paths[0].write_bytes(self.old[self.paths[0]])
        self.assertEqual(self.cli()["status"],"mixed")
        self.cli("hub","rollback",token)
        self.assertEqual(self.snapshot(),self.old)
        self.cli("hub","apply",token)
        before = self.snapshot()
        (self.base/(".promote-"+token)/"cycle").write_bytes(b"drift")
        self.cli("hub","rollback",token,True)
        self.assertEqual(before,self.snapshot())


if __name__=="__main__":
    unittest.main(verbosity=2)
