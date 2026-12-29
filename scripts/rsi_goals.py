"""Private goal companions. Manager-side mutations and public projection."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from decimal import Decimal
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
from types import ModuleType
import re
import tempfile
import time


def check(ok):
    if not ok:
        raise ValueError("invalid or conflicting goal")


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(dump(value).encode()).hexdigest()


def filename(key):
    return ".goal-" + digest(key) + ".json"


def date(s):
    check(type(s) is str and "T" in s)
    dt = datetime.fromisoformat(s[:-1]+"+00:00" if s.endswith("Z") else s)
    check(dt.tzinfo is not None)
    return dt.astimezone(timezone.utc)


def num(x, unit):
    check(type(x) in (int,float) and abs(x)<2**53 and math.isfinite(x))
    check(unit != "%" or 0 <= x <= 100)


def positive(n):
    check(type(n) is int and 0 < n < 2**53)


def shape(row, required, optional=""):
    keys = set(required.split())
    check(type(row) is dict and keys <= row.keys() <= keys.union(optional.split()))


def plan_fields(plan, text):
    shape(plan,"purpose metric unit before target direction","guard kind windowHours minSample")
    plan = dict(plan)
    kind = plan.setdefault("kind","trial")
    check(kind in ("trial","business") and plan["direction"] in ("higher","lower"))
    for k in ("purpose","metric","unit","guard"):
        if k in plan:
            text(plan[k],24 if k=="unit" else 200)
    for k in ("before","target"):
        num(plan[k],plan["unit"])
    if kind=="business":
        positive(plan["minSample"])
        positive(plan["windowHours"])
        check(plan["windowHours"] in (24,48,168))
    else:
        check(not {"windowHours","minSample"}.intersection(plan))
    return plan


def entry(field, value, plan, frozen, text):
    if field=="observations":
        check(plan["kind"]=="business")
        shape(value,"ref at count windowHours after","note")
        num(value["after"],plan["unit"])
        positive(value["count"])
        positive(value["windowHours"])
        at = date(value["at"])
        check(date(frozen)<=at<=datetime.now(timezone.utc))
        value = dict(value,at=at.isoformat())
    else:
        shape(value,"ref note action")
        check(value["action"] in ("continue","adjust","hold","stop"))
    text(value["ref"],72)
    check(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]*",value["ref"]))
    if "note" in value:
        text(value["note"],200)
    return value


def unpack(obj, key):
    shape(obj,"data checksum")
    doc = obj["data"]
    check(digest(doc)==obj["checksum"] and doc["key"]==key)
    shape(doc,"key binding plan frozenAt anchor native durationMs observations followups conflict withdrawn reviewed","nativeUnit")
    for k in ("native","conflict","withdrawn"):
        check(type(doc[k]) is bool)
    date(doc["frozenAt"])
    return doc


def local_item(pack, key, capture):
    """Check the whole canonical Capture envelope before trusting its anchor."""
    shape(pack, "items receipts")
    items, receipts = pack["items"], pack["receipts"]
    check(type(items) is list and len(items)==1 and type(receipts) is list)

    def same_key(row):
        check(type(row) is dict and all(row.get(k)==v for k,v in key.items()))

    row = items[0]
    same_key(row)
    for receipt in receipts:
        same_key(receipt)
        # Token reconciliation is separate from source identity.
        rid = receipt.get("receiptId")
        if not (type(rid) is str and re.fullmatch("[0-9a-f]{64}", rid)):
            capture["ident"](rid)

    history = row.get("history")
    check(type(history) is list and history)
    try:
        capture["text"](row["title"], 80)
        date(row["at"])
        for event in history:
            check(type(event) is dict)
            date(event["at"])
            capture["ident"](event["op"])
            capture["ident"](event["actor"])
            for field, limit in (("note",120), ("ref",72)):
                if event.get(field) not in (None,""):
                    capture["text"](event[field],limit)
        check(history[0]["op"]=="plan" and row["stage"]==history[-1]["op"]
              and row["stage"] in ("plan","measure","review","decide"))
        check(row.get("decision") in (None,"keep","withdraw","stop","retry","expired","not_adopted"))
        if "reason" in row:
            capture["text"](row["reason"], 200)
        check(type(row.get("metrics", [])) is list)
        if row["stage"]!="plan":
            # The writer normalizes omitted units and metrics on input. On disk
            # a malformed value must not be silently coerced to its default.
            measured = capture["measurement"](row)
            check(all(row.get(k)==v for k,v in measured.items()))
        else:
            check(not set(row).intersection(("after","before","metrics","change")))
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid capture item") from exc
    return row


def anchor(row):
    return digest([row["title"],row["history"][0]["at"]])


def trial_unit(doc, row):
    # Call only after checking the native plan pin. Absence is distinct from
    # an explicit blank or rejected unit. Never label a different metric.
    plan = doc["plan"]
    if doc["native"] and ("nativeUnit" in doc and doc["nativeUnit"]!=plan["unit"]
                          or row.get("_metricMismatch")):
        return None
    if (doc["native"] and plan["kind"]=="trial" and "unit" not in row
            and all(plan[k]==row.get(k) for k in ("metric","before","direction"))):
        return plan["unit"]
    return row.get("unit")


def project(doc, row, text):
    plan = plan_fields(doc["plan"],text)
    duration = doc["durationMs"]
    check(duration is None or type(duration) is int and 0<=duration<2**53)
    frozen = doc["frozenAt"]
    observations, followups = ([entry(f,v,plan,frozen,text) for v in doc[f]]
                               for f in ("observations","followups"))
    out = dict(plan,frozenAt=frozen,durationMs=duration,observations=observations,
               followups=followups,state="pending",after=None,count=None,gap=None)
    conflict = doc["conflict"]
    ready = False
    if plan["kind"]=="trial" and row:
        if row["stage"]!="plan":
            conflict |= any(plan[k]!=row.get(k) for k in ("metric","before","direction"))
            conflict |= plan["unit"]!=trial_unit(doc,row)
        if row.get("after") is not None:
            out["after"] = row["after"]
            ready = True
            if plan["unit"]=="%" and not 0<=row["after"]<=100:
                conflict = True
    elif observations:
        latest = max(observations,key=lambda o:date(o["at"]))
        out.update(after=latest["after"],count=latest["count"])
        conflict |= any(o["windowHours"]!=plan["windowHours"] for o in observations)
        conflict |= any(o["at"]==latest["at"] and (o["after"],o["count"])!=(latest["after"],latest["count"])
                        for o in observations)
        ready = latest["count"] >= plan["minSample"]
    if conflict:
        out.update(state="conflict",after=None,count=None)
    elif ready:
        gap = Decimal(str(plan["target"])) - Decimal(str(out["after"]))
        if plan["direction"]=="lower":
            gap = -gap
        out.update(state="met" if gap<=0 else "miss",gap=float(max(0,gap)))
    return out


def save(path, doc):
    raw = dump(dict(data=doc,checksum=digest(doc))).encode()
    check(len(raw)<=8*1024*1024)
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".freeze-",delete=False) as f:
        try:
            os.fchmod(f.fileno(),0o600)
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
            os.replace(f.name,path)
            fd = os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            Path(f.name).unlink(missing_ok=True)


def native_source(org, thread, key, load, overrides, read):
    check(load(org/"binding.json")["threads"]["manager"]==thread)
    wiki = ModuleType("_wiki")
    raw = read(org/"lib/codex_team_context/personal_wiki.py")
    check(hashlib.sha256(raw).hexdigest()=="d936e397ec04f7e6903c7900845e4551eac21907f070f5ba5836031d02b60df8")
    exec(compile(raw,"personal_wiki","exec"),wiki.__dict__)
    improve = ModuleType("_improve")
    code = read(org/"bin/improve", code=True).split(b"\n",2)[2]
    check(hashlib.sha256(code).hexdigest() in ("c02cf8f6b183c4d5cff74cb1038987fcd4a555527e6d5bb00a03cf450f7502ae", "af372dae767bf27c2e8106c37d7a34adac1d23f218336f8faf5fe23d5aa5c620"))
    exec(compile(code,"personal_improve","exec"),improve.__dict__)
    data=improve.private(org/"data")
    rows,pin=improve.read_record(wiki,improve.private(data/".improve"),key["id"])
    check(len(rows)>=2 and pin and improve.current(wiki,data,rows[0]["request"]["source"])==pin)
    proposal = rows[1]["request"]
    check(proposal["op"]=="plan" and rows[1]["actor"]=="manager")
    proof = re.match(r"([A-Za-z0-9][A-Za-z0-9_.-]{0,127})/",proposal.get("proof") or "")
    check(key["round"]==overrides.get("round",proof[1] if proof else key["id"]))
    result = dict(proposal,stage=rows[-1]["request"]["op"])
    result["_metricMismatch"]=overrides.get("metric",proposal["metric"])!=proposal["metric"]
    if "unit" in overrides:
        result["unit"]=overrides["unit"]
    if len(rows)>2 and rows[2]["request"]["op"]=="measure":
        result["after"] = rows[2]["request"]["after"]
    return digest([rows[:2],pin]),result


def attach(base, original, verify, home, load, capture, read):
    root, team, _, thread = original[:4]
    binding = digest(original[1:7])
    text = capture["text"]

    required = ContextVar("required_goal", default=None)

    class WithGoals(base):
        def _key(self,name):
            return dict(team=team,round=self.round,id=capture["ident"](name))

        def _read_goal(self,key):
            path = root/filename(key)
            if os.path.lexists(path):
                doc = unpack(load(path),key)
                check(doc["binding"]==binding)
                return doc

        def _org(self):
            cfg = load(home/"config.json")
            paths = dict(cfg.get("orgs",{}))
            if "org" in cfg:
                t = cfg["runtimeTeam"]
                check(paths.get(t,cfg["org"])==cfg["org"])
                paths[t] = cfg["org"]
            if team not in paths:
                return None,{}
            check(list(paths.values()).count(paths[team])==1)
            org = Path(paths[team])
            check(org.is_absolute() and org.resolve(strict=True)==org)
            return org,cfg.get("overrides",{}) if team==cfg["runtimeTeam"] else {}

        @contextmanager
        def _locked(self,shared=False):
            verify(self)
            fd = os.open(root,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
            try:
                fcntl.flock(fd,fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
                verify(self)
                check(os.path.samestat(os.fstat(fd), self.origin))
                yield
                verify(self)
            finally:
                os.close(fd)

        @contextmanager
        def _source(self,key):
            org, overrides = self._org()
            path = root/(hashlib.sha256(json.dumps(key).encode()).hexdigest()+".json")
            row = None
            if os.path.lexists(path):
                row = local_item(load(path), key, capture)
            if org is None:
                yield False,anchor(row) if row else None,row
                return
            fd = os.open(org/"data",os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
            try:
                fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
                if os.path.lexists(org/"data"/".improve"/(key["id"]+".json")):
                    check(row is None)
                    yield (True,*native_source(org,thread,key,load,overrides.get(key["id"],{}),read))
                else:
                    yield False,anchor(row) if row else None,row
            finally:
                os.close(fd)

        def _write(self,doc):
            verify(self)
            save(root/filename(doc["key"]),doc)

        def goal(self,item_id,plan):
            key = self._key(item_id)
            plan = plan_fields(plan,text)
            with self._locked(), self._source(key) as (native,pin,row):
                old = self._read_goal(key)
                if old:
                    check(not old["withdrawn"] and old["plan"]==plan and old["anchor"]==pin and old["native"]==native)
                    return
                check(row is None or native and row["stage"]=="plan")
                # An existing mismatched unit cannot disappear through a config edit.
                extra={}
                if native and plan["kind"]=="trial" and "unit" in row:
                    text(row["unit"],24)
                    extra["nativeUnit"]=row["unit"]
                self._write(dict(key=key,binding=binding,plan=plan,frozenAt=capture["now"](),
                                 anchor=pin,native=native,durationMs=None,observations=[],followups=[],
                                 conflict=False,withdrawn=False,reviewed=None,**extra))

        def withdraw_goal(self,item_id):
            with self._locked():
                doc = self._read_goal(self._key(item_id))
                check(doc)
                if not doc["withdrawn"]:
                    doc["withdrawn"]=True
                    self._write(doc)

        def _append(self,name,field,value):
            key = self._key(name)
            with self._locked(), self._source(key) as (native,pin,row):
                doc = self._read_goal(key)
                check(doc and not doc["withdrawn"] and pin and doc["anchor"]==pin and doc["native"]==native)
                value = entry(field,value,doc["plan"],doc["frozenAt"],text)
                prior = next((v for v in doc[field] if v["ref"]==value["ref"]),None)
                if prior is not None:
                    if prior==value:
                        return
                    doc["conflict"]=True
                    self._write(doc)
                    raise ValueError("conflicting reference")
                doc[field].append(value)
                if field=="followups":
                    doc["reviewed"]=digest([row.get("after"),doc["observations"]])
                self._write(doc)

        def observe(self,item_id,observation):
            self._append(item_id,"observations",observation)

        def follow(self,item_id,feedback):
            self._append(item_id,"followups",feedback)

        def pending(self):
            result=[]
            with self._locked(True):
                for path in sorted(root.glob(".goal-*.json")):
                    key = load(path)["data"]["key"]
                    if key["round"]!=self.round:
                        continue
                    check(key==self._key(key["id"]) and path.name==filename(key))
                    key=self._key(key["id"])
                    doc=self._read_goal(key)
                    if doc["withdrawn"]:
                        continue
                    with self._source(key) as (native,pin,row):
                        check(doc["anchor"]==pin and doc["native"]==native)
                        out=project(doc,row,text)
                        reason=out["state"]
                        if row is None:
                            reason="not_started"
                        elif reason in ("met","miss"):
                            if doc["reviewed"]==digest([row.get("after"),doc["observations"]]):
                                continue
                            reason="review"
                        result.append(dict(item_id=key["id"],reason=reason,state=out["state"]))
            return result

        @contextmanager
        def _edit(self,item_id,create=False):
            with super()._edit(item_id,create=create) as record:
                item,_,key=record
                doc=self._read_goal(key)
                if create:
                    check(not doc or not (doc["native"] or doc["withdrawn"]))
                    if required.get()==item_id:
                        check(doc is not None)
                    if doc:
                        check(doc["anchor"]==(None if item==key else anchor(item)))
                    org,_=self._org()
                    if org:
                        check(not os.path.lexists(org/"data"/".improve"/(item_id+".json")))
                yield record
                if create and doc and not doc["anchor"]:
                    doc["anchor"]=anchor(item)
                    self._write(doc)

        def run_goal(self,item_id,title,trial):
            token=required.set(item_id)
            try:
                return self.run(item_id,title,trial)
            finally:
                required.reset(token)

        def run(self,item_id,title,trial):
            def timed():
                start=time.monotonic_ns()
                try:
                    return trial()
                finally:
                    duration=(time.monotonic_ns()-start)//1000000
                    with self._locked():
                        doc=self._read_goal(self._key(item_id))
                        if doc and not doc["withdrawn"] and doc["durationMs"] is None:
                            doc["durationMs"]=duration
                            self._write(doc)
            return super().run(item_id,title,timed)
    return WithGoals
