"""Per-team dynamic Worker allocation under the canonical Registry lock.

Only reservations, releases and configuration touch the pool file. The sole
commit point for registration and exit is the normal Registry replacement.
A slot's stable ID joins the two. No dual writes or cached head counts.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .core import ContextError
from .registry_store import RegistryStore
from .team_registry import TeamRegistry, _caller_stored, _fail, _identifier, _is_integer, _text

DEFAULT_MAX = 10
_COMMON = {"action", "team_id", "operation_id", "authorization_ref", "expected_revision"}
_WRITE = _COMMON | {"expected_pool_revision"}
_FIELDS = {
    "pool_status": {"action", "team_id"},
    "configure_pool": _WRITE | {"maxDynamicWorkers"},
    "reserve_dynamic": _WRITE | {"team_short_name"},
    "release_dynamic": _WRITE | {"reservation_id", "outcome", "evidence_ref"},
    "register_dynamic": _COMMON | {"reservation_id", "target_host_id", "target_thread_id"},
}


def is_pool_request(request):
    return (isinstance(request, dict) and isinstance(request.get("action"), str)
            and request["action"] in _FIELDS)


def validate(request):
    if not is_pool_request(request) or set(request) != _FIELDS[request["action"]]:
        _fail("INVALID_REQUEST", "Invalid pool request fields")
    action = request["action"]
    _identifier(request["team_id"], "team_id", "INVALID_REQUEST")
    if action == "pool_status":
        return
    _identifier(request["operation_id"], "operation_id", "INVALID_REQUEST")
    _text(request["authorization_ref"], "authorization_ref", maximum=2048)
    if not _is_integer(request["expected_revision"], 1):
        _fail("INVALID_REQUEST", "Invalid team revision")
    if action != "register_dynamic" and not _is_integer(request["expected_pool_revision"]):
        _fail("INVALID_REQUEST", "Invalid pool revision")
    if action == "configure_pool":
        n = request["maxDynamicWorkers"]
        if not _is_integer(n) or n > 2**53 - 1:
            _fail("INVALID_REQUEST", "maxDynamicWorkers must be a nonnegative safe integer")
    elif action == "reserve_dynamic":
        name = _text(request["team_short_name"], "team_short_name", maximum=80)
        if name != name.strip():
            _fail("INVALID_REQUEST", "Use a stable trimmed team short name")
    else:
        _identifier(request["reservation_id"], "reservation_id", "INVALID_REQUEST")
        if action == "release_dynamic":
            if request["outcome"] not in ("not_created", "closed_unregistered"):
                _fail("INVALID_REQUEST", "Uncertain host outcomes retain the reservation")
            _text(request["evidence_ref"], "evidence_ref", maximum=2048)
        else:
            _caller_stored(request["target_host_id"], request["target_thread_id"], "INVALID_REQUEST")


def _digest(*parts):
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()


def reserved_id(value):
    return isinstance(value, str) and re.fullmatch(r"dw\.[a-f0-9]{32}", value) is not None


def _title(number, name):
    return f"动态Worker-{number:02d}-{name}"


class Pool:
    def __init__(self, registry_path, registry, team):
        self.team = team
        self.scope = {"version": 1, "registryId": registry["registryId"], "teamId": team["id"]}
        file = Path(f"{registry_path}.pool-{_digest(team['id'])[:24]}.json")
        self.store = RegistryStore(file)
        if self.store.path != file:
            _fail("POOL_CORRUPT", "Pool file must be adjacent to Registry")
        self.research = None
        if registry.get("researchPool", {}).get("team") == team["id"]:
            self.scope["version"] = 2
            if not file.is_file() or file.stat().st_nlink != 1 or file.stat().st_mode & 0o077:
                _fail("POOL_CORRUPT", "Missing or unsafe isolated pool")
        self.limit = DEFAULT_MAX
        self.short_name = None
        self.number = 0
        self.events = {}
        self.slots = {}
        self.released = set()
        self.roster = {m["id"]: m for m in team["members"]}
        self.registered = {op["result"]["memberId"]: op for op in registry["operations"]
                           if op["result"]["teamId"] == team["id"]
                           and op["request"]["action"] == "register_member"}
        self.operations = {op["operationId"] for op in registry["operations"]}
        try:
            if file.exists():
                value = self.store.read()
                if (not isinstance(value, dict) or set(value) != {*self.scope, "events", "checksum"}
                        or not isinstance(value["events"], list)
                        or any(value[k] != v for k, v in self.scope.items())
                        or type(value["version"]) is not int
                        or value["checksum"] != self._checksum(value["events"])):
                    raise ValueError("scope")
                for event in value["events"]:
                    self._apply(event)
            self._check_members()
        except (ValueError, KeyError, TypeError, ContextError) as exc:
            raise ContextError("POOL_CORRUPT", "Verify pool log and Registry before expansion") from exc

    def _checksum(self, events):
        return _digest(json.dumps([self.scope, events], sort_keys=True, separators=(",", ":")))

    def _check_members(self):
        by_id = {s["memberId"]: s for s in self.slots.values()}
        for key in self.roster:
            if key in by_id and key not in self.registered:
                raise ValueError("reserved ID belongs to a legacy member")
        for key, op in self.registered.items():
            member = self.roster[key]
            if reserved_id(key) and (key not in by_id or member["role"] != "Worker"
                                     or member["name"] != by_id[key]["title"]
                                     or by_id[key]["reservationId"] in self.released
                                     or op["request"]["expected_revision"] <
                                     self.events[by_id[key]["reservationId"]]["request"]["expected_revision"]):
                raise ValueError("unmatched dynamic registration")

    def _apply(self, event):
        req = event["request"]
        if self.scope["version"] == 2 and req.get("action") == "research_transition":
            from .research_capacity import apply_event
            apply_event(self, event)
            return
        validate(req)
        op = req["operation_id"]
        if (op in self.events or req["team_id"] != self.team["id"]
                or req["expected_revision"] > self.team["revision"]
                or req["expected_pool_revision"] != len(self.events)):
            raise ValueError("history")
        action = req["action"]
        if action == "reserve_dynamic":
            number = event["number"]
            if (set(event) != {"request", "number"} or not _is_integer(number, self.number + 1)
                    or self.short_name not in (None, req["team_short_name"])):
                raise ValueError("sequence")
            self.short_name = req["team_short_name"]
            self.number = number
            member_id = "dw." + _digest(self.scope["registryId"], self.team["id"], op)[:32]
            self.slots[op] = {"reservationId": op, "memberId": member_id, "number": number,
                              "title": _title(number, self.short_name)}
        elif set(event) != {"request"}:
            raise ValueError("fields")
        elif action == "configure_pool":
            self.limit = req["maxDynamicWorkers"]
        elif action == "release_dynamic":
            key = req["reservation_id"]
            if key not in self.slots or key in self.released:
                raise ValueError("unknown slot")
            self.released.add(key)
        else:
            raise ValueError("unsupported history")
        self.events[op] = event

    def view(self):
        members, pending = [], []
        for key, slot in self.slots.items():
            if key in self.released:
                continue
            member = self.roster.get(slot["memberId"])
            if member is None:
                pending.append(slot)
            elif member["lifecycle"] == "active":
                members.append(slot)
        held = int(bool(self.research and self.research["phase"] != "retired"))
        return {**self.scope, "teamRevision": self.team["revision"], "poolRevision": len(self.events),
                "teamShortName": self.short_name, "maxDynamicWorkers": self.limit,
                "size": len(members), "reserved": len(pending),
                "available": max(0, self.limit - len(members) - len(pending) - held),
                **({"researchOccupied": held} if self.scope["version"] == 2 else {}),
                "members": members, "pending": pending}

    def _slot(self, key):
        if key not in self.slots or key in self.released:
            _fail("POOL_SLOT_MISSING", "Active reservation required")
        return self.slots[key]

    def check_startup(self, original):
        slot = self._slot(original["operation_id"])
        if slot["memberId"] != original["member_id"] or original["role"] != "Worker":
            _fail("SLOT_MISMATCH", "Use the exact reserved Worker and operation ID")

    def check_release(self, owner, registry, request):
        from .startup import StartupLedger
        if request["outcome"] != "not_created":
            return
        ledger = StartupLedger(owner)._load(registry, allow_missing=True)
        for op in ledger["operations"]:
            if (op["request"]["operation_id"] == request["reservation_id"]
                    and (op["creation"] or op["candidates"])):
                _fail("POOL_CREATION_RECORDED", "Reconcile the recorded creation before release")

    def check_candidate(self, owner, registry, request):
        # All StartupLedger writes take the same Registry lock first.
        from .startup import StartupLedger
        ledger = StartupLedger(owner)._load(registry, allow_missing=True)
        for op in ledger["operations"]:
            spec = op["request"]
            if spec["operation_id"] != request["reservation_id"]:
                continue
            self.check_startup(spec)
            if spec["team_id"] != self.team["id"] or not op["claimed"] or not op["verified"]:
                break
            for candidate in op["candidates"]:
                if (candidate["receiptId"] == op["verified"]["receiptId"]
                        and candidate["hostId"] == request["target_host_id"]
                        and candidate["threadId"] == request["target_thread_id"]):
                    return
        _fail("POOL_IDENTITY_REQUIRED", "Verify the original startup receipt for this exact binding")

    def registration(self, req):
        # Redeem an already counted slot even after a lower limit. Reuse normal
        # operation history, binding checks, pending onboarding and replay.
        slot = self._slot(req["reservation_id"])
        prior = self.registered.get(slot["memberId"])
        if prior and prior["operationId"] != req["operation_id"]:
            _fail("POOL_SLOT_BOUND", "Reservation already registered")
        if req["operation_id"] in self.events:
            _fail("OPERATION_CONFLICT", "Choose a distinct registration operation")
        return {**{k: v for k, v in req.items() if k != "reservation_id"},
                "action": "register_member", "member_id": slot["memberId"],
                "name": slot["title"], "role": "Worker"}

    def change(self, req):
        action = req["action"]
        if action == "pool_status":
            return self.view()
        op = req["operation_id"]
        if op in self.events:
            if req != self.events[op]["request"]:
                _fail("OPERATION_CONFLICT", "Pool operation ID already used")
            # A lost response never authorizes a second native creation.
            return {**self.view(), **self.slots.get(op, {}), "newReservation": False, "replay": True}
        if op in self.operations:
            _fail("OPERATION_CONFLICT", "Registry operation ID already used")
        if (req["expected_revision"] != self.team["revision"]
                or req["expected_pool_revision"] != len(self.events)):
            _fail("REVISION_CONFLICT", "Refresh pool and team revisions")
        if action == "configure_pool" and self.scope["version"] == 2:
            view = self.view()
            floor = self.research["floor"] if view["researchOccupied"] else 0
            if req["maxDynamicWorkers"] < max(floor, view["size"] + view["reserved"]) + view["researchOccupied"]:
                _fail("POOL_FULL", "Drain occupied isolated capacity first")
        event = {"request": req}
        if action == "reserve_dynamic":
            if self.short_name not in (None, req["team_short_name"]):
                _fail("POOL_NAME_CONFLICT", "Keep the team's stable short name")
            if not self.view()["available"]:
                _fail("POOL_FULL", "Reuse eligible members, batch or wait")
            n = self.number + 1
            taken = {m["name"] for m in self.roster.values()}
            while _title(n, req["team_short_name"]) in taken:
                n += 1
            event["number"] = n
        elif action == "release_dynamic":
            if self._slot(req["reservation_id"])["memberId"] in self.roster:
                _fail("POOL_SLOT_BOUND", "Use normal authorized member exit")
        self._apply(event)
        events = list(self.events.values())
        self.store._replace({**self.scope, "events": events, "checksum": self._checksum(events)})
        return {**self.view(), **self.slots.get(op, {}), "newReservation": action == "reserve_dynamic"}


def workbench(path, team_id):
    """Read only linked pool membership. No host identities, requests or evidence."""
    registry = TeamRegistry(registry_path=path)
    with registry._store.locked():
        value = registry._validated(registry._store.read())
        team = registry._team(value, team_id)
        if "runtime" not in team:
            _fail("TEAM_NOT_LINKED", "Linked team required")
        view = Pool(registry.registry_path, value, team).view()
        return {**{k: view[k] for k in ("registryId", "teamId", "teamRevision",
                                        "maxDynamicWorkers", "reserved", "available")},
                "memberIds": [m["memberId"] for m in view["members"]]}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", required=True)
    parser.add_argument("--team", required=True)
    args = parser.parse_args()
    print(json.dumps(workbench(args.registry, args.team)))
