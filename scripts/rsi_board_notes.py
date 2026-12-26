"""Controlled descriptions for already validated native rows. No raw excerpts."""
from decimal import Decimal
import re
import unicodedata


_CHOICES = {"keep": "保留", "withdraw": "撤回", "stop": "停止", "retry": "重试"}
_GUARDS = {"pass": "通过", "fail": "未通过", "conflict": "有冲突", "unknown": "未知"}
_UNITS = {"组": "组", "次": "次", "条": "条", "例": "例", "份": "份", "个": "个"}
_PRIMARY = re.compile(
    r"(?:^|[，,。；;：:\s]|片段|检索|测量|复测|复看|验证)(?:主组|主样本|主测试组|同项(?:写回)?(?:遗漏主组|遗漏试验|遗漏对照)?)"
    r"\s*(?:[:：]|共计|共|为|包含|计)?\s*([1-9][0-9]{0,5})\s*([组次条例份个])"
    r"(?![A-Za-z0-9./~到至\-])")
_UNCERTAIN = re.compile(r"不截|未截|避免|防止|已修复|已解决|不存在|否定|无证据|排除|未能|未见|没有|无此|未发现|未证实|未确认|不再|并非|不应|不会|不含|否认|"
                        r"未必|未通过复核|并无|未证明|不支持|未观察|不能确认|不足以|未显示|不代表|不能证明|并不|不是|未减少|不增加|未上升|"
                        r"不升|未改善|无改善|未复现|不成立|不属实|未发生|并未|未出现|未增加|未变慢|未丢失|保密|隐藏|勿展示|不公开|假设|怀疑|可能|如果|是否|尚待|待核|尚未|预计|计划|假如|[?？]")
_UNSAFE = re.compile(r"密钥|密码|口令|指令|凭据|执行命令|bearer|secret|password|token|ignore previous|"
                     r"凭证|用户编号|用户标识|身份编号|thread[_-]?id|session[_-]?id|sk[-_]|[a-f0-9]{32,}|\d{11,}|api[_-]?key|authorization|credential|https?:|www\.|[<>`@]|\$\(", re.I)


def _signal(value):
    s = unicodedata.normalize("NFKC", value or "").lower()
    if _UNSAFE.search(s) or _UNCERTAIN.search(s):
        return ""
    return s


_TOTAL = re.compile(r"(?:^|[,(、;。\s])合计\s*([1-9][0-9]{0,5})\s*([组次条例份个])(?=[。),;]|$)")
_HITS = re.compile(r"^\s*([1-9][0-9]{0,5})\s*(次)(?:普通|合成|文件|文本|检索|查询|的|\s)*唯一(?:正文|关键词)?命中(?:中|内|,)")
_MISSES = re.compile(r"同项(?:慢查|慢查询|写回|查询|的|\s)*(?:漏记|遗漏|漏写)(?:数)?(?:由|从)\s*"
                     r"([0-9]{1,6})/([1-9][0-9]{0,5})\s*(?:降至|降到|→)\s*"
                     r"([0-9]{1,6})/([1-9][0-9]{0,5})(?=$|[。;,\s])")
_CPU = re.compile(r"\bcpu\s*(?:耗时|时间|用时|开销)?\s*中位数\s*"
                  r"([0-9]{1,8}(?:\.[0-9]{1,6})?)\s*(毫秒|秒|ms)?\s*(?:→|至|到)\s*"
                  r"([0-9]{1,8}(?:\.[0-9]{1,6})?)\s*(毫秒|秒|ms)(?=$|[。;,\s)])")


# Require positive evidence for both labels. A later correction invalidates
# the field as a whole, even when the initial measurement looks conclusive.
_DISPUTED = re.compile(
    r"若|假定|猜测|推测|担心|疑|或许|可能|待确认|待复|待查|能否|尚无|尚不|无依据|缺失|"
    r"错误|有误|误报|澄清|推翻|相反|更正|不实|不准|未核|不确定|不可靠|无效|所谓|仅供|举例|例如")
_CONFIRMED = re.compile(
    r"(?:独立)?(?:复核|复测)?(?:已)?(?:证实|确认|实测)(?:截(?:断)?首词|首词截断)"
    r"(?:且|并|,)\s*cpu\s*(?:开销|耗时)?(?:大幅|明显|显著)?(?:变慢|增加|上升)"
    r"[。 ]*(?:/[a-z0-9._/-]+)?")
_TRUNCATION = re.compile(
    r"(?:^|[。;])\s*两词相距\s*[1-9][0-9]{0,5}\s*码点,\s*(?:[1-9][0-9]{0,5}\s*字)?"
    r"可容纳却截(?:断)?首词(?:,\s*([1-9][0-9]{0,5})\s*项中\s*([0-9]{1,6})\s*项复现)?[。;]")


def _sample(metric, evidence):
    counts = set()
    s = _signal(metric)
    if re.match(r"^同项[^()。;]{0,48}(?:数|率)\(", s) and not re.search(r"对照|异项|跨项|扫描", s):
        if s.count("合计") != 1:
            return ""
        for m in _TOTAL.finditer(s):
            counts.add((int(m[1]), _UNITS[m[2]]))
    hits = _HITS.match(s)
    if hits:
        if len(re.findall("唯一(?:正文|关键词)?命中",s)) != 1 or "合计" in s:
            return ""
        parts = re.search(r"展开\s*([0-9]{1,6})\s*、合并\s*([0-9]{1,6})", s)
        if parts and int(parts[1])+int(parts[2]) != int(hits[1]):
            return ""
        counts.add((int(hits[1]), _UNITS[hits[2]]))
    for value in evidence:
        s = _signal(value)
        for match in _PRIMARY.finditer(s):
            tail = s[match.end():].lstrip()
            if re.match(r"(?:到|至|或|约|左右|以上|以下|以内|[~±/\-]|[、,和及与+]\s*\d)", tail):
                return ""
            counts.add((int(match[1]), _UNITS[match[2]]))
    if len(counts) != 1:
        return ""
    n, unit = counts.pop()
    for value in evidence:
        for m in _MISSES.finditer(_signal(value)):
            if int(m[2]) != n or int(m[4]) != n:
                return ""
    return f"主组 {n} {unit}"


def _change(value):
    s = _signal(value)
    if re.search(r"仅对已校验[、,\s]*无票(?:且|并)?有\s*pending\s*的?\s*route\s*/\s*claim\s*跳过健康探测", s):
        return "仅对已校验、无票且有在途记录的路由和领取操作跳过健康探测。"
    if re.search(r"(?:pending|待处理|在途|未决)(?:记录|任务|项|请求|状态|时|则|直接|先|,|\s){0,8}"
            r"(?:跳过|略过|省去|不做|不再执行|不触发)(?:本地|模型|额外|慢速|前置|的|\s){0,5}健康(?:探测|检查|探针)", s):
        if not re.search(r"无\s*(?:pending|待处理|在途|未决)|禁止|取消跳过", s):
            return "调整健康探测顺序，有在途记录时跳过探测。"
    if re.search(r"同项(?:目的|任务|结果|记录|\s)*写回", s) and re.search(r"遗漏|漏写|丢失|漏记", s):
        return "调整同一项的结果写回，针对遗漏问题。"
    if re.search(r"(?:检索|命中|搜索)(?:结果|词|内容|的|文本|上下文|\s){0,4}(?:片段|摘要|截取|截断|窗口)", s):
        return "调整检索命中片段的处理方式。"
    return "已有变更方案，具体改动未公开。"


def _signals(value, plan=None, trial=None, *, measured_withdrawal=False):
    s = _signal(value)
    tradeoff = False
    if not s and measured_withdrawal:
        # Only the standalone cost-benefit judgement is affirmative. Recheck
        # the entire field for any other uncertainty or private marker.
        raw = unicodedata.normalize("NFKC", value or "")
        if raw.count("不足以") == 1 and not _UNSAFE.search(raw):
            checked, n = re.subn(r"(?:^|(?<=[。;]))\s*主指标改善不足以抵消回退(?=\s*(?:[。;]|$))",
                                 "收益不抵成本", raw)
            if n:
                s = _signal(checked)
                tradeoff = True
    if _DISPUTED.search(s):
        return ""
    facts = []
    direct = _CONFIRMED.fullmatch(s)
    measured = _TRUNCATION.search(s)
    if measured and measured[1] and not 0 < int(measured[2]) <= int(measured[1]):
        return ""
    if direct or measured:
        times = list(_CPU.finditer(s))
        if direct:
            facts.extend(("首词截断", "CPU 开销增加"))
        elif len(times) == 1 and s.count("cpu") == 1 and times[0].start() >= measured.end():
            a, unit, b, end_unit = times[0].groups()
            if (not unit or unit == end_unit) and Decimal(a) < Decimal(b):
                facts.extend(("首词截断", "CPU 开销增加"))
    if tradeoff and (direct or not facts):
        return ""
    misses = list(_MISSES.finditer(s))
    if len(misses) == 1 and plan and trial and trial.get("proof") and plan.get("direction")=="lower":
        a, n, b, m = map(int, misses[0].groups())
        if (n == m and 0 <= b < a <= n and a == plan.get("before") and b == trial.get("after")
                and trial.get("metric") == plan.get("metric") and "同项" in (plan.get("metric") or "")
                and all(int(m[1]) == n for m in _TOTAL.finditer(_signal(plan["metric"])))):
            facts.append("同项遗漏减少")
    other = re.search(r"异项(?:慢查|慢查询|写回|查询|\s)*仍漏\s*([1-9][0-9]{0,5})/([1-9][0-9]{0,5})(?=$|[。;,\s])", s)
    if (other and int(other[1]) <= int(other[2])) or re.search(r"(?:异项|不同项|跨项)(?:写回)?(?:仍有|仍存在|仍会|还有|仍|有)(?:写回)?遗漏", s):
        facts.append("不同项仍有遗漏")
    return "、".join(facts)


def _measurement(plan, trial):
    guard = _GUARDS.get(trial.get("guard"))
    if not guard:
        return ""
    result = "测量保护" + guard
    a, b = plan.get("before"), trial.get("after")
    if (trial.get("proof") and plan.get("metric") and trial.get("metric") == plan["metric"]
            and all(type(v) is int and abs(v) < 2**53 for v in (a, b))):
        result += f"，指标从 {a} 变为 {b}"
    return result


def describe(record, rows, overrides):
    # Use exactly the board's own policy. Import lazily because the board calls us.
    from rsi_board_data import clean

    out = dict(record)
    requests = [r["request"] for r in rows]
    by_op = {q["op"]: q for q in requests}
    plan, trial = by_op.get("plan", {}), by_op.get("measure", {})
    summary = _measurement(plan, trial)
    reviews = []
    evidence = [trial.get("effects"), trial.get("metric")]
    if "reason" not in overrides and record.get("decision") and by_op.get("decide"):
        evidence.append(by_op["decide"].get("reason"))
    history = [dict(h) for h in record.get("history", [])]
    for i, q in enumerate(requests):
        op, note = q["op"], ""
        if op == "measure":
            note = summary
            findings = _signals(q.get("effects"))
            if findings:
                note += "，测量记录指出" + findings
        if op == "review" and q.get("choice") in _CHOICES:
            note = "复看建议" + _CHOICES[q["choice"]]
            if "reason" not in overrides:
                evidence.append(q.get("reason"))
                facts = _signals(q.get("reason"), plan, trial)
                if facts:
                    note += "，指出" + facts
            reviews.append(note)
        if (note and i < len(history) and history[i].get("op") == op
                and history[i].get("note") in (None, "", q.get("choice"))):
            history[i]["note"] = note
    if history:
        out["history"] = history
    if "change" not in overrides and plan.get("change") and not clean(record.get("change")):
        out["change"] = _change(plan["change"])
    if ("sample" not in overrides and not record.get("sample") and trial.get("proof")
            and trial.get("after") is not None):
        out["sample"] = _sample(trial.get("metric"), evidence)
    end = requests[-1] if requests else {}
    choice = end.get("choice")
    if ("reason" not in overrides and not clean(record.get("reason")) and end.get("op") == "decide"
            and rows[-1]["actor"] == "manager" and record.get("stage") == "decide"
            and choice in _CHOICES and record.get("decision") == choice):
        facts = _signals(end.get("reason"), measured_withdrawal=(
            choice == "withdraw" and bool(trial.get("proof")) and trial.get("after") is not None))
        basis = "决定记录指出" + facts if facts else "具体理由未公开"
        out["reason"] = "。".join(filter(None, [summary, *reviews, "负责人决定" + _CHOICES[choice] + "，" + basis])) + "。"
    return out
