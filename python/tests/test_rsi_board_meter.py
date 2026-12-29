"""All fixtures temporary. No home directory lookup and no model calls."""
from pathlib import Path
from collections import Counter
import json
import io
import os
import sys
import sqlite3
import tempfile
import unittest
from datetime import datetime,timezone

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
import rsi_board_meter as m

MID='01a2b532-0873-7742-9f06-555aaf711111'
TID='01a2b532-0873-7742-9f06-555aaf712222'
K=('blue','rsi-test-day','brief-review')
Q=('blue','rsi-test-day','brief-test')
A=(110,70,15,7,125)
POINT=m.clock_id(TID)
def pack(t):
    return dict(zip(m.FIELDS,t))

def fixture(terminal=True,dup=False,conflict=False,task=None,aborted=False,skew=False,role='manager',extra=False):
    rows=[]
    def emit(at,kind,**payload):
        stamp=datetime.fromtimestamp((POINT+at)/1000,timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
        rows.append(dict(timestamp=stamp,type=kind,payload=payload))
    def event(at,name,**kw):
        emit(at,"event_msg",type=name,**kw)
    emit(-500,"session_meta",id=MID)
    event(0,"task_started",turn_id=TID,turn_attribution={"turn_trigger":"app_tool_send_message"})
    emit(20,"turn_context",turn_id=TID)
    emit(50,"response_item",type="message",content="rsi-test-day must never be treated as a key")
    emit(75,"response_item",type="custom_tool_call",call_id="call_A",input="safe")
    val=pack(A)
    usage=dict(thread_id=MID,turn_id=TID,response_id="resp-A",usage=val,thread_token_usage=val,turn_token_usage=val)
    emit(80,"token_usage_record",**usage)
    if dup or conflict:
        emit(85,"token_usage_record",**dict(usage,usage=pack((109,70,16,7,125)) if conflict else val))
    if task:
        it=dict(type="McpToolCall",tool="team_context.submit",server="team_context",status="completed",
            arguments=dict(team_id=K[0],actor_host_id="local",actor_thread_id=MID,submission=dict(taskId=task)))
    else:
        it=dict(type="CommandExecution",status="completed",exit_code=0,command="exec rsi-test-day")
    def finished():
        event(370,"item_completed",item=it,started_at_ms=POINT+100,completed_at_ms=POINT+350,
              thread_id=MID,turn_id=TID)
    if not extra:
        finished()
    emit(400,"response_item",type="custom_tool_call_output",call_id="call_A",output="not a source")
    info=dict(total_token_usage=val,last_token_usage=val)
    event(420,"token_count",info=info)
    if dup:
        event(421,"token_count",info=info)
    if extra:
        finished()
    if aborted:
        event(450,"turn_aborted",turn_id=TID)
    if terminal:
        event(500,"task_complete",turn_id=MID if skew else TID)
    return b''.join(json.dumps(r,separators=(',',':')).encode()+b'\n' for r in rows)


class Meter(unittest.TestCase):
    def setUp(self):
        m.CACHE.clear()
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.execute('create table threads(id text,rollout_path text)')
        self.path=self.root/'sessions'/('log-'+MID+'.jsonl')
        self.path.parent.mkdir()
        self.db.execute("insert into threads values(?,?)",(MID,str(self.path)))

    def members(self,keys=(K,),ts=210,**args):
        self.path.write_bytes(fixture(**args))
        return self.read(keys,ts)
    def read(self,keys=(K,),ts=210):
        return m.read_member(self.db,self.root,MID,"Manager",[(POINT+ts,k,'') for k in keys],{},set(),{})
    def test_direct(self):
        q=self.members()[TID]
        self.assertEqual(q[2],A)
        self.assertEqual(q[4],[(b'call_A',(K,),A)])
        self.assertEqual(m.totals([A])['total'],125)
    def test_echo_and_async(self):
        q=self.members(dup=True,extra=True)[TID]
        self.assertEqual(q[2:4],(A,1))
    def test_not_by_time_or_text(self):
        self.assertFalse(self.members(ts=380))
        self.assertFalse(self.members([('blue','different','different-item')]))
    def test_bad_terminal(self):
        for flag in (dict(terminal=False),dict(aborted=True),dict(skew=True),dict(conflict=True)):
            self.assertFalse(self.members(**flag))
    def test_late_then_remove(self):
        self.assertFalse(self.members(terminal=False))
        self.path.write_bytes(fixture())
        self.assertTrue(self.read())
        self.assertTrue(self.read())
        self.path.unlink()
        with self.assertRaises(OSError):self.read()
    def test_mixed_turn_and_multiple_items(self):
        self.assertEqual(self.members([K,Q])[TID][4][0][1],(K,Q))
        self.assertFalse(self.members([K,('blue','second-round','rsi-test-day')]))
    def test_archived_and_escape(self):
        self.assertTrue(self.members())
        archived=self.root/'archived_sessions'/self.path.name
        archived.parent.mkdir(); self.path.rename(archived)
        self.db.execute("update threads set rollout_path=?",(str(archived),))
        self.assertTrue(self.read())
        self.path.symlink_to(archived)
        self.db.execute("update threads set rollout_path=?",(str(self.path),))
        with self.assertRaises(ValueError):self.read()
        self.db.execute("update threads set rollout_path=?",(str(self.root/self.path.name),))
        with self.assertRaises(ValueError):self.read()
    def test_no_premature_charge(self):
        self.path.write_bytes(fixture(terminal=False))
        pending=set()
        def read():
            return m.read_member(self.db,self.root,MID,"Manager",[(POINT+210,K,'')],{},set(),{},pending)
        self.assertEqual(read(),{})
        self.assertEqual(pending,{K})
        pending.clear();self.assertFalse(read());self.assertEqual(pending,{K})
        pending.clear();self.path.write_bytes(fixture())
        self.assertIn(TID,read());self.assertFalse(pending)

    def test_automatic_without_historical_aliases(self):
        store=self.root/'state_5.sqlite'
        target=sqlite3.connect(store); self.db.commit(); self.db.backup(target);target.close()
        self.path.write_bytes(fixture())
        reg_path=self.root/'registry.json'; state_path=self.root/"state.json"
        live=dict(id='lead',role="Manager",lifecycle="active",binding=dict(hostId="local",status="bound",threadId=MID))
        member=dict(live,binding=dict(live["binding"]),onboarding=dict(confirmedReceipt=True))
        migration=dict(migrationId="move",sourceSha256="0"*64,sourceVersion=2)
        team=dict(id=K[0],revision=3,leaderMemberId='lead',members=[member],runtime=dict(**migration,statePath=str(state_path)))
        registry=dict(registryId="test",teams=[team])
        reg_path.write_text(json.dumps(registry))
        state=dict(registry=dict(registryPath=str(reg_path),registryId="test",teamId=K[0],phase="active",teamRevision=3,
                 readyMemberIds=['lead'],**migration),team=dict(id=K[0]),members=[live],rounds=[],events=[],tasks=[])
        state_path.write_text(json.dumps(state))
        policy=dict(schema=1,since=m.START,registry=str(reg_path),registryId="test",proofRoot=str(self.root),
                    tasks=[],claims=[],origins=[])
        items={K:dict(history=[dict(op='measure',actor='system',at=datetime.fromtimestamp(
                     (POINT+210)/1000,timezone.utc).isoformat())])}
        def run():
            return m.collect(policy,reg_path,registry,items,{K},[],self.root)
        for _ in range(2):
            rows,joint,detail,conflicts,summary,pending=run()
            self.assertEqual(summary["state"],"ready")
            self.assertEqual([x["total"] for x in rows],[125])
            self.assertEqual(detail[K]["Manager"]["cached"],70)
        self.path.write_bytes(fixture(terminal=False))
        self.assertEqual(run()[-1],{K})
        self.path.write_bytes(fixture())
        live["binding"]["status"]="pending"
        state_path.write_text(json.dumps(state))
        self.assertFalse(run()[0])
        self.assertEqual(run()[4]['state'],"limited")

    def test_misbound(self):
        self.path.write_bytes(fixture().replace(MID.encode(),TID.encode()))
        with self.assertRaises(ValueError):self.read()
        self.db.execute("insert into threads values (?,?)",(MID,str(self.path)))
        with self.assertRaises(ValueError):self.read()
    def test_worker(self):
        self.path.write_bytes(fixture(task="t1"))
        read=lambda task:m.read_member(self.db,self.root,MID,"Worker",[],{task:('blue',[POINT+200])},set(),{})
        self.assertEqual(read("t1")[TID][5],{"t1"})
        self.assertFalse(read("t2"))
    def test_counter_disagreement(self):
        for data in ((10,11,1,0,11),(1,0,2,3,3),(18,0,1,0,18),(True,0,2,0,3)):
            with self.assertRaises(ValueError):m.amounts(pack(data))
        with self.assertRaises(ValueError):m.increment(A,dict(total_token_usage=pack(m.ZERO),last_token_usage=pack(A)))
        raw=fixture().replace(b'"total_tokens":125',b'"total_tokens":126',1)
        self.path.write_bytes(raw)
        with self.assertRaises(ValueError):self.read()
    def test_digest(self):
        state=dict(events=[dict(type='submit',at=m.START,taskId='t',roundId=K[1],
                        submission=dict(artifacts=[dict(sha256='a'*64)]))])
        keys={K:dict(history=[dict(op='measure',ref='tag-'+'a'*24)])}
        self.assertEqual(m.artifact_index(state,keys),{"t":{K}})
        state["events"][0]["roundId"]="red"
        self.assertFalse(m.artifact_index(state,keys))
    def test_dedup_join_and_time(self):
        a=('d','d',(K,),'Worker',A,1)
        b=('e','e',(K,Q),'Liaison',A,1)
        direct,joint,roles,bad=m.group_costs([a,a,b,b],[],Counter())
        self.assertFalse(bad)
        self.assertEqual((len(direct),len(joint)),(1,1))
        self.assertEqual(roles[K]["Worker"]["cached"],70)
        items={k:dict(tokens=dict(total=None,coverage='missing')) for k in (K,Q,('green',K[1],K[2]))}
        items[K]['tokens']=direct[0]
        rounds=m.rounds(items,joint)
        self.assertEqual((rounds[0]['total'],rounds[0]['cached'],rounds[1]['total']),(250,140,None))
    def test_conflicts(self):
        a=('d','d',(K,),'Worker',A,1)
        for b in [('d','e',(K,),'Worker',A,1),('d','d',(Q,),'Worker',A,1)]:
            direct,joint,_,bad=m.group_costs([a,b],[],Counter())
            self.assertIn(K,bad)
            self.assertTrue(not direct and not joint)
        self.assertEqual(m.group_costs([a],[dict(team='blue',round=K[1],id=K[2],receiptId='d',source='Codex')],Counter())[0],[])
    def test_not_resolved_by_alias(self):
        # An unbound actor cannot inherit the former actor's receipts.
        member=dict(role='Manager',lifecycle='active',binding=dict(hostId='local',threadId=MID,status='bound'))
        self.assertTrue(m.binding(member,'Manager',MID))
        self.assertFalse(m.binding(member,'Manager',TID))
        member["binding"]["status"]="pending"
        self.assertFalse(m.binding(member,'Manager',MID))
    def test_prior_or_future_unregistered(self):
        t={K:dict(tokens={"total":None,"coverage":"missing"})}
        self.assertEqual(m.rounds(t,[])[0]["total"],None)
        policy=dict(schema=1,since='2024-01-01',registryId='s')
        with self.assertRaises(ValueError):m.collect(policy,None,{},t,set(),[],self.root)

if __name__=="__main__":
    unittest.main()

