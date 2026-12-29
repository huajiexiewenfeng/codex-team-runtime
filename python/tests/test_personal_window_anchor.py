"""Only the synthetic window's RPC, clock and local queue substitutes."""
from unittest.mock import patch
from uuid import uuid4

import test_personal_window as fixture

n, window = fixture.n, fixture.window


class Anchor(fixture.unittest.TestCase):
    def setUp(self):
        self.w = fixture.WindowTest()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)
        self.event = self.w.events/'01'

    def observe_then(self, outages=8, target='01'):
        w = self.w
        send, sleep = w.send, w.sleep

        def queue(cfg, role, text, left):
            result = send(cfg, role, text, left)
            if w.sent[-1] == (target, 'manager'):
                w.busy.add(role)
                w.history[role][0].update(status='inProgress', completedAt=None)
            return result

        def advance(delta):
            sleep(delta)
            if 'manager' in w.busy:
                w.busy.clear()
                w.history['manager'][0].update(status='completed', completedAt=w.time())
                w.outage = outages
        n.queue, w.sleep = queue, advance

    def interrupted(self):
        with self.assertRaises(window._Unavailable):
            self.w.start_run()
        self.sent = list(self.w.sent)

    def rejected(self):
        with self.assertRaises((ValueError, OSError)):
            self.w.restore()
        self.assertEqual(self.w.sent, self.sent)
        self.assertFalse((self.event/'finished.json').exists())
        self.assertFalse((self.event/'resume-proof.json').exists())

    def test_replaced(self):
        self.observe_then()
        self.interrupted()
        self.w.history['manager'][0]['id'] = str(uuid4())
        self.rejected()

    def test_late(self):
        w = self.w
        w.outage = 8
        self.interrupted()
        row = w.history['manager'][0]
        row['completedAt'] = row['startedAt'] = row['startedAt'] + 1
        self.rejected()

    def test_segment(self):
        self.event = self.w.events/'38'
        self.observe_then(target='38')
        with patch.object(window, '_FIRST_SEQ', 37, create=True):
            self.interrupted()
        self.assertEqual(self.w.restore(), 'recovered_closed')
        self.assertEqual(self.sent, self.w.sent)
        self.assertTrue((self.event/'finished.json').exists())

    def record(self, path):
        return n.parse(n.private(path))

    def check_anchor(self):
        anchor = self.event/'manager-anchor.json'
        row = self.w.history['manager'][0]
        self.assertEqual(self.record(anchor), dict(
            event=self.event.name, tail=n.digest(n.private(self.event/'tail.json')),
            turn=n.digest(row['id'].encode()), startedAt=row['startedAt']))
        digest = n.digest(n.private(anchor))
        proof = self.record(self.event/'resume-proof.json')
        self.assertEqual(proof['managerAnchor'], digest)
        self.assertEqual(proof['recoveryExit'], n.digest(n.private(self.w.root/'exit.json')))
        self.assertTrue((self.event/'finished.json').exists())

    def test_first_at_37(self):
        self.event = self.w.events/'37'
        self.observe_then(target='37')
        with patch.object(window, '_FIRST_SEQ', 37):
            self.interrupted()
        self.assertEqual(self.record(self.w.root/'once.json')['firstSeq'], 37)
        end = self.record(self.w.root/'exit.json')
        self.assertEqual(end['seq'], 37)
        self.assertEqual(end['managerAnchor'], n.digest(n.private(self.event/'manager-anchor.json')))
        self.assertEqual(self.w.restore(), 'recovered_closed')
        self.check_anchor()
        with self.assertRaises(ValueError):
            self.w.restore()
        self.assertEqual(self.w.sent, self.sent)

    def test_unseen(self):
        self.w.outage = 8
        self.interrupted()
        self.assertIsNone(self.record(self.w.root/'exit.json')['managerAnchor'])
        self.assertFalse((self.event/'manager-anchor.json').exists())
        self.assertEqual(self.w.restore(), 'recovered_closed')
        self.check_anchor()
        self.assertEqual(self.sent, self.w.sent)

    def test_seven(self):
        self.observe_then(7)
        self.w.check_continued()
        self.assertEqual(self.w.outage, 0)

    def test_recovery_exit_bytes(self):
        self.event = self.w.events/'39'
        self.observe_then(target='39')
        with patch.object(window, '_FIRST_SEQ', 37):
            self.interrupted()
        path = self.w.root/'exit.json'
        raw = n.private(path) + b'\n'  # Distinguish raw bytes from re-encoding.
        path.write_bytes(raw)
        self.assertEqual(self.w.restore(), 'recovered_closed')
        self.assertEqual(n.private(path), raw)
        self.assertEqual(self.sent, self.w.sent)
        for seq in ('37', '38'):
            self.assertIsNone(self.record(self.w.events/seq/'resume-proof.json')['recoveryExit'])
        self.check_anchor()

    def test_exit_drift_during_recovery(self):
        self.observe_then()
        self.interrupted()
        path = self.w.root/'exit.json'
        raw = n.private(path)
        rpc = self.w.rpc
        for missing in (False, True):
            def mutate(method, args):
                if path.exists():
                    if missing:
                        path.unlink()
                    else:
                        path.write_bytes(raw + b'\n')
                return rpc(method, args)
            self.w.rpc = mutate
            self.rejected()
            self.assertEqual(path.exists(), not missing)
            if not missing:
                self.assertNotEqual(path.read_bytes(), raw)
            path.write_bytes(raw)

    def test_changed_start_within_tail(self):
        # Allow two possible start times between intent and tail, then change only start.
        send = self.w.send

        def delayed(*args):
            result = send(*args)
            if self.w.sent[-1] == ('01', 'manager'):
                self.w.t += 2
            return result
        self.w.send = delayed
        self.observe_then()
        self.interrupted()
        self.w.history['manager'][0]['startedAt'] += 1
        self.rejected()

    def test_late_five_live(self):
        w = self.w
        w.outage = 1
        rpc = w.rpc

        def delayed(method, args):
            if len(w.sent) == 3 and not w.outage:
                w.history['manager'][0].update(startedAt=w.time(), completedAt=w.time())
            return rpc(method, args)
        w.rpc = delayed
        with self.assertRaisesRegex(ValueError, 'wrong_turn'):
            w.start_run()
        self.assertFalse((self.event/'finished.json').exists())

    def test_recovery_conflicts(self):
        self.observe_then()
        self.interrupted()
        row = self.w.history['manager'].pop(0)
        self.rejected()
        self.w.history['manager'][:0] = [dict(row, id=str(uuid4()), startedAt=row['completedAt']), row]
        self.rejected()
        self.w.history['manager'].pop(0)
        for name in ('1', '001', '02'):
            extra = self.w.events/name
            extra.mkdir(mode=0o700)
            self.rejected()
            extra.rmdir()
        for path, changes in (
            (self.w.root/'once.json', [dict(window=1), dict(window=3), dict(firstSeq=True)]),
            (self.w.root/'exit.json', [dict(seq=True), dict(seq=2), dict(managerAnchor=None),
                                      dict(tail='a'*64)]),
            (self.event/'manager-anchor.json', [dict(startedAt=1), dict(event='02')]),
        ):
            raw = n.private(path)
            for change in changes:
                path.write_bytes(n.encode(dict(n.parse(raw), **change)))
                self.rejected()
            path.write_bytes(raw)
        (self.event/'manager-anchor.json').unlink()
        self.rejected()

    def test_second_disconnect(self):
        self.observe_then()
        self.interrupted()
        self.w.outage = 8
        with self.assertRaises(window._Unavailable):
            self.w.restore()
        self.w.history['manager'][0]['id'] = str(uuid4())
        self.rejected()

    def test_unseen_then_interrupted_again(self):
        self.w.outage = 8
        self.interrupted()
        w = self.w
        row = w.history['manager'][0]
        row.update(status='inProgress', completedAt=None)
        w.busy.add('manager')
        sleep = w.sleep

        def advance(delta):
            sleep(delta)
            if w.busy:
                w.busy.clear()
                row.update(status='completed', completedAt=w.time())
                w.outage = 8
        w.sleep = advance
        with self.assertRaises(window._Unavailable):
            w.restore()
        self.assertTrue((self.event/'manager-anchor.json').exists())
        row['id'] = str(uuid4())
        self.rejected()

    def test_segment_gap(self):
        self.event = self.w.events/'38'
        self.observe_then(target='38')
        with patch.object(window, '_FIRST_SEQ', 37):
            self.interrupted()
        (self.w.events/'37/finished.json').unlink()
        self.rejected()
        (self.w.events/'37').rename(self.w.root/'missing')
        self.rejected()


class Sidecars(fixture.unittest.TestCase):
    def exercise(self, first, names, recover):
        w = fixture.WindowTest()
        try:
            w.setUp()
            if first == 'liaison':
                w.busy.add('ceo')
            event = w.events/'01'

            def send(cfg, role, text, left):
                result = w.send(cfg, role, text, left)
                if w.sent[-1] == ('01', 'manager'):
                    for name in names:
                        folder = event/name
                        folder.mkdir(mode=0o700)
                        (folder/'ignored').symlink_to(event)
                    if recover:
                        w.outage = 8
                return result

            n.queue = send
            if recover:
                with self.assertRaises(window._Unavailable):
                    w.start_run()
                self.assertEqual(w.sent[0], ('01', first))
                sent = list(w.sent)
                self.assertEqual(w.restore(), 'recovered_closed')
                self.assertEqual(w.sent, sent)
                self.assertFalse((w.events/'02').exists())
            else:
                w.expired()
            files = n.parse(n.private(event/'tail.json'))['files']
            self.assertTrue(set(names).isdisjoint(files))
            self.assertEqual(n.parse(n.private(event/'finished.json'))['status'], 'closed')
        finally:
            w.doCleanups()

    def test_work_products(self):
        for first in ('ceo', 'liaison'):
            for names in (('work',), ('ceo-evidence',), ('work','ceo-evidence')):
                for recover in (True, False):
                    with self.subTest(first=first, names=names, recover=recover):
                        self.exercise(first, names, recover)

    def test_untrusted_entries(self):
        for recover in (True, False):
            for kind in ('file', 'link', 'unknown', 'foreign'):
                with self.subTest(recover=recover, kind=kind):
                    self.reject_entry(recover, kind)

    def reject_entry(self, recover, kind):
        w = fixture.WindowTest()
        try:
            w.setUp()
            event = w.events/'01'
            side = event/'work'
            def add():
                if kind == 'file':
                    side.touch()
                elif kind == 'link':
                    side.symlink_to(event)
                elif kind == 'unknown':
                    (event/'extra').mkdir()
                else:
                    side.mkdir()

            def send(cfg, role, text, left):
                result = w.send(cfg, role, text, left)
                if w.sent[-1] == ('01', 'manager'):
                    add()
                return result

            if recover:
                w.outage = 8
                with self.assertRaises(window._Unavailable):
                    w.start_run()
                add()
            else:
                n.queue = send
            path = type(side)
            original = path.lstat

            def metadata(p):
                st = original(p)
                if p == side and kind == 'foreign':
                    return fixture.os.stat_result((*st[:4], st.st_uid+1, *st[5:]))
                return st

            with patch.object(path, 'lstat', metadata), self.assertRaisesRegex(ValueError, 'changed'):
                (w.restore if recover else w.start_run)()
            self.assertEqual(len(w.sent), 3)
            self.assertFalse((event/'finished.json').exists())
        finally:
            w.doCleanups()


class SegmentDrift(fixture.unittest.TestCase):
    def test_recheck(self):
        for phase in ('rpc', 'postproof'):
            for kind in ('alias', 'future', 'missing', 'truncate', 'rewrite', 'link',
                         'unknown', 'stop', 'work', 'ceo-evidence'):
                with self.subTest(phase=phase, kind=kind):
                    case = Anchor()
                    try:
                        case.setUp()
                        case.observe_then(target='39')
                        with patch.object(window, '_FIRST_SEQ', 37):
                            case.interrupted()
                        self.exercise(case.w, phase, kind)
                    finally:
                        case.doCleanups()

    def exercise(self, w, phase, kind):
        previous, target = w.events/'37', w.events/'39'
        done = previous/'finished.json'
        proof = target/'resume-proof.json'
        sent = list(w.sent)
        changed = False

        def drift():
            nonlocal changed
            if changed:
                return
            changed = True
            if kind == 'alias':
                (w.events/'039').mkdir()
            elif kind == 'future':
                (w.events/'40').mkdir()
            elif kind in ('missing', 'link'):
                moved = previous.rename(w.project/'moved')
                if kind == 'link':
                    previous.symlink_to(moved, target_is_directory=True)
            elif kind == 'truncate':
                done.write_bytes(b'')
            elif kind == 'rewrite':
                done.write_bytes(n.encode(dict(n.parse(n.private(done)), status='quiet')))
            elif kind == 'unknown':
                (target/'extra.json').touch()
            elif kind == 'stop':
                (w.root/'STOP').touch()
            else:
                (target/kind).mkdir()
                (target/kind/'ignored').symlink_to(target)

        rpc, save = w.rpc, n.save

        def read(*args):
            if phase == 'rpc':
                drift()
            return rpc(*args)

        def write(path, value):
            save(path, value)
            if phase == 'postproof' and path == proof:
                drift()

        valid = kind in ('work', 'ceo-evidence')
        with patch.object(w, 'rpc', read), patch.object(n, 'save', write):
            if valid:
                self.assertEqual(w.restore(), 'recovered_closed')
            else:
                with self.assertRaises((ValueError, OSError)):
                    w.restore()
        self.assertTrue(changed)
        self.assertEqual(proof.exists(), valid or phase == 'postproof')
        self.assertEqual((target/'finished.json').exists(), valid)
        if not valid and proof.exists():
            with self.assertRaises((ValueError, OSError)):
                w.restore()
            self.assertFalse((target/'finished.json').exists())
        self.assertEqual(sent, w.sent)
