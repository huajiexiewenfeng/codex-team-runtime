"""Real temporary linked Registry and Node adapter, synthetic principals and facts."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from codex_team_context import discovery as ds
from codex_team_context.discovery_front import Operator
from codex_team_context.initiative_front import Initiative

sys.path.insert(0, str(Path(__file__).parent))
from test_discovery_front import Linked
sys.path.pop(0)


class Initiatives(unittest.TestCase):
    def setUp(self):
        self.f = Linked().__enter__()
        self.addCleanup(self.f.__exit__)
        self.cfg = self.f.config
        self.path = self.f.root / "host.json"
        self.before = self.snapshot()
        self.change("grant", self.f.grant)
        self.scope = self.host().call("inbox", {})["scope"]

    def snapshot(self):
        return [p.read_bytes() for p in (self.f.registry, self.f.state)]

    def tearDown(self):
        self.assertEqual(self.before, self.snapshot())

    def change(self, method, req):
        self.path.write_text(json.dumps(self.cfg))
        self.path.chmod(0o600)
        result = Operator(str(self.path)).call(method, req)
        self.cfg["epoch"] = result["epoch"]
        self.path.write_text(json.dumps(self.cfg))

    def host(self, role="liaison"):
        return Initiative(str(self.path), actor=self.cfg[role],
                          turn=self.cfg[role+"Turn"], proof=self.cfg["proof"])

    def append(self, name, category="return"):
        Operator(str(self.path)).call("append", dict(id=name, category=category))
        return self.host("manager").call("reference", dict(scope=self.scope, id=name))["ref"]

    def propose(self):
        ref = self.append("first")
        agent = self.host()
        self.assertEqual(agent.call("inbox", {})["refs"], [ref])
        self.assertEqual(agent.call("fact", dict(scope=self.scope, ref=ref))["category"], "return")
        q = dict(scope=self.scope, op="idea", ref=ref, topic="opportunity",
                 action="suggest", reason="Repeated ambiguity", next="Try a shorter label")
        result = agent.call("decide", q)
        original = self.f.control.read_bytes()
        self.assertEqual(self.host().call("decide", q), result)
        self.assertRaises(ds.Denied, agent.call, "decide", dict(q, reason="edited"))
        self.assertRaises(ds.Denied, agent.call, "decide", dict(q, op="another"))
        self.assertEqual(original, self.f.control.read_bytes())
        return dict(scope=self.scope, proposal=result["proposal"])

    def trial(self):
        key = self.propose()
        manager = self.host("manager")
        self.assertEqual(manager.call("inbox", {})["proposals"], [key["proposal"]])
        reply = dict(key, op="answer", decision="trial", reason="local comparison")
        self.assertRaises(ds.Denied, self.host().call, "reply", reply)
        manager.call("reply", reply)
        self.assertRaises(ds.Denied, manager.call, "reply", dict(reply, op="overwrite"))
        return key

    def test_feedback_and_concurrent_review(self):
        key = self.trial()
        manager = self.host("manager")
        for i in ("1", "2"):
            ref = self.append("trial-"+i, "observed")
            q = dict(key, op="report"+i, ref=ref, outcome="unknown", evidence="few observations")
            receipt = manager.call("feedback", q)
            self.assertEqual(receipt, manager.call("feedback", q))
            self.assertRaises(ds.Denied, manager.call, "feedback", dict(q, op="duplicate"))
            agent = self.host()
            self.assertEqual(agent.call("inbox", {})["proposals"], [key["proposal"]])
            review = dict(key, feedback=receipt["feedback"], reason="sample small",
                          conclusion="unknown", next="revisit on next trial")
            self.assertRaises(ds.Denied, agent.call, "review", dict(review, op="bad", feedback="fake"))
            agents = [self.host(), self.host()]

            def commit(j):
                try:
                    return agents[j].call("review", dict(review, op="review"+i+str(j)))
                except ds.Denied:
                    return None

            with ThreadPoolExecutor(2) as pool:
                wins = list(pool.map(commit, (0, 1)))
            self.assertEqual(sum(bool(w) for w in wins), 1)
            self.assertEqual(agent.call("inbox", {})["status"], "quiet")
            self.assertRaises(ds.Denied, manager.call, "feedback", dict(q, op="later"))
            self.assertEqual(len(self.host().call("view", key)["reviews"]), int(i))
        self.assertEqual(Operator(str(self.path)).call("read", {})["completed"], 0)
        self.assertEqual(json.loads(self.f.control.read_bytes())["state"]["authority"]["goal"],
                         self.f.grant["goal"])

    def test_minimal_quiet_and_restart(self):
        ref = self.append("skip")
        q = dict(scope=self.scope, op="silence", ref=ref, action="quiet")
        actor = self.host()
        self.assertRaises(ds.Denied, actor.call, "decide", dict(q, manager=True))
        receipt = actor.call("decide", q)
        before = self.f.control.read_bytes()
        self.cfg.update(liaisonTurn="new-turn", proof="new-proof")
        self.path.write_text(json.dumps(self.cfg))
        fresh = self.host()
        self.assertEqual(fresh.call("decide", q), receipt)
        self.assertEqual(fresh.call("inbox", {})["status"], "quiet")
        self.assertEqual(before, self.f.control.read_bytes())

    def test_quiet_observe_and_role(self):
        agent = self.host()
        for action in ("quiet", "observe"):
            ref = self.append(action)
            q = dict(scope=self.scope, ref=ref, op=action, action=action,
                     topic="goal", reason="insufficient evidence", next="new fact")
            self.assertRaises(ds.Denied, agent.call, "decide", dict(q, role="manager"))
            self.assertRaises(ds.Denied, agent.call, "decide", dict(q, action="grant"))
            self.assertRaises(ds.Denied, agent.call, "decide", dict(q, ref="missing"))
            self.assertRaises(ds.Denied, agent.call, "decide", dict(q, scope="old"))
            agent.call("decide", q)
            saved = self.host().call("fact", dict(scope=self.scope, ref=ref))["disposition"]
            self.assertEqual((saved["action"], saved["next"]), (action, "new fact"))
            self.assertEqual(agent.call("inbox", {})["status"], "quiet")
        self.assertRaises(ds.Denied, agent.call, "append", {"id":"x", "category":"a"})
        self.assertRaises(ds.Denied, agent.call, "revoke", {})
        self.assertRaises(ds.Denied, Initiative, str(self.path), actor=self.cfg["manager"],
                          turn=self.cfg["liaisonTurn"], proof=self.cfg["proof"])

    def test_pause_regrant_and_old_scope(self):
        key = self.trial()
        old = self.host()
        self.change("revoke", {})
        self.assertRaises(ds.Denied, old.call, "view", key)
        self.assertRaises(ds.Denied, self.host().call, "inbox", {})
        self.change("regrant", dict(self.f.grant, confirmation="new"))
        agent = self.host()
        info = agent.call("inbox", {})
        self.assertEqual(info["status"], "quiet")
        self.assertRaises(ds.Denied, agent.call, "view", key)
        self.assertRaises(ds.Denied, agent.call, "view", dict(key, scope=info["scope"]))
        self.assertRaises(ds.Denied, agent.call, "reference", dict(id="first", scope=info["scope"]))
        self.change("pause", {})
        self.assertRaises(ds.Denied, self.host().call, "inbox", {})

    def test_cross_team_expiry_and_hash(self):
        ref = self.append("fact")
        query = dict(ref=ref, scope=self.scope)
        agent = self.host()
        with patch.object(agent, "clock", return_value=self.f.grant["expires"]):
            self.assertRaises(ds.Denied, agent.call, "fact", query)
        with Linked() as other:
            other.change("grant", other.grant)
            other.call("append", dict(id="fact", category="return"))
            peer = Initiative(str(other.root/"operator.json"), actor=other.config["liaison"],
                              turn=other.config["liaisonTurn"], proof=other.config["proof"])
            their_scope = peer.call("inbox", {})["scope"]
            self.assertRaises(ds.Denied, peer.call, "fact", dict(query, scope=their_scope))
        doc = json.loads(self.f.control.read_bytes())
        fact = doc["state"]["facts"][0]
        fact["data"]["category"] = "changed"
        fact["sha"] = ds.digest(fact["data"])
        doc["checksum"] = ds.digest(doc["state"])
        self.f.control.write_bytes(ds.encode(doc))
        self.assertRaises(ds.Denied, agent.call, "reference", dict(scope=self.scope, id="fact"))

    def test_revision_isolation(self):
        old = self.propose()
        # Construct an isolated successor using only discovery's original primitive.
        doc = json.loads(self.f.control.read_bytes())
        state = doc["state"]
        state["authority"].update(revision=2, epoch=2, evidence="second")
        ds.activate(state, state["authority"])
        self.f.control.write_bytes(ds.encode(dict(state=state, checksum=ds.digest(state))))
        self.cfg["epoch"] = 2
        self.path.write_text(json.dumps(self.cfg))
        agent = self.host()
        info = agent.call("inbox", {})
        self.assertEqual((info["status"], info["revision"]), ("quiet", 2))
        with patch.object(agent, "material", side_effect=AssertionError) as read:
            self.assertRaises(ds.Denied, agent.call, "view", dict(old, scope=info["scope"]))
            self.assertRaises(ds.Denied, agent.call, "reference", dict(scope=info["scope"], id="first"))
            self.assertRaises(ds.Denied, agent.call, "decide", dict(scope=self.scope, op="old"))
            read.assert_not_called()
        self.scope = info["scope"]
        self.assertEqual(agent.call("inbox", {})["refs"], [])
        new_ref = self.append("second")
        self.assertEqual(agent.call("inbox", {})["refs"], [new_ref])

    def test_guard_during_read(self):
        ref = self.append("sample")
        agent = self.host()
        original = agent.material
        before = self.f.control.read_bytes()

        def drift(seq):
            value = original(seq)
            self.path.write_text(json.dumps(dict(self.cfg, proof="changed")))
            return value

        with patch.object(agent, "material", side_effect=drift) as material:
            self.assertRaises(ds.Denied, agent.call, "fact", dict(ref=ref, scope=self.scope))
            material.assert_called_once()
        self.assertEqual(before, self.f.control.read_bytes())

    def test_review_disabled_and_head(self):
        key = self.propose()
        old = self.append("before")
        manager = self.host("manager")
        manager.call("reply", dict(key, op="reply", decision="trial", reason="local"))
        q = dict(key, op="f", outcome="used", evidence="observed", ref=old)
        self.assertRaises(ds.Denied, manager.call, "feedback", q)
        with Linked() as fresh:
            fresh.change("grant", dict(fresh.grant, review=False))
            fresh.call("append", dict(id="signal", category="issue"))

            def actor(role):
                return Initiative(str(fresh.root/"operator.json"), actor=fresh.config[role],
                                  turn=fresh.config[role+"Turn"], proof=fresh.config["proof"])

            liaison = actor("liaison")
            box = liaison.call("inbox", {})
            idea = liaison.call("decide", dict(scope=box["scope"], op="s", ref=box["refs"][0],
                                                action="suggest", topic="goal", reason="x", next="y"))
            req = dict(scope=box["scope"], proposal=idea["proposal"])
            actor("manager").call("reply", dict(req, op="r", decision="trial", reason="local"))
            fresh.call("append", dict(id="sample", category="trial"))
            ref = actor("liaison").call("inbox", {})["refs"][0]
            self.assertRaises(ds.Denied, actor("manager").call, "feedback",
                              dict(req, op="f", outcome="used", evidence="sample", ref=ref))

    def test_decline_and_preexisting_evidence(self):
        key = self.propose()
        manager = self.host("manager")
        ref = self.append("before")
        q = dict(key, op="f", outcome="used", evidence="note", ref=ref)
        self.assertRaises(ds.Denied, manager.call, "feedback", q)
        manager.call("reply", dict(key, op="d", decision="decline", reason="out of scope"))
        self.assertRaises(ds.Denied, manager.call, "feedback", dict(q, ref=self.append("new")))
