"""Only synthetic data. No subprocess or OS access to Codex."""
from pathlib import Path
import importlib.util
from types import SimpleNamespace
from unittest.mock import Mock
import unittest

def load(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).parents[1]/"src"/"codex_team_context"/(name+".py"))
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

r=load("personal_reconcile")
night=load("personal_night")


class Chain(unittest.TestCase):
    def setUp(self):
        self.event=Path("/fake/events/01")
        self.cfg=dict(threads={k:"tid-"+k for k in night.ROLES},lab="/fake/validation/window/lab/source")
        self.msg={k:"独立固定指令目标确认工作流程 "+k+" "+str(self.event) for k in night.ROLES[:3]}
        templates={k:v.replace(str(self.event),"{event}") for k,v in self.msg.items()}
        self.cfg.update(message=templates["ceo"],liaison_message=templates["liaison"],
                        manager_message=templates["manager"],
                        day=dict(ceo_review=templates["ceo"],liaison_first=templates["liaison"]))
        self.intents={}
        self.rows={k:[] for k in night.ROLES}
        for k in self.rows:
            self.add(k,1,"anchor")
        self.scan=dict(at=5,turns=self.ids())
        self.cwd="/fake"
        self.n=SimpleNamespace(**vars(night))
        self.n.sp=Mock()
        self.n.sp.Popen.return_value.wait.return_value=0
        self.ws=Mock()
        self.n.WebSocket=lambda *_:self.ws
        self.ws.rpc.side_effect=self.rpc

    def ids(self):
        return {k:r.sha(v[-1]["id"]) for k,v in self.rows.items()}

    def add(self,k,t,text,insert=False):
        first=dict(type="userMessage",content=[dict(type="text",text=text,text_elements=[])])
        if insert:
            first=dict(type="functionCallOutput",namespace="codex_app",name="send_message_to_thread",output=text)
        self.rows[k].append(dict(id=k+str(t),status="completed",startedAt=t,completedAt=t+1,error=None,
                                 itemsView="summary",items=[first,dict(type="agentMessage")]))

    def send(self,k,t):
        self.intents[k]=dict(at=t+.75,turns=self.ids(),message=r.sha(self.msg[k]),target=r.sha("tid-"+k))
        self.add(k,t,self.msg[k])

    def rpc(self,i,method,p):
        if method=="initialize":
            return {}
        tid=p["threadId"]
        if method=="thread/read":
            self.assertIs(p["includeTurns"],False)
            return dict(thread=dict(id=tid,cwd=self.cwd,status=dict(type="notLoaded")))
        self.assertEqual(method,"thread/turns/list")
        self.assertEqual((p["sortDirection"],p["limit"]),("desc",1))
        rows=self.rows[tid[4:]]
        idx=int(p.get("cursor","0"))
        row=rows[-1-idx]
        if p["itemsView"]=="notLoaded":
            row=dict(row,items=[],itemsView="notLoaded")
        return dict(data=[row],nextCursor=str(idx+1) if idx+1<len(rows) else None)

    def check(self):
        return r.reconcile(self.n,self.cfg,self.event,self.scan,self.intents,self.msg,10)

    def test_clean(self):
        self.assertEqual(self.check()["matched"],{})
        for i,k in enumerate(night.ROLES[:3]):
            self.send(k,10+i*3)
        self.assertEqual(self.check()["matched"],{k:self.ids()[k] for k in self.msg})

    def test_interleaved(self):
        self.add("liaison",7,"另一项申请")
        self.send("liaison",9)
        self.add("manager",11,"跨会话独立协调",True)
        self.add("ceo",13,"其他工作")
        self.send("ceo",15)
        target=self.ids()["ceo"]
        self.add("ceo",17,"复查别项")
        self.add("dynamic",19,"无关事项")
        out=self.check()
        self.assertEqual(out["matched"]["ceo"],target)
        self.assertEqual(out["turns"],self.ids())
        self.assertNotIn("其他工作",str(out))
        self.assertNotIn(str(self.event),str(out))
        self.intents["ceo"]["turns"]["manager"]=self.scan["turns"]["manager"]
        self.assertRaises(ValueError,self.check)

    def test_busy(self):
        row=self.rows["worker"][-1]
        for status in ("interrupted","inProgress"):
            row.update(completedAt=None,status=status)
            self.assertEqual(self.check(),{"idle":False})
        row.update(completedAt=3,error={"detail":"bad"})
        self.assertRaises(ValueError,self.check)

    def test_identity(self):
        self.cwd="/wrong"
        self.assertRaises(ValueError,self.check)

    def test_gap(self):
        self.scan["turns"]["dynamic"]="0"*64
        self.assertRaises(ValueError,self.check)

    def test_missing_duplicate(self):
        self.send("ceo",10)
        row=self.rows["ceo"].pop()
        self.assertRaises(ValueError,self.check)
        self.rows["ceo"].append(row)
        self.add("ceo",15,self.msg["ceo"])
        self.assertRaises(ValueError,self.check)

    def test_collision(self):
        for msg in (self.msg["ceo"],self.msg["ceo"]+"改",self.msg["ceo"][:-1]+"9"):
            self.add("worker",10,msg)
            self.assertRaises(ValueError,self.check)
            self.rows["worker"].pop()
        self.add("manager",10,self.msg["manager"])
        self.assertRaises(ValueError,self.check)

    def test_order(self):
        self.send("ceo",10)
        self.send("liaison",12)
        self.intents["liaison"]["turns"]=self.scan["turns"]
        self.assertRaises(ValueError,self.check)

    def test_wrong_binding(self):
        self.send("ceo",10)
        for field in ("target","message","at"):
            intent=self.intents["ceo"]
            old=intent[field]
            intent[field]=12 if field=="at" else "0"*64
            self.assertRaises(ValueError,self.check)
            intent[field]=old

    def test_transition(self):
        self.send("ceo",10)
        def changed(i,method,p):
            if i==12:
                self.add("ceo",13,"独立任务")
            return self.rpc(i,method,p)
        self.ws.rpc.side_effect=changed
        self.assertEqual(self.check(),{"idle":False})

    def test_wrong_template(self):
        self.msg["manager"]+="附加内容"
        self.assertRaises(ValueError,self.check)

    def test_limit_and_unknown(self):
        self.add("worker",8,"独立",True)
        self.rows["worker"][-1]["items"][0]["name"]="unknown"
        self.assertRaises(ValueError,self.check)
        for i in range(32):
            self.add("worker",10+i*2,"无关")
        with self.assertRaisesRegex(ValueError,"chain_limit"):
            self.check()

    def delegated(self, role="worker", sender="manager", at=23, payload=None, extra="", native=True, hops=3):
        for k,t in list(zip(night.ROLES,(10,15,20)))[:hops]:
            self.send(k,t)
        xml=(f"<codex_delegation>\n  <source_thread_id>{self.cfg['threads'][sender]}</source_thread_id>\n"
             f"  <input>{payload or '正式离线验证 '+str(self.event)+'/work'}</input>{extra}\n</codex_delegation>")
        self.add(role,at,xml,native)
        return xml

    def test_post(self):
        xml=self.delegated()
        result=self.check()
        self.assertEqual(result["matched"],{k:self.ids()[k] for k in self.msg})
        entry=result["chain"]["worker"][-1]
        self.assertEqual(entry["source"],r.sha("tid-manager"))
        self.assertEqual(entry["target"],r.sha("tid-worker"))
        self.assertNotIn("正式离线验证",str(result))
        self.add("worker",26,xml,True)
        self.assertRaises(ValueError,self.check)

    def test_review(self):
        self.delegated(role="ceo")
        self.assertNotEqual(self.check()["matched"]["ceo"],self.ids()["ceo"])

    def test_reject_insert(self):
        for case in (dict(sender="dynamic"),dict(at=19),dict(at=20),dict(hops=2),
                     dict(role="liaison"),dict(role="manager"),dict(native=False),
                     dict(extra="<input>more</input>"),dict(payload=self.msg["manager"]),
                     dict(payload="工作 "+self.msg["liaison"].replace("/","&#47;")),
                     dict(payload=str(self.event)+"0/work")):
            with self.subTest(case=case):
                self.setUp()
                self.delegated(**case)
                self.assertRaises(ValueError,self.check)
