"""Offline Mac example. Run as a separate process from a trusted checkout."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def require(ok):
    if not ok:
        raise RuntimeError("unexpected demo state")


def main():
    if sys.platform != "darwin" or sys.version_info < (3, 10):
        raise SystemExit("Requires macOS and Python 3.10+")
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        raise SystemExit("Run python3 -IBS examples/initiative_demo.py")
    node = shutil.which("node")
    if not node:
        raise SystemExit("Put Node.js 22+ on PATH")
    source = Path(__file__).resolve().parents[1]
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir="/private/tmp") as home:
        os.environ.clear()
        os.environ.update(HOME=home, TMPDIR=home, PATH=f"{Path(node).parent}:/usr/bin:/bin")
        tempfile.tempdir = home
        sys.path[:0] = [str(source / "python/src"), str(source / "python/tests")]
        from test_discovery_front import Linked
        from codex_team_context.discovery import Denied
        from codex_team_context.discovery_front import Operator
        from codex_team_context.initiative_front import Initiative

        with Linked() as team:
            path = team.root / "demo.json"
            cfg = team.config
            before = [p.read_bytes() for p in (team.registry, team.state)]

            def host(method, **payload):
                path.write_text(json.dumps(cfg))
                result = Operator(str(path)).call(method, payload)
                if method in ("grant", "revise"):
                    cfg["epoch"] = result["epoch"]
                    path.write_text(json.dumps(cfg))
                return result

            # Only a synthetic host may simulate both actors and their approvals.
            def actor(role):
                return Initiative(str(path), actor=cfg[role], turn=cfg[role+"Turn"],
                                  proof=cfg["proof"])

            def liaison(method, **payload):
                return actor("liaison").call(method, payload)

            def manager(method, **payload):
                return actor("manager").call(method, payload)

            grant = team.grant
            grant["goal"].update(intent="减少返工", metric="返工次数", floor="保持验收标准")
            host("grant", **grant)
            recalled = host("recall", revision=1, prior=False)
            require(recalled["goal"] == grant["goal"])
            print("目标 v1", recalled["goal"]["intent"])

            host("append", id="signal", category="ambiguous-label")
            box = liaison("inbox")
            scope = box["scope"]
            ref, = box["refs"]
            fact = liaison("fact", scope=scope, ref=ref)
            require(fact["category"] == "ambiguous-label")
            idea = liaison("decide", scope=scope, ref=ref, op="idea", topic="opportunity",
                           action="suggest", reason="标签可能有歧义", next="试读两版说明")
            key = dict(scope=scope, proposal=idea["proposal"])
            require(manager("view", **key)["topic"] == "opportunity")
            print("目标外建议已登记，等待明确答复")
            manager("reply", **key, op="answer", decision="trial", reason="仅限模拟试读")
            host("append", id="sample", category="few-responses")
            trial = manager("reference", scope=scope, id="sample")
            manager("feedback", **key, ref=trial["ref"], op="feedback",
                    outcome="unknown", evidence="试读反馈不足")
            pending = liaison("view", **key)["pending"]
            review = dict(**key, feedback=pending["feedback"], op="review",
                          conclusion="unknown", reason="证据不足", next="有新增试读反馈再核对")
            result = liaison("review", **review)
            require(liaison("review", **review) == result)
            require(len(manager("view", **key)["reviews"]) == 1)
            require(liaison("inbox")["status"] == "quiet")
            print("同号复看只记一次，无新反馈时保持静默")

            require(host("recall", revision=1, prior=False)["goal"] == grant["goal"])
            revised = dict(grant["goal"], metric="每轮返工次数")
            host("revise", op="edit", fromEpoch=1, fromRevision=1, confirmation="new-approval",
                 priorConfirmation=None, goal=revised, due=grant["due"], review=True)
            current = host("recall", revision=2, prior=False)
            require(current["goal"] == revised and current["prior"] is None)
            try:
                liaison("view", **key)
            except Denied:
                pass
            else:
                raise AssertionError("old scope accepted")
            require(liaison("inbox")["status"] == "quiet")
            require(before == [p.read_bytes() for p in (team.registry, team.state)])
            print("明确换版至 v2", current["goal"]["metric"], "旧建议不可跨版读取")


if __name__ == "__main__":
    main()
