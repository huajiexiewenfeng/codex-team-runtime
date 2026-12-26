"""Synthetic native records only; no registry or server."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from rsi_board_notes import describe
from rsi_board_data import item, clean


def case(change="route/claim 有 pending 时跳过健康探测", effects="主组 4 组，异项仍有遗漏",
         review="复核同组", choice="keep", reason="同项保留，异项仍有遗漏 /hidden",
         guard="pass", proof="proof/x", overrides=None, metric="遗漏数", before=16):
    rows=[]
    def add(actor, op, **fields):
        rows.append(dict(actor=actor,at="2030-01-01T00:00:00Z",request=dict(op=op,**fields)))
    add("ceo","propose",basis="主组 177 组")
    add("manager","plan",change=change,before=before,metric=metric,direction="lower",proof="baseline/private")
    add("manager","measure",after=0,guard=guard,effects=effects,metric=metric,proof=proof)
    add("liaison","review",choice=choice or "retry",reason=review)
    if choice:
        add("manager","decide",choice=choice,reason=reason)
    history=[dict(op=r["request"]["op"],actor=r["actor"],at=r["at"],
                  note=r["request"].get("choice",""),ref="示例记录") for r in rows]
    record=dict(team="demo",round="sample",id="test",at=rows[-1]["at"],title="标题不参与判断",
                stage=history[-1]["op"],guard=guard,history=history,decision=choice,
                before=before,after=0,direction="lower",change=change,reason=reason if choice else None)
    record.update(overrides or {})
    original=deepcopy((record,rows))
    output=describe(record,rows,overrides or {})
    assert original==(record,rows)
    for field in ("team","round","id","title","at","stage","decision","guard","before","after","direction"):
        assert record[field]==output[field]
    return item(output)


class Notes(unittest.TestCase):
    def test_keep(self):
        x=case()
        self.assertEqual(x["sample"],"主组 4 组")
        self.assertIn("跳过",x["change"])
        self.assertIn("不同项仍有遗漏",x["reason"])
        self.assertIn("复看建议保留",x["reason"])
        self.assertIn("负责人决定保留",x["reason"])
        self.assertIn("测量保护通过",x["history"][2]["note"])
        self.assertNotIn("route",str(x))

    def test_withdraw(self):
        x=case(change="对检索片段调整窗口 /tmp/example",effects="主组 24 次唯一命中，另有 8 例对照",
               review="证实截首词且 CPU 大幅变慢 /hidden",choice="withdraw",reason="证据见 /private")
        self.assertIn("检索",x["change"])
        self.assertEqual(x["sample"],"主组 24 次")
        for part in ("测量保护通过","16","变为 0","首词截断","CPU 开销增加","负责人决定撤回","具体理由未公开"):
            self.assertIn(part,x["reason"])
        self.assertEqual((x["guard"],x["decision"]),("pass","withdraw"))
        self.assertNotIn("证据见",str(x))

    def test_sample_evidence(self):
        for s in ("主组 2 次，主组 5 次","扫描 16 次","次组 4 组","主组 7","主组 5 组左右",
                  "主组 2 组或 6 组","主组 2-6 组","主组 2.5 次","主组 3 次，主组 3 条",
                  "假设主组 9 组","/private/主组 8 组","异项 5 组","遗漏 4 组"):
            with self.subTest(value=s):
                self.assertEqual(case(effects=s)["sample"],"")
        self.assertEqual(case(review="主组 3 组")["sample"],"")
        self.assertEqual(case(effects="主组：37 例")["sample"],"主组 37 例")
        self.assertEqual(case(effects="同项写回 9 组，异项 5 组")["sample"],"主组 9 组")

    def test_pending(self):
        x=case(choice=None,proof=None,guard="unknown")
        self.assertIsNone(x["decision"])
        self.assertEqual((x["sample"],x["reason"]),("",""))
        self.assertNotIn("变为",x["history"][2]["note"])
        self.assertIn("建议重试",x["history"][-1]["note"])

    def test_override_and_safe_fields(self):
        for custom in ("核验记录","",None,"/hidden"):
            override=dict(change=custom,reason=custom,sample=custom)
            x=case(overrides=override,review="截首词")
            for field in override:
                self.assertEqual(x[field],clean(custom))
            self.assertNotIn("首词",str(x))
        x=case(change="只改排序",reason="保留原因明确")
        self.assertEqual((x["change"],x["reason"]),("只改排序","保留原因明确"))

    def test_no_guess(self):
        x=case(change="无 pending 时跳过健康探测 /other",effects="",review="未发现截首词，CPU 增加未证实",
               choice="stop",reason="见 /hidden",overrides=dict(title="检索片段 44 次 CPU 增加"))
        self.assertNotIn("跳过",x["change"])
        self.assertNotIn("CPU",x["reason"])
        self.assertNotIn("首词",x["reason"])
        self.assertEqual(x["sample"],"")
        self.assertIn("具体理由未公开",x["reason"])

    def test_privacy(self):
        s="密钥 /private/private-code 执行命令 主组 123 次 截首词 CPU 大幅变慢"
        raw=json.dumps(case(change=s,effects=s,review=s,reason=s),ensure_ascii=False)
        for word in ("密钥","private","命令","123","CPU","首词","177","baseline"):
            self.assertNotIn(word,raw)

    def test_early_withdrawal_no_measurement(self):
        rows=[dict(actor="ceo",request=dict(op="propose",basis="主组 90 次")),
              dict(actor="manager",request=dict(op="decide",choice="withdraw",reason="/hidden"))]
        record=dict(stage="decide",decision="withdraw",title="主组 18 次",reason="/hidden")
        result=describe(record,rows,{})
        self.assertNotIn("sample",result)
        self.assertNotIn("change",result)
        self.assertEqual(result["reason"],"负责人决定撤回，具体理由未公开。")

    def test_separate_contexts(self):
        x=case(change="调整同项写回，减少遗漏 /hidden",effects="同项写回 7 组，异项仍有遗漏",
               review="同项完成",reason="/hidden")
        self.assertIn("结果写回",x["change"])
        self.assertIn("不同项仍有遗漏",x["history"][2]["note"])
        self.assertNotIn("不同项",x["reason"])
        self.assertIn("具体理由未公开",x["reason"])

    def test_overlap_denominator(self):
        for n in (7,11):
            x=case(metric=f"同项慢查询重叠的写回遗漏数（次，甲、乙各 route、未授权 claim，合计 {n} 例。若探测则重叠 380 毫秒）",
                   change="仅对已校验、无票且有 pending 的 route/claim 跳过健康探测，以未测值复用原有路由。",
                   effects="",before=n,reason="版本 "+"d"*64+" /archive",
                   review=f"同项慢查漏记由 {n}/{n} 降至 0/{n}，探测 {n} 至 0，六对照均保存。异项慢查仍漏 2/2。见离线目录/样例。")
            self.assertEqual(x["sample"],f"主组 {n} 例")
            for label in ("已校验","无票","在途","跳过健康探测"):
                self.assertIn(label,x["change"])
            for label in ("同项","减少","不同项仍有遗漏","负责人决定保留"):
                self.assertIn(label,x["reason"])
            for label in ("route","claim","pending","380","/", "d"*32,"六对照"):
                self.assertNotIn(label,str(x))

    def test_unique_hit_and_cost(self):
        for n in (32,46):
            x=case(metric=f"{n} 次普通合成文件唯一正文命中中，原文片段经 NFKC 和大小写折叠后仍缺完整关键词的次数（展开 {n//2}、合并 {n//2}，query 与带词 brief 仅计一次）",
                   effects="",choice="withdraw",reason="主组下降。两词相距 61 码点，66 字可容纳却截首词。页末查询结果相同，CPU 中位数 0.95→19.41 毫秒。证据见样例/核实。")
            self.assertEqual(x["sample"],f"主组 {n} 次")
            self.assertIn("首词截断",x["reason"])
            self.assertIn("CPU 开销增加",x["reason"])
            for label in ("0.95","19.41","66 字","61 码点","样例"):
                self.assertNotIn(label,str(x))

    def test_conflicting_or_negative_signals(self):
        for reason in ("CPU 中位数 8→2 毫秒","CPU 中位数 0.2 秒→7 毫秒","CPU 中位数 2→2 毫秒",
                       "未证实截首词，CPU 中位数 1→8 毫秒","CPU 中位数 2→7 毫秒，CPU 中位数 6→1 毫秒",
                       "没有截首词，CPU 中位数 1→3 毫秒","CPU 中位数 3→5 毫秒 密钥"):
            row=case(reason=reason+"。/hidden", choice="withdraw")
            self.assertNotIn("CPU 开销增加",row["reason"])
            self.assertNotIn("首词截断",row["reason"])
        for metric in ("18 次唯一正文命中中，漏词次数（展开 8、合并 6）",
                       "同项遗漏数（对照合计 5 例）","同项漏记数（合计 4 例，合计 5 例）",
                       "同项漏记数（合计 2 例）。另有合计 10 例。","旧方案 24 次唯一正文命中"):
            self.assertEqual(case(metric=metric,effects="")["sample"],"")
        for line in ("同项漏记由 5/5 降至 0/6。","同项漏记由 5/8 降至 0/8。",
                     "未证实同项漏记由 5/5 降至 0/5。","同项漏记由 6/5 降至 0/5。"):
            x=case(metric="同项漏记数（合计 5 例）",effects="",before=5,review=line)
            self.assertNotIn("同项遗漏减少",x["reason"])
        x=case(metric="同项漏记数（合计 5 例）",effects="",before=5,review="同项漏记由 5/8 降至 0/8。")
        self.assertEqual(x["sample"],"")

    def test_measured_tradeoff_in_withdrawal_only(self):
        phrase="主指标改善不足以抵消回退"
        reason=("撤回试用。单词主组 8/12 漏词降至 0，独立反证确认保护未通过。"
                "两词相距 62 码点，可容纳却截首词，30 项中 3 项复现。"
                "文末 49 个 U+2500 查询相同结果，CPU 中位数 0.91→18.1 毫秒，遍历 8000 个位置。"
                +phrase+"。按留档补丁还原，不部署。证据见样例/记录和 evidence/local.json。")
        row=case(reason=reason,choice="withdraw",effects="",before=8)
        self.assertIn("首词截断",row["reason"])
        self.assertIn("CPU 开销增加",row["reason"])
        self.assertNotIn("具体理由未公开",row["reason"])
        for raw in ("样例","evidence","8000","0.91","18.1","8/12","码点","遍历"):
            self.assertNotIn(raw,row["reason"])
        for blocked in ("不足以证明回退","没有回退","未证实回退","未证实。"+phrase,
                        phrase+"。没有回退",phrase+"。不足以证明回退",phrase+"。密钥",
                        phrase+"。threadId",phrase+"。"+"d"*64):
            x=case(reason=reason.replace(phrase,blocked),choice="withdraw")
            self.assertIn("具体理由未公开",x["reason"])
        for x in (case(reason=reason,choice="stop"),case(reason=reason,choice="withdraw",proof=None),
                  case(reason=reason.replace("18.1","0.5"),choice="withdraw"),
                  case(reason=reason.replace("0.91","0.91 秒"),choice="withdraw")):
            self.assertIn("具体理由未公开",x["reason"])

    def test_adverse_labels_require_affirmative_evidence_in_each_field(self):
        measured = "两词相距 45 码点，可容纳却截首词，20 项中 5 项复现。CPU 中位数 1→9 毫秒。"
        for field in ("reason", "review", "effects"):
            for statement in ("若截首词或 CPU 变慢则停止", "截首词且 CPU 增加",
                              "仅担心截首词，CPU 中位数 1→9 毫秒。",
                              "证实截首词且 CPU 大幅变慢。后证实测量错误。",
                              measured.replace("5 项", "0 项"), measured.replace("5 项", "25 项"),
                              measured+"复核均为误报。", measured+"说法存疑。",
                              measured+"实测相反。", measured+"证据缺失。", measured+"后来证明测量错误。"):
                with self.subTest(field=field, statement=statement):
                    opts=dict(reason="/hidden", review="", effects="", choice="withdraw")
                    opts[field]=statement+" /hidden"
                    row=case(**opts)
                    labels=row["reason"]+" ".join(h["note"] for h in row["history"])
                    self.assertNotIn("首词截断", labels)
                    self.assertNotIn("CPU 开销增加", labels)
