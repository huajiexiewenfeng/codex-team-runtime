"""Offline explore upgrades. Optional exact previous module supplied by the test operator."""
import hashlib
import os
import runpy
import subprocess
import sys
import unittest
from pathlib import Path

if __package__:
    from . import test_personal_explore as fixture
else:
    import test_personal_explore as fixture


BEFORE_REVIEW = "bb5db1afa2b951aefeda21d35b6897354d6712e29de52448543be4015b7957ca"
WRITEBACK = "8d08310647022db0986c0f70dc3c3a832cdd0a0ec777f55a80d774aa25120ec2"
BASE = "aa2ccc4125527bf0b9a5ea3fff587cc04644f5c93de46b8d2951f506eda8eca5"
PREVIOUS = "e133fef4cfb1c2e179456b31417381633e233e5dd68d2dc7b884adf394eaa647"
FIRST = "62277f66deaea2b0f4b99de02eaa908b64bb5ca4bd1ee4b292293515cd4e462c"
HEADER = b"#!/usr/bin/python3 -IBS\n"


class Upgrade(unittest.TestCase):
    def setUp(self):
        f = self.f = fixture.Explore("runTest")
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.exe = f.hub/"cycle"
        self.adapter = f.org/"bin/explore"

    def test_exact_versions_and_clean_install(self):
        api = runpy.run_path(str(self.f.install[2]))
        self.assertEqual(api["COMPATIBLE_CYCLES"], {FIRST, BASE, PREVIOUS, WRITEBACK, BEFORE_REVIEW})
        self.f.apply()
        self.f.call(fixture.PAGE,cmd="wiki")
        self.f.call(fixture.OFFER)
        self.assertEqual(self.f.call(fixture.READ,"liaison")["results"],[])
        self.f.apply(rollback=True)
        self.f.apply()
        self.assertEqual(self.f.call(fixture.READ)["results"],[])

    def reject(self):
        before = self.adapter.read_bytes()
        self.f.call(dict(op="list"),ok=False)
        self.f.apply(ok=False)
        self.f.apply(rollback=True,ok=False)
        self.assertEqual(self.adapter.read_bytes(),before)

    def test_drift(self):
        original = self.exe.read_bytes()
        for raw in (original+b" ", original[1:], original.replace(HEADER,b"#!/bin/false\n",1)):
            self.exe.write_bytes(raw)
            self.reject()
        self.exe.write_bytes(original)
        self.f.apply(rollback=True)
        self.exe.write_bytes(original+b"\n")
        self.f.apply(ok=False)
        self.assertFalse(self.adapter.exists())

    @unittest.skipUnless(os.environ.get("EXPLORE_BASE_CYCLE"), "supply a pinned previous module")
    def test_round_trip(self):
        f = self.f
        base = f.hub.parent
        src = base/fixture.LIB/"personal_cycle.py"
        current = src.read_bytes()
        prior = Path(os.environ["EXPLORE_BASE_CYCLE"]).read_bytes()
        self.assertIn(hashlib.sha256(prior).hexdigest(),(BASE, PREVIOUS, WRITEBACK, BEFORE_REVIEW))
        self.assertNotEqual(prior,current)
        f.apply(rollback=True)
        f.hub.rename(base/"clean")
        src.write_bytes(prior)
        subprocess.run([sys.executable,"-IBS",base/"scripts/install_cycle.py","--root",f.hub,
                        "--models",base/"models"],env=f.owner,check=True,capture_output=True)
        self.assertEqual(self.exe.read_bytes(),HEADER+prior)
        f.apply()
        old_adapter = self.adapter.read_bytes()
        f.call(fixture.PAGE,cmd="wiki")
        receipt = f.call(fixture.OFFER)
        state = f.hub/"state.json"
        # A synthetic settled item must not look unreviewed on an old reader.
        import json
        data = json.loads(state.read_bytes())
        data["items"][receipt["id"]]["feedback"]="复看反馈"
        state.write_text(json.dumps(data))
        ledger = state.read_bytes()
        src.write_bytes(current)
        f.apply()  # New installer must still recognize the installed previous body.
        self.assertEqual(self.adapter.read_bytes(),old_adapter)
        for target in (current,prior):
            original = self.exe.read_bytes()
            self.exe.write_bytes(HEADER+target)
            self.reject()  # Even another approved body cannot silently change the runtime pin.
            self.exe.write_bytes(original)
            f.apply(rollback=True)
            self.assertFalse(self.adapter.exists())
            self.exe.write_bytes(HEADER+target)
            f.apply()
            self.assertEqual(state.read_bytes(),ledger)
            view = f.call(fixture.READ,"liaison")
            self.assertEqual(view["results"],[])
            self.assertIs(view["reviewed"],False if target==current else None)
            self.assertEqual(f.call(fixture.OFFER),receipt)
            self.assertEqual(f.call({},"manager","status")["tracked"],1)
            self.assertEqual(state.read_bytes(),ledger)
        self.assertEqual(self.adapter.read_bytes(),old_adapter)
        self.exe.write_bytes(HEADER+prior+b" ")
        self.reject()
        self.assertEqual(state.read_bytes(),ledger)
        self.exe.write_bytes(HEADER+prior)
        f.apply(rollback=True)
        self.exe.write_bytes(HEADER+prior+b" ")
        f.apply(ok=False)

    @unittest.skipUnless(os.environ.get("EXPLORE_BASE_LEARNING"), "supply the pinned prior learning library")
    def test_learning_pin(self):
        f = self.f
        lib = f.hub/"personal_learning.py"
        current = lib.read_bytes()
        old = Path(os.environ["EXPLORE_BASE_LEARNING"]).read_bytes()
        self.assertEqual(hashlib.sha256(old).hexdigest(),
                         "bce6210cfac834f5e7a8cb2dbdfafe2d5d559759eba5848f64c48688a2ece6e1")
        self.check_library(f,lib,current,old)

    @unittest.skipUnless(os.environ.get("EXPLORE_QUEUE_BASE"), "supply the pre-queue library")
    def test_queue_library_pin(self):
        f = self.f
        lib = f.hub/"personal_learning.py"
        old = Path(os.environ["EXPLORE_QUEUE_BASE"]).read_bytes()
        self.assertEqual(hashlib.sha256(old).hexdigest(),
                         "421d7e28f9d3319940e65725e506221c0f2329e924d5607200536840c7b854bc")
        self.check_library(f,lib,lib.read_bytes(),old)

    def check_library(self,f,lib,current,old):
        self.assertNotEqual(old,current)
        f.call(fixture.PAGE,cmd="wiki")
        receipt = f.call(fixture.OFFER)
        state = f.hub/"state.json"
        ledger = state.read_bytes()
        for active,target in ((current,old),(old,current)):
            lib.write_bytes(target)
            self.reject()
            lib.write_bytes(active)
            f.apply(rollback=True)
            lib.write_bytes(old+b" ")
            f.apply(ok=False)
            self.assertFalse(self.adapter.exists())
            lib.write_bytes(target)
            f.apply()
            self.assertEqual(f.call(fixture.READ)["results"],[])
            self.assertEqual(f.call(fixture.OFFER),receipt)
            self.assertEqual(state.read_bytes(),ledger)
