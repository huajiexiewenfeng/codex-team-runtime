"""Temporary synthetic Manager roots, no service or real ledger."""
from datetime import timedelta
from fractions import Fraction
import subprocess
import sys
import time
import unittest

import test_rsi_review_version as v


class Precision(unittest.TestCase):
    def setUp(self):
        self.case = v.Versions()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.j = self.case.j

    def result(self,name,rate,fields,*,unit="%",direction="higher",target=10,hours=24):
        self.j.goal(name,dict(v.base.BUS,unit=unit,direction=direction,target=target),review_protocol=2)
        self.j.run_goal(name,"合成",lambda:v.base.RESULT)
        at=v.now()
        proof=dict(source="summary",revision=1,guard="pass",publishedAt=(at-timedelta(hours=hours)).isoformat())
        proof.update(fields)
        self.j.observe(name,dict(ref="reading",at=at.isoformat(),count=4,windowHours=24,after=rate),evidence=proof)
        packet=self.j.review_packet(name)
        out=next(r["outcome"] for r in self.case.f.board()["items"] if r["id"]==name)
        for k in ("state","gap","after"):
            self.assertEqual(packet["facts"][k],out[k])
        self.assertEqual(packet["reviewStatus"],out["reviewStatus"])
        self.assertEqual(out["observations"][0]["after"],rate)
        return out,packet["basisId"]

    def test_exact_comparison(self):
        for i,(n,d,scale,direction) in enumerate([
                (7,123,100,"higher"),(1,3,100,"lower"),(2,3,100,"higher"),
                (1,3,1000,"lower"),(1,4,100,"higher")]):
            rate=round(scale*n/d,6)
            proof=dict(displayDecimals=6,numerator=n,denominator=d)
            if scale==1000:
                proof["scale"]=scale
            out,basis=self.result("ratio"+str(i),rate,proof,target=rate,direction=direction,
                                  unit="%" if scale==100 else "‰")
            self.assertTrue(basis)
            gap=Fraction(str(rate))-Fraction(scale*n,d)
            if direction=="lower":
                gap=-gap
            self.assertEqual(out["state"],"miss" if gap>0 else "met")
            self.assertEqual(out["gap"],float(max(0,gap)))
        out,_=self.result("actual",5.691057,dict(displayDecimals=6,numerator=7,denominator=123))
        self.assertEqual(out["gap"],float(Fraction(530,123)))

    def test_disqualified(self):
        valid=dict(numerator=12,denominator=100)
        for i,(fields,hours,status) in enumerate([
                (valid,6,"observing"),(valid,25,"conflict"),({},24,"observing"),
                (dict(valid,guard="fail"),24,"blocked"),(dict(valid,guard="unknown"),24,"observing"),
                (dict(valid,denominator=1000),24,"conflict"),(dict(valid,scale=1000),24,"conflict")]):
            out,basis=self.result("bad"+str(i),12,fields,hours=hours)
            self.assertIsNone(basis)
            self.assertEqual(out["reviewStatus"]["state"],status)
            self.assertEqual(out["state"],"conflict" if status=="conflict" else "pending")
            self.assertIsNone(out["gap"])
        for i,(value,extra) in enumerate([(5.691058,dict(displayDecimals=6)),(5.691057,{})]):
            out,basis=self.result("wrong"+str(i),value,dict(numerator=7,denominator=123,**extra))
            self.assertIsNone(basis)
            self.assertEqual(out["state"],"conflict")
            self.assertIsNone(out["gap"])

    def test_bad_offset_and_precision(self):
        before=self.case.snapshot()
        for offset in ("+00:60","-12:99","+24:00","-00:00"):
            with self.assertRaises(ValueError):
                self.j.observe.__globals__["instant"]("2025-01-01T01:00:00"+offset)
            with self.assertRaises(ValueError):
                self.j.observe("one",dict(ref="x",at="2025-01-01T01:00:00"+offset,
                                         count=4,after=12,windowHours=24))
            with self.assertRaises(ValueError):
                self.case.observe("x",proof=dict(self.case.proof(v.now()),
                                                 publishedAt="2025-01-01T01:00:00"+offset))
        for bad in (True,6.0,5,"6"):
            with self.assertRaises(ValueError):
                self.case.observe("x",proof=dict(self.case.proof(v.now()),displayDecimals=bad))
        self.assertEqual(before,self.case.snapshot())

    def test_busy_then_release(self):
        self.case.observe("a")
        args=self.case.freeze("seen")
        before=self.case.snapshot()
        code="""import os,fcntl,sys
fd=os.open(sys.argv[1],os.O_RDONLY)
fcntl.flock(fd,fcntl.LOCK_EX)
print('locked',flush=True)
sys.stdin.readline()
"""
        with subprocess.Popen([sys.executable,"-IBS","-c",code,self.j.root],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
            try:
                self.assertEqual(p.stdout.readline(),b"locked\n")
                for action in (self.case.read,self.j.pending,lambda:self.j.follow(**args),
                               lambda:self.case.observe("b"),lambda:self.j.withdraw_goal("one")):
                    start=time.monotonic()
                    with self.assertRaisesRegex(TimeoutError,"unknown"):
                        action()
                    self.assertLess(time.monotonic()-start,2)
            finally:
                p.communicate(b"release\n",timeout=5)
        self.assertEqual(before,self.case.snapshot())
        self.assertEqual(self.case.read()["basisId"],args["expected_basis"])
        self.j.follow(**args)
        self.assertFalse(self.j.pending())
