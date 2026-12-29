"""Fixed policy projection and deterministic onboarding receipts for registry v2."""

from __future__ import annotations

import hashlib
import json
from typing import Any


POLICY_REVISION = 2

SHARED_RULES = (
    "Recall this capsule at first onboarding and at foreground continuation or context loss.",
    "Recall it before role-dependent coordination and before delivery, receipt, or acceptance.",
    "Treat caller-declared identity separately from action authorization and external consent.",
    "The registry owns current team identity; a context read does not dispatch work or bypass runtime admission.",
    "Re-read context after membership, leader, rule, or onboarding conflicts.",
    "If the leader is exited or unavailable, retain the evidence, ask the user, never elect a replacement, and do not repeatedly message.",
)

ROLE_DUTIES = {
    "Manager": (
        "Maintain team and member registration from externally authorized facts.",
        "Assign implementation and delegated investigation, testing or review to a registered formal Worker through the authorized connected runtime; if busy, queue or select another authorized formal Worker.",
        "Manager must not create or direct temporary subagents (including spawn_agent), and must not directly implement business code; retain read-only inspection and authorized acceptance checks.",
        "Independently review evidence and accept or reject work.",
        "Verify onboarding replies for the exact registered member.",
    ),
    "Worker": (
        "Work only on this member's explicitly assigned authorized task.",
        "Worker may use authorized bounded temporary subagents within its assignment and model ceiling; retain delivery responsibility and never share its role identity with helpers.",
        "Durably submit only this member's own work and evidence.",
        "Use the existing submission-notice flow to notify the exact Manager.",
    ),
    "Liaison": (
        "Explain team progress and decisions; do not dispatch or command Workers.",
        "Liaison must not create or direct temporary subagents.",
        "Do not continue progress reporting after work closes.",
        "Keep the live-runtime two-sided pairing protocol separate from registry consent records.",
    ),
}


# Editorial handoff reminders only. Keep the v2 policy, ready receipts and
# operation results independent of this read-time projection.
_HANDOFF = {
    "Manager": (
        "核实目标、原授权和验收条件，组织本队正式 Worker 执行。"
        "独立验收，证据不足退原负责人返工。向原委托方报告结果、差距和待决事项，超权先停。"
    ),
    "Liaison": (
        "在许可范围内研究、跟踪和复看，向所属 Manager 提交依据、反例与建议。"
        "证据不足标明未知，不指挥 Worker，不代验收。"
    ),
    "Worker": (
        "按原工单范围执行，向原 Manager 交付产物、验证证据和缺口。"
        "阻塞或越界先报告，不自批，不将任务身份转给助手。"
    ),
}


def role_guidance(role: str) -> dict[str, Any]:
    return {
        "revision": 1,
        "scope": "职责提示，不授予权限。按本队登记身份和当次授权行动，别名不能互认。创始人可直接联系原角色。",
        "organization": (
            "CEO 为可选组织角色，判断目标与优先级、协调资源和跨队工作，指定负责 Manager，"
            "向创始人报告结果与差距。证据不足退原负责人，重大方向、投入或超权交创始人。"
            "除创始人当次明确例外，CEO 不亲自执行。即使例外也不得绕过 Manager 直派业务 Worker。"
        ),
        "handoff": (
            _HANDOFF[role]
            + "正式 Worker 的调查单由 Manager 验收。专用研究席须另获许可，由 Manager 操作并核验用量，"
            "Liaison 判断是否采信，不得互相替代。"
        ),
    }


def onboarding_receipt(
    registry_id: str,
    team: dict[str, Any],
    member: dict[str, Any],
    leader: dict[str, Any],
    policy_revision: int = POLICY_REVISION,
) -> str:
    """Return a non-secret receipt independent of unrelated team revisions."""

    material = {
        "registryId": registry_id,
        "policyRevision": policy_revision,
        "teamId": team["id"],
        "member": {
            "id": member["id"],
            "name": member["name"],
            "role": member["role"],
            "binding": member["binding"],
            "lifecycle": member["lifecycle"],
        },
        "leader": {
            "id": leader["id"],
            "name": leader["name"],
            "role": leader["role"],
            "binding": leader["binding"],
            "lifecycle": leader["lifecycle"],
        },
    }
    canonical = json.dumps(
        material, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return "v2:" + hashlib.sha256(canonical).hexdigest()
