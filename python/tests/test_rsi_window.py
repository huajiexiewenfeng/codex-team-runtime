"""Real window writer with synthetic transport -> unchanged snapshot interface."""
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_personal_window as writer
import test_rsi_board_observations as old
board=old.board


class Integration(unittest.TestCase):
    def run_window(self,case):
        t=writer.WindowTest()
        t.setUp()
        self.addCleanup(t.doCleanups)
        getattr(t,case)()
        self.t=t
        self.cfg=t.project/'board.json'
        reg=t.project/'registry.json'
        old.put(reg,teams=[dict(id='demo',name='Demo')])
        old.put(self.cfg,runtimeTeam='demo',registry=str(reg),port=18999,window=str(t.root))

    def view(self):
        return board.snapshot(board.config(self.cfg))

    def check_route(self,case):
        self.run_window(case)
        count=len([1 for _,r in self.t.sent if r=='manager'])
        result=self.view()
        self.assertEqual(result['observations'],dict(scans=count,localComplete=count,first=count,closed=count))
        self.assertEqual(result['teams'][0]['issues'],0)

    def test_full(self):
        self.check_route('test_full')

    def test_busy(self):
        self.check_route('test_busy')

    def test_local_quiet(self):
        self.run_window('test_quiet')
        c=self.view()['windowCoverage']
        self.assertEqual(c['counts'],dict(scans=5,localComplete=5,first=0,closed=0))
        self.assertEqual((c['oldLocal'],c['noSend']),(0,5))

    def test_local_busy(self):
        self.run_window('test_both_busy')
        c=self.view()['windowCoverage']
        self.assertEqual((c['noSend'],c['counts']['localComplete']),(5,5))

    def test_direct(self):
        self.run_window('test_direct')
        self.assertEqual(self.view()['observations'],dict(scans=5,localComplete=0,first=0,closed=0))

    def test_recovery_readonly(self):
        self.run_window('test_tail')
        files=lambda:{p:p.read_bytes() for p in self.t.root.rglob('*') if p.is_file()}
        before=files()
        for _ in range(2):
            self.assertEqual(self.view()['observations']['closed'],1)
        self.assertEqual(before,files())
        self.assertEqual(len(self.t.sent),3)

    def test_tampering(self):
        self.run_window('test_full')
        p=self.t.events/'01'
        base=self.view()
        for name,field in [('scan','busy'),('ceo-verified','evidence'),('liaison-verified','receipt'),
                           ('tail','once'),('resume-proof','messages'),('finished','at')]:
            with self.subTest(name=name):
                f=p/(name+'.json')
                raw=f.read_bytes()
                row=json.loads(raw)
                del row[field]
                old.put(f,**row)
                view=self.view()
                self.assertIsNone(view['observations'])
                self.assertEqual(view['teams'][0]['issues'],1)
                self.assertEqual(view['windowCoverage']['counts']['closed'],4)
                self.assertEqual(view['items'],base['items'])
                f.write_bytes(raw)
        for name in ['ceo.md','liaison.md','closed.json','tail.json','resume-proof.json']:
            f=p/name
            raw=f.read_bytes()
            f.unlink()
            self.assertEqual(self.view()['windowCoverage']['rejected'],1)
            f.write_bytes(raw)
            f.chmod(0o600)
        f=p/'resume-proof.json'
        row=json.loads(f.read_bytes())
        row['matched']['manager']='d'*64
        old.put(f,**row)
        self.assertEqual(self.view()['windowCoverage']['rejected'],1)
        marker=self.t.root/'once.json'
        old.put(marker,**dict(json.loads(marker.read_bytes()),window=2))
        self.assertTrue(self.view()['windowCoverage']['unavailable'])

    def test_boundaries(self):
        self.run_window('test_direct')
        for i,n in enumerate((192,193,288,289),1):
            p=self.t.events/str(n)
            (self.t.events/f'{i:02d}').rename(p)
            f=p/'result.json'
            old.put(f,**dict(json.loads(f.read_bytes()),seq=n))
        (self.t.events/'05').rename(self.t.project/'unused')
        c=self.view()['windowCoverage']
        self.assertEqual((c['start'],c['end'],c['counts']['scans'],c['gaps'],c['unsupported']),
                         (192,288,3,94,1))
        (self.t.events/'0193').mkdir()
        c=self.view()['windowCoverage']
        self.assertEqual((c['counts']['scans'],c['rejected']),(2,2))

    def test_prefixes(self):
        self.run_window('test_full')
        p=self.t.events/'01'
        order=['scan.json','result.json','candidate.json']
        for r in ('ceo','liaison'):
            order.extend(r+x for x in ('-intent.json','-transport.json','.md','.json','-verified.json'))
        order+=['manager-intent.json','manager-transport.json','closed.json','tail.json',
                'resume-proof.json','finished.json']
        for name in reversed(order):
            (p/name).unlink()
            c=self.view()['windowCoverage']
            self.assertEqual((c['rejected'],c['counts']['closed']),(0,4),name)

    def test_legacy_rotation(self):
        import test_personal_flow
        t=test_personal_flow.Flow('test_rotation')
        t.setUp()
        self.addCleanup(t.doCleanups)
        t.test_rotation()
        c=board._coverage(t.root)
        self.assertEqual(c['rejected'],0)
        self.assertEqual(c['counts'],dict(scans=5,localComplete=3,first=5,closed=5))
        for event in (t.root/'events').iterdir():
            (event/'ceo.md').write_text('note')
            (event/'liaison.md').write_text('note')
        self.assertEqual(board._coverage(t.root)['counts'],c['counts'])

    def test_tail_guard(self):
        import fcntl
        import os
        t=writer.WindowTest()
        t.setUp()
        self.addCleanup(t.doCleanups)
        t.outage=8
        with self.assertRaises(writer.window._Unavailable):
            t.start_run()
        before=list(t.sent)
        end=t.root/'exit.json'
        saved=end.read_bytes()
        old.put(end,**dict(json.loads(saved),status='wrong_turn'))
        with self.assertRaises(ValueError):
            t.restore()
        end.write_bytes(saved)
        fd=os.open(t.root,os.O_RDONLY|os.O_DIRECTORY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                t.restore()
        finally:
            os.close(fd)
        stop=t.root/'STOP'
        stop.touch()
        with self.assertRaises(ValueError):
            t.restore()
        stop.unlink()
        tail=t.events/'01/tail.json'
        saved=tail.read_bytes()
        tail.unlink()
        with self.assertRaises((ValueError,OSError)):
            t.restore()
        tail.write_bytes(saved)
        tail.chmod(0o600)
        self.assertEqual(board.observations(t.root)['closed'],0)
        self.assertEqual(t.restore(),'recovered_closed')
        self.assertEqual(t.sent,before)
        self.assertEqual(board.observations(t.root)['closed'],1)

    def test_expired(self):
        self.run_window('test_after_expiry')
        self.assertEqual(self.view()['observations']['closed'],0)
        self.assertEqual(len(self.t.sent),3)

    def test_quiet_proof(self):
        t=writer.WindowTest()
        t.setUp()
        self.addCleanup(t.doCleanups)
        t.advance=False
        t.expired()
        self.assertEqual(board.observations(t.root),dict(scans=5,first=5,localComplete=5,closed=0))
        f=t.events/'01/ceo-verified.json'
        old.put(f,**dict(json.loads(f.read_bytes()),evidence='a'*64))
        self.assertEqual(board._coverage(t.root)['rejected'],1)

    def test_legacy_mixed_segment(self):
        t=old.Observations()
        t.setUp()
        self.addCleanup(t.doCleanups)
        for n in range(37,65):
            p=t.make(n,status="candidate" if n==64 else "quiet" if n>=52 else "direct")
            for f in p.iterdir():
                if f.name not in ("scan.json","result.json","candidate.json"):
                    f.unlink()
            if n!=64:
                record=json.loads((p/"result.json").read_bytes())
                if n==63:
                    record.update(reason="seen",diag=dict(stage="seen"))
                old.put(p/"result.json",**dict(record,route="none",first_role=None))
                old.put(p/"finished.json",status="no_send",at=3)
        c=board.snapshot(board.config(t.cfg))["windowCoverage"]
        self.assertEqual(c["counts"],dict(scans=28,localComplete=12,first=0,closed=0))
        self.assertEqual((c["oldLocal"],c["start"],c["end"],c["gaps"]),(1,37,64,0))

    def test_worker_heads(self):
        for role in ('worker','dynamic','active'):
            with self.subTest(role=role):
                class Extra(writer.WindowTest):
                    def send(t,cfg,recipient,text,left):
                        result=super().send(cfg,recipient,text,left)
                        if recipient=='manager' and t.sent[-1][0]=='01':
                            t.sleep(1)
                            if role=='active':
                                t.add('worker','unrelated')
                                t.history['worker'][0].update(status='inProgress',completedAt=None)
                            else:
                                t.add(role,'work')
                                envelope=('<codex_delegation><source_thread_id>'+cfg['threads']['manager']+
                                          '</source_thread_id><input>work '+text.split()[-1]+'</input></codex_delegation>')
                                t.history[role][0]['items'][0]=dict(type='functionCallOutput',
                                    namespace='codex_app',name='send_message_to_thread',output=envelope)
                        return result
                t=Extra('test_full')
                t.setUp()
                try:
                    t.test_full()
                    self.assertEqual(board._coverage(t.root)['counts']['closed'],5)
                    f=t.events/'01/resume-proof.json'
                    proof=json.loads(f.read_bytes())
                    if role=='active':
                        proof['busy'].remove('worker')
                    else:
                        row=proof['chain'][role][-1]
                        start=row['startedAt']
                        row['startedAt']=proof['chain']['manager'][-1]['startedAt']
                        old.put(f,**proof)
                        self.assertEqual(board._coverage(t.root)['counts']['closed'],4)
                        row['startedAt']=start
                        row['source']='0'*64
                    old.put(f,**proof)
                    self.assertEqual(board._coverage(t.root)['counts']['closed'],4)
                finally:
                    t.doCleanups()

    def test_sidecars(self):
        self.run_window('test_full')
        p=self.t.events/'01'
        for name in ('work','ceo-evidence'):
            (p/name).mkdir()
            (p/name/'ignored').symlink_to(p)
        self.assertEqual(self.view()['observations']['closed'],5)
        (p/'work').rename(p/'other')
        self.assertEqual(self.view()['windowCoverage']['rejected'],1)
        (p/'other').rename(p/'work')
        (p/'work'/'ignored').unlink()
        (p/'work').rmdir()
        (p/'work').symlink_to(p)
        self.assertEqual(self.view()['windowCoverage']['rejected'],1)
        (p/'work').unlink()
        (p/'ceo.md').unlink()
        self.assertEqual(self.view()['windowCoverage']['rejected'],1)

    def test_end_times(self):
        self.run_window('test_full')
        p=self.t.events/'01'
        for name in ('finished','resume-proof'):
            with self.subTest(name=name):
                f=p/(name+'.json')
                raw=f.read_bytes()
                row=json.loads(raw)
                if name=='finished':
                    row['at']=self.t.start+1320
                else:
                    row['chain']['manager'][-1]['completedAt']+=500
                old.put(f,**row)
                c=self.view()['windowCoverage']
                f.write_bytes(raw)
                self.assertEqual((c['rejected'],c['counts']['closed']),(1,4))

    def test_mid_read(self):
        self.run_window('test_full')
        original=board._single
        def change(p,*args):
            if p.name=='05':
                (self.t.events/'01/finished.json').write_text('{}')
            return original(p,*args)
        with writer.patch.object(board,'_single',change):
            c=self.view()['windowCoverage']
        self.assertEqual((c['counts']['closed'],c['pending'],c['partial']),(4,1,True))

    def test_sealed_intensive(self):
        import test_personal_night
        t=test_personal_night.Night('test_boost_full_window')
        t.setUp()
        self.addCleanup(t.doCleanups)
        t.test_boost_full_window()
        cfg=t.base/'board.json'
        reg=t.base/'registry.json'
        old.put(reg,teams=[dict(id='demo',name='Demo')])
        old.put(cfg,runtimeTeam='demo',registry=str(reg),port=18999,window=str(t.root))
        def view():
            return board.snapshot(board.config(cfg))['windowCoverage']
        c=view()
        self.assertEqual(c['counts'],dict(scans=288,localComplete=285,first=284,closed=3))
        self.assertEqual((c['limit'],c['unsupported'],c['rejected']),(288,0,0))
        (t.root/'events/289').mkdir()
        self.assertEqual(view()['unsupported'],1)
        marker=t.root/'once.json'
        once=json.loads(marker.read_bytes())
        old.put(marker,**dict(once,window=9))
        self.assertTrue(view()['unavailable'])
        marker.unlink()
        self.assertTrue(view()['unavailable'])
        (t.root/'pins.json').unlink()
        self.assertEqual(view()['limit'],192)
        for day,limit in [(dict(t.cfg['day'],fresh_every=True),None),
                          (dict(t.cfg['day'],interval_seconds=301),None),
                          (dict(t.cfg['day'],interval_seconds=1200),3)]:
            if limit is not None:
                del day['intensive']
            old.put(t.root/'config.json',**dict(t.cfg,day=day,max_wakes=limit))
            pins=t.api['pins'](t.root)
            old.put(t.root/'pins.json',**pins)
            old.put(marker,**dict(once,pins=t.api['digest'](t.api['encode'](pins))))
            c=view()
            if limit is None:
                self.assertTrue(c['unavailable'])
            else:
                self.assertEqual((c['limit'],c['unsupported']),(192,97))
                self.assertNotIn('fromAt',c)
                self.assertNotIn('untilAt',c)

    def test_quiet_and_unfinished_replay(self):
        t=writer.WindowTest()
        t.setUp()
        self.addCleanup(t.doCleanups)
        t.advance=False
        t.expired()
        self.assertEqual(board.observations(t.root)['first'],5)
        first=t.events/'01/ceo-verified.json'
        later=t.events/'03/ceo-verified.json'
        old.put(first,**dict(json.loads(first.read_bytes()),turn=json.loads(later.read_bytes())['turn']))
        for n in (None,'01','03'):
            if n:
                (t.events/n/'finished.json').unlink()
            c=board._coverage(t.root)
            self.assertEqual((c['counts']['first'],c['rejected'],c['counts']['closed']),(4,1,0))

    def test_chain_includes_anchor(self):
        self.run_window('test_full')
        f=self.t.events/'01/resume-proof.json'
        proof=json.loads(f.read_bytes())
        rows=proof['chain']['manager']
        while len(rows)<33:
            rows.append(dict(rows[-1],turn=old.sha(str(len(rows)).encode()),message='1'*64))
            if len(rows)>=32:
                proof['turns']['manager']=rows[-1]['turn']
                old.put(f,**proof)
                c=self.view()['windowCoverage']
                self.assertEqual((c['counts']['closed'],c['rejected']),
                                 (5,0) if len(rows)==32 else (4,1))

    def quiet_with_notes(self):
        class Notes(writer.WindowTest):
            def send(t,cfg,role,text,left):
                event=Path(text.split()[-1])
                t.advance=event.name=="03" and role=="ceo"
                if not t.advance:
                    note=event/(role+".md")
                    note.write_text("synthetic-private-note")
                    note.chmod(0o600)
                return super().send(cfg,role,text,left)
        t=Notes()
        t.setUp()
        self.addCleanup(t.doCleanups)
        t.expired()
        self.assertEqual(t.sent[:4],[("01","ceo"),("02","liaison"),("03","ceo"),("03","liaison")])
        self.assertFalse(any(role=="manager" for _,role in t.sent))
        self.cfg=t.project/"board.json"
        reg=t.project/"registry.json"
        old.put(reg,teams=[dict(id="demo",name="Demo")])
        old.put(self.cfg,runtimeTeam="demo",registry=str(reg),port=18999,window=str(t.root))
        return t.events

    def test_quiet_notes(self):
        events=self.quiet_with_notes()
        for seq,role in (("01","ceo"),("02","liaison"),("03","liaison")):
            p=events/seq
            proof=json.loads((p/(role+"-verified.json")).read_bytes())
            self.assertIs(proof["advance"],False)
            self.assertIsNone(proof["evidence"])
            self.assertEqual(json.loads((p/"finished.json").read_bytes())["status"],"quiet")
        view=self.view()
        self.assertNotIn("synthetic-private-note",str(view))
        self.assertNotIn(str(events),str(view))
        self.assertEqual(view["observations"],dict(scans=5,localComplete=5,first=5,closed=0))
        p=events/"01"
        (p/"finished.json").unlink()
        c=self.view()["windowCoverage"]
        self.assertEqual((c["unfinished"],c["counts"]["first"],c["counts"]["closed"]),(1,5,0))
        (p/"ceo-verified.json").unlink()
        c=self.view()["windowCoverage"]
        self.assertEqual((c["unfinished"],c["counts"]["first"],c["rejected"]),(1,4,0))

    def test_quiet_note_guards(self):
        import os
        events=self.quiet_with_notes()
        p=events/"01"
        note=p/"ceo.md"
        def rejected():
            c=self.view()["windowCoverage"]
            self.assertEqual((c["rejected"],c["counts"]["first"],c["counts"]["closed"]),(1,4,0))
        for content in (b"",b" \n",bytes([255]),b"x"*8193):
            note.write_bytes(content)
            rejected()
        note.write_bytes(b"x"*8192)
        self.assertEqual(self.view()["windowCoverage"]["rejected"],0)
        note.chmod(0o644)
        rejected()
        note.chmod(0o600)
        peer=events.parent/"peer"
        note.rename(peer)
        note.symlink_to(peer)
        rejected()
        note.unlink()
        os.link(peer,note)
        rejected()
        peer.unlink()
        for name in ("unknown.md","liaison.md","closed.json"):
            extra=p/name
            extra.write_text("extra")
            rejected()
            extra.unlink()
        for f,field,value in [(p/"ceo-verified.json","evidence",old.sha(note.read_bytes())),
                              (p/"ceo-verified.json","advance",True),
                              (p/"ceo-verified.json","receipt","0"*64),
                              (p/"finished.json","status","closed")]:
            raw=f.read_bytes()
            old.put(f,**dict(json.loads(raw),**{field:value}))
            rejected()
            f.write_bytes(raw)
        (events/"03/ceo.md").write_text("changed")
        rejected()

    def test_legacy_intensive_expiry(self):
        import test_personal_night
        t=test_personal_night.Night('test_boost_unknown_no_retry')
        t.setUp()
        self.addCleanup(t.doCleanups)
        t.test_boost_unknown_no_retry()
        self.cfg=t.base/'board.json'
        reg=t.base/'registry.json'
        old.put(reg,teams=[dict(id='demo',name='Demo')])
        old.put(self.cfg,runtimeTeam='demo',registry=str(reg),port=18999,window=str(t.root))

        def coverage(now='2030-01-02T00:00:01Z'):
            with writer.patch.object(board.wiki,'now',return_value=now):
                return self.view()['windowCoverage']

        for now,expired in [('2030-01-01T23:59:59.999999Z',False),
                            ('2030-01-02T00:00:00Z',True),
                            ('2030-01-02T08:00:00.000001+08:00',True),
                            ('2030-01-02T00:00:01Z',True)]:
            with self.subTest(now=now):
                c=coverage(now)
                self.assertEqual((c['pending'],c['unfinished']),(int(not expired),int(expired)))
                self.assertEqual((c.get('fromAt'),c.get('untilAt')),(t.cfg['start'],t.cfg['end']))
                self.assertEqual((c['protocol'],c['limit'],c['rejected'],c['partial']),('legacy',288,0,True))
                self.assertEqual(c['counts'],dict(scans=1,localComplete=1,first=0,closed=0))

        original=board._legacy
        def changing(p,*args):
            original(p,*args)
            (p/'scan.json').touch()
        with writer.patch.object(board,'_legacy',changing):
            c=coverage()
            self.assertEqual((c['pending'],c['unfinished'],c['counts']['scans']),(1,0,0))
        old.put(t.root/'config.json',**dict(t.cfg,end='2030-01-01T21:00:00Z'))
        self.assertEqual(coverage(),{'unavailable':True})
        (t.root/'pins.json').unlink()
        (t.root/'once.json').unlink()
        c=coverage()
        self.assertNotIn('untilAt',c)
        self.assertNotIn('fromAt',c)
        self.assertEqual((c['limit'],c['pending'],c['unfinished']),(192,1,0))
        self.assertEqual(t.sent,['liaison'])
