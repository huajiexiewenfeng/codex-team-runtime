"""Opt-in controlled, offline access to independently approved excerpts."""
import hashlib
import json
import re
import sys

from . import discovery as ds
from .discovery import check, digest, encode, fields, ident, positive
from .discovery_front import Operator, canonical, pin, unique


def bounded(value, limit):
    check(positive(value) <= limit)
    return value


def scope_for(host):
    grant = host.grant
    return dict(binding=host.binding, goal=grant["goal"]["id"], revision=grant["revision"],
                epoch=grant["epoch"], grantHash=digest(grant))


def validate_catalog(c, scope, grant):
    fields(c, "scope approval expires maxReads maxBytes resources")
    check(encode(c["scope"]) == encode(scope), "scope")
    ident(c["approval"])
    bounded(c["expires"], grant["expires"])
    bounded(c["maxReads"], 128)
    bounded(c["maxBytes"], 131072)
    rows = c["resources"]
    check(type(rows) is list and 1 <= len(rows) <= 64)
    ids = set()
    for row in rows:
        fields(row, "id version purpose title bytes sha256")
        key = ident(row["id"])
        check(key not in ids, "duplicate")
        ids.add(key)
        ident(row["version"])
        check(row["purpose"] in ("goal", "opportunity"))
        title = row["title"]
        check(type(title) is str and title.strip() and len(title) <= 96 and title.isprintable())
        bounded(row["bytes"], 4096)
        check(re.fullmatch("[a-f0-9]{64}", row["sha256"]))


class Resources(Operator):
    """Only the trusted host chooses method, configuration and private catalog."""

    def __init__(self, config, catalog=None):
        super().__init__(config)
        self.catalog_path = catalog
        self.watched = []
        self.permit = None

    def watch(self, path, limit):
        ds.private(path.parent, True)
        ds.private(path)
        stamp = pin(path)
        check(0 < stamp[2] <= limit)
        self.watched.append((path, stamp))
        return stamp[2]

    def validate(self):
        super().validate()
        for path, stamp in self.watched:
            ds.private(path.parent, True)
            ds.private(path)
            check(pin(path) == stamp, "changed")
        if self.permit:
            check(self.clock() < self.permit["expires"], "expired")

    def transact(self, method, req):
        check(method in ("scope", "enable", "close", "list", "fetch"))
        self.grant = ds.permission(self, self.target)
        epoch = ds._Session._epoch(self.state_doc, self.grant)
        self.validate()
        scope = scope_for(self)
        if method == "scope":
            fields(req, "")
            return scope, False
        ledgers = self.state_doc.setdefault("resourceAccessV1", {})
        key = str(self.epoch)
        ledger = ledgers.get(key)
        if method == "close":
            fields(req, "catalog")
            check(ledger and req["catalog"] == ledger["catalog"], "unknown")
            changed = not ledger["closed"]
            ledger["closed"] = True
            return dict(closed=True), changed
        check(not epoch["results"] or epoch["results"][-1]["decision"] != "stop", "stopped")
        check(method == "enable" or ledger, "no approval")
        check(not ledger or not ledger["closed"], "closed")
        path = canonical(self.catalog_path)
        self.watch(path, 65536)
        self.validate()
        permit = json.loads(path.read_bytes().decode("utf8"), object_pairs_hook=unique)
        validate_catalog(permit, scope, self.grant)
        self.permit = permit
        self.validate()
        fingerprint = digest(permit)
        if ledger:
            check(ledger["catalog"] == fingerprint and ledger["scope"] == scope, "changed")
        if method == "enable":
            fields(req, "")
            if not ledger:
                approval = permit["approval"]
                check(approval not in self.state_doc["confirmations"], "approval reuse")
                self.state_doc["confirmations"].append(approval)
                ledgers[key] = dict(catalog=fingerprint, scope=scope, closed=False,
                                    approval=approval, reads={}, used=0)
            return dict(catalog=fingerprint), ledger is None
        fields(req, "purpose" if method == "list" else "purpose catalog op id version")
        purpose = req["purpose"]
        check(purpose in ("goal", "opportunity"))
        rows = [r for r in permit["resources"] if r["purpose"] == purpose]
        check(rows, "not approved")
        reads = ledger["reads"]
        remaining = permit["maxBytes"] - ledger["used"]
        slots = permit["maxReads"] - len(reads)
        if method == "list":
            options = []
            for row in rows:
                if slots and row["bytes"] <= remaining:
                    check(self.watch(path.parent / (row["sha256"] + ".txt"), 4096)
                          == row["bytes"], "unavailable")
                    options.append({k: row[k] for k in ("id", "version", "title", "bytes")})
            return dict(catalog=fingerprint, purpose=purpose, resources=options, expires=permit["expires"],
                        remainingReads=slots, remainingBytes=remaining), False

        check(req["catalog"] == fingerprint, "catalog")
        op = ident(req["op"])
        row = next((r for r in rows if r["id"] == req["id"] and r["version"] == req["version"]), None)
        check(row, "unknown")
        receipt = dict(request=digest(req), sha256=row["sha256"], size=row["bytes"],
                       resource=row["id"], version=row["version"], purpose=purpose)
        replay = op in reads
        if replay:
            check(reads[op] == receipt, "conflict")
        else:
            check(slots > 0 and row["bytes"] <= remaining, "budget")
            check(all(op not in other["reads"] for other in ledgers.values()), "old operation")
        excerpt = path.parent / (row["sha256"] + ".txt")
        check(self.watch(excerpt, 4096) == row["bytes"], "changed")
        self.validate()
        raw = excerpt.read_bytes()
        check(len(raw) == row["bytes"] and hashlib.sha256(raw).hexdigest() == row["sha256"], "changed")
        content = raw.decode("utf8")
        check(content.strip() and all(c.isprintable() or c in "\n\t\r" for c in content))
        if not replay:
            ledger["used"] += len(raw)
            reads[op] = receipt
        return dict(id=row["id"], version=row["version"], purpose=purpose, sha256=row["sha256"],
                    text=content, replay=replay, usedBytes=ledger["used"], usedReads=len(reads)), not replay


def main():
    try:
        config, method, *args = sys.argv[1:]
        check(len(args) == int(method in ("enable", "list", "fetch")))
        raw = sys.stdin.buffer.read(8193)
        check(len(raw) <= 8192)
        req = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
        result = Resources(config, *args).call(method, req)
    except Exception:
        print('{"error":"unavailable"}')
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
