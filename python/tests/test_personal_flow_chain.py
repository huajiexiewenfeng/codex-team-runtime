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

r=load("personal_flow_chain")
night=load("personal_night")


class Chain(unittest.TestCase):
    def setUp(self):
        self.event=Path("/fake/events/03")
        self.cfg=dict(threads={k:"tid-"+k for k in night.ROLES},lab="/fake/validation/window/lab/source")
        self.msg={k:"独立固定指令目标确认工作流程 "+k+" "+str(self.event) for k in night.ROLES[:3]}
        templates={k:v.replace(str(self.event),"{event}") for k,v in self.msg.items()}
        self.tpl={k:"新模板"+v for k,v in templates.items()}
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
        self.assertEqual(p["sortDirection"],"desc")
        rows=self.rows[tid[4:]]
        idx=int(p.get("cursor","0"))
        row=rows[-1-idx]
        if p["itemsView"]=="notLoaded":
            return dict(data=[dict(x,items=[],itemsView="notLoaded") for x in rows[::-1][:p["limit"]]])
        return dict(data=[row],nextCursor=str(idx+1) if idx+1<len(rows) else None)

    def view(self):
        return r.snapshot(self.n,self.cfg,10)

    def check(self):
        return r.reconcile(self.n,self.cfg,self.event,self.scan,self.intents,self.msg,10,self.tpl)

    def new(self,first="liaison"):
        self.event=Path("/fake/events/04")
        self.msg={k:self.tpl[k].replace("{event}",str(self.event)) for k in (first,"manager")}

    def busy(self,k,t):
        self.add(k,t,"其他谈话")
        row=self.rows[k][-1]
        row.update(status="interrupted",completedAt=None,items=row["items"][:1])
        return row

    def finish(self,row,t):
        row.update(status="completed",completedAt=t)
        row["items"].append(dict(type="agentMessage"))

    def hop(self,k,t):
        before=self.view()
        self.send(k,t)
        self.intents[k].update(before)

    def test_third_manager_busy(self):
        self.send("ceo",10)
        self.send("liaison",15)
        self.busy("manager",16)
        result=self.check()
        self.assertTrue(result["idle"])
        self.assertEqual(result["busy"],["manager"])
        self.assertEqual(set(result["matched"]),{"ceo","liaison"})
        self.assertNotIn("其他谈话",str(result))

    def test_cross(self):
        self.new()
        a=self.busy("ceo",3)
        self.scan.update(self.view())
        self.hop("liaison",10)
        self.assertEqual(self.check()["turns"]["ceo"],self.scan["turns"]["ceo"])
        self.finish(a,12)
        self.hop("manager",14)
        self.assertTrue(self.check()["idle"])
        self.intents["liaison"]["busy"]=[]
        self.assertRaises(ValueError,self.check)

    def test_reverse(self):
        self.new("ceo")
        self.busy("liaison",7)["status"]="inProgress"
        self.hop("ceo",10)
        self.busy("ceo",12)
        self.hop("manager",14)
        result=self.check()
        self.assertTrue(result["idle"])
        self.assertEqual(set(result["busy"]),{"ceo","liaison"})
        self.assertEqual(result["turns"]["ceo"],result["matched"]["ceo"])

    def test_manager_busy_then_free(self):
        self.new()
        row=self.busy("manager",7)
        self.hop("liaison",10)
        self.assertTrue(self.check()["idle"])
        self.finish(row,13)
        self.hop("manager",14)
        self.assertTrue(self.check()["idle"])
        self.intents["manager"]["busy"]=["manager"]
        self.assertRaises(ValueError,self.check)

    def test_inflight(self):
        self.new()
        self.hop("liaison",10)
        item=self.rows["liaison"][-1]
        item.update(status="inProgress",completedAt=None,items=item["items"][:1])
        self.assertEqual(self.check(),{"idle":False})
        self.finish(item,13)
        self.assertTrue(self.check()["idle"])
        self.add("liaison",15,self.msg["liaison"])
        self.assertRaises(ValueError,self.check)

    def test_early(self):
        self.new()
        self.hop("liaison",10)
        self.rows["liaison"][-1]["startedAt"]=8
        self.assertRaises(ValueError,self.check)

    def test_missing(self):
        self.send("ceo",10)
        self.rows["ceo"].pop()
        self.assertRaises(ValueError,self.check)

    def test_bad_tail(self):
        self.busy("worker",9)
        self.busy("worker",10)
        self.assertRaises(ValueError,self.view)
        self.rows["worker"].pop()
        self.rows["worker"][-1]["error"]={"reason":"private"}
        self.assertRaises(ValueError,self.view)

    def test_identity(self):
        self.cwd="/different"
        self.assertRaises(ValueError,self.view)

    def test_route(self):
        self.send("liaison",10)
        self.assertRaises(ValueError,self.check)

    def test_wrong_thread(self):
        self.new()
        self.add("worker",10,self.msg["manager"])
        self.assertRaises(ValueError,self.check)

    def test_delegation(self):
        self.new("ceo")
        self.hop("ceo",10)
        self.hop("manager",15)
        text=f"<codex_delegation><source_thread_id>tid-manager</source_thread_id><input>请复看 {self.event}/work</input></codex_delegation>"
        self.add("liaison",16,text,True)
        self.assertEqual(self.check()["chain"]["liaison"][-1]["kind"],"delegation")
        self.rows["liaison"][-1]["items"][0]["output"]=text.replace("tid-manager","tid-worker")
        self.assertRaises(ValueError,self.check)

    def test_transition(self):
        self.new()
        self.hop("liaison",10)
        def changed(i,method,p):
            if i==12:
                self.add("liaison",13,"独立任务")
            return self.rpc(i,method,p)
        self.ws.rpc.side_effect=changed
        self.assertEqual(self.check(),{"idle":False})

    def test_time(self):
        self.assertRaises(ValueError,r.snapshot,self.n,self.cfg,0)

    def test_old_snapshot_strict(self):
        self.add("worker",3,"未标记插单")
        self.rows["worker"][-1]["completedAt"]=7
        self.assertRaises(ValueError,self.check)

    def test_busy_cannot_hide_stale(self):
        self.new()
        self.add("worker",6,"已结束")
        self.hop("liaison",10)
        self.intents["liaison"].update(busy=["worker"],turns=self.scan["turns"])
        self.assertRaises(ValueError,self.check)

    def test_active_anchor_forgery(self):
        self.new()
        self.busy("worker",7)
        self.hop("liaison",10)
        self.intents["liaison"]["turns"]["worker"]=self.ids()["worker"]
        self.assertRaises(ValueError,self.check)

    def test_stale_or_mutated(self):
        self.new()
        self.hop("liaison",10)
        self.hop("manager",15)
        self.intents["manager"]["turns"]=self.scan["turns"]
        self.assertRaises(ValueError,self.check)
        self.intents.pop("manager")
        self.rows["manager"].pop()
        self.intents["liaison"]["message"]="0"*64
        self.assertRaises(ValueError,self.check)

    def test_limit(self):
        for i in range(32):
            self.add("worker",10+i*2,"独立插单")
        with self.assertRaisesRegex(ValueError,"chain_limit"):
            self.check()

    def review03(self, recipient="liaison", sender="manager", at=21):
        self.hop("ceo",10)
        self.hop("liaison",14)
        if recipient=="liaison":
            self.busy("ceo",16)
        self.hop("manager",19)
        xml=(f"<codex_delegation><source_thread_id>tid-{sender}</source_thread_id>"
             f"<input>复核新增证据 {self.event}/work</input></codex_delegation>")
        self.add(recipient,at,xml,True)
        return xml

    def test_review03_liaison_with_busy_ceo(self):
        xml=self.review03()
        out=self.check()
        self.assertEqual(out["busy"],["ceo"])
        self.assertEqual(out["chain"]["liaison"][-1]["kind"],"delegation")
        self.assertEqual(out["matched"]["liaison"],r.sha("liaison14"))
        self.add("liaison",24,xml,True)
        with self.assertRaisesRegex(ValueError,"duplicate_delegation"):
            self.check()

    def test_review03_ceo(self):
        self.review03("ceo")
        self.assertEqual(self.check()["matched"]["ceo"],r.sha("ceo10"))

    def test_review03_early(self):
        self.review03(at=18)
        with self.assertRaisesRegex(ValueError,"unmarked_crossing"):
            self.check()

    def test_review03_same_second(self):
        self.review03(at=19)
        with self.assertRaisesRegex(ValueError,"delegation_order"):
            self.check()

    def test_review03_wrong_sender(self):
        self.review03(sender="dynamic")
        with self.assertRaisesRegex(ValueError,"event_collision"):
            self.check()

    def test_review03_missing_manager(self):
        self.review03()
        del self.intents["manager"]
        self.rows["manager"].pop()
        with self.assertRaisesRegex(ValueError,"event_collision"):
            self.check()
