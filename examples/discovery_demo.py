"""Offline, synthetic host only. No real registry, user settings or transport."""
import tempfile
from contextlib import nullcontext
from pathlib import Path

from codex_team_context import discovery as ds
from codex_team_context.team_registry import TeamRegistry, initialize_registry


class Fixture:
    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.registry = Path(self.tmp.name).resolve() / "registry.json"
        initialize_registry(self.registry)
        store = TeamRegistry(registry_path=self.registry)

        def manage(action, **kwargs):
            store.manage("local", "manager", dict(action=action, operation_id=action,
                                                 team_id="team", **kwargs))

        manage("bootstrap", team_name="Test", member_id="manager", name="Manager",
               authorization_ref="fixture:user")
        manage("register_member", expected_revision=1, member_id="liaison", name="Liaison",
               role="Liaison", target_host_id="local", target_thread_id="liaison",
               authorization_ref="fixture:user", consent_ref="fixture:consent")
        self.principal = ("local", "liaison")
        cap = store.read(*self.principal)
        manage("confirm_ready", expected_revision=2, member_id="liaison",
               receipt=cap["onboardingReceipt"], evidence_ref="fixture:receipt")
        self.target = [cap["registryId"], "team", "liaison", *self.principal, 1, "manager",
                       dict(hostId="local", threadId="manager", revision=1)]
        self.now = 10
        self.grant = dict(target=self.target.copy(), revision=1, epoch=1, status="active",
                          expires=100, source="closed", fields=["category"], review=True,
                          due=50, window=1, evidence="fixture:confirmed",
                          goal=dict(id="G1", intent="Reduce rework", metric="repeat rate",
                                    floor="No missed checks", stop="User stops"))
        self.entries, self.data = [], []
        self.complete = self.takeover = True
        self.reads = 0
        ds._provision(self)
        self.control = self.registry.with_name("registry.json.discovery") / ds.digest(
            self.target[:2]) / "control.json"
        return self

    def __exit__(self, *args):
        self.tmp.cleanup()

    def guard(self):
        # Synthetic policy inputs remain fixed during each call. No live credential.
        return nullcontext()

    def api(self):
        return ds._Session(self)

    def confirmed(self):
        return self.grant

    def clock(self):
        return self.now

    def history_allowed(self):
        return True

    def can_resume(self, run, generation):
        return self.takeover

    def index(self):
        return dict(complete=self.complete, entries=self.entries, head=len(self.entries))

    def material(self, seq):
        self.reads += 1
        return self.data[seq-1]

    def add(self, name, kind="fact", category="sample"):
        self.data.append(dict(category=category))
        self.entries.append(dict(team="team", source="closed", seq=len(self.data), id=name,
                                 kind=kind, revision=1, sha=ds.digest(self.data[-1])))


def holder(r):
    return {k: r[k] for k in ("runId", "generation", "token")}


def finish(r, op="finish"):
    return dict(action="finish", op=op, revision=1, **holder(r), decision="unknown",
                evidence=["ref"], remaining="none", next="new")


def start(d):
    d.record(dict(action="activate", op="enable", revision=1))
    r = d.record(dict(action="claim", op="base", revision=1, envelope=d.read({})["pending"]))
    d.record(finish(r, "baseline"))


if __name__ == "__main__":
    with Fixture() as f:
        api = f.api()
        start(api)
        f.add("event")
        run = api.record(dict(action="claim", op="claim", revision=1, envelope=api.read({})["pending"]))
        fresh = f.api()
        print(fresh.read(dict(view="material", **holder(run))))
        fresh.record(finish(run))
        print(f.api().read({}))
