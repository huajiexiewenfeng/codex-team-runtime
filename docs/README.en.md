# Codex Team Runtime

**Run a team of Codex sessions with one place to review the work.** A Manager splits the task, Workers make changes in parallel, and a Liaison explains progress. Local records show who owns each task, what came back for rework, and which version passed review.

[简体中文](../README.md) · [Offline demo](#offline-demo) · [Install](#install-or-upgrade) · [Screenshots](workbench-tour.md) · [Documentation](README.md) · [Releases](https://github.com/huajiexiewenfeng/codex-team-runtime/releases)

## Offline demo

**Two submissions, one request for changes. Why is the task still open?** Follow these six events in the sample workbench.

[![The Manager assigns task T-2. Worker 02 submits twice, with one change request between submissions. The second review is still open.](assets/review-trace.svg)](../examples/team-workbench/state.json)

You need Git and **Node.js 22+**. The demo runs offline after cloning, with no dependencies to install and no model calls. From an existing checkout, run just the last line at the repository root.

```sh
git clone --depth 1 --branch v0.3.0 https://github.com/huajiexiewenfeng/codex-team-runtime.git
cd codex-team-runtime
node src/cli.mjs workbench-serve examples/team-workbench/manifest.json --port 0
```

Open the full URL printed in your terminal. Keep it private because it includes a temporary access token. Press `Ctrl+C` to stop the server.

The interface is in Chinese. **“1/2 个团队可用” (one of two teams available) is expected.** One team deliberately has a missing file so you can check that the other team still works.

1. Select **离线演示团队** (demo team), then **查看执行明细** (task details).
2. Open **审查与返工闭环** (review and rework). Find **待验收** (awaiting approval) and read **最近事件** (recent events) from bottom to top.

At 08:12 the Manager asked for a fix for missing timestamps. The Worker resubmitted at 08:13. The last event at 08:14 opens another review. **A submission and an approval are separate events.** [See the demo screen](assets/workbench-tasks.png).

## When a team helps

Consider a refund feature. A backend Worker can guard against duplicate requests while another Worker builds the UI. The Manager agrees on the contract first, assigns file ownership, then tests the combined result. The Liaison brings the product question back to you. Should the first release support partial refunds?

Even three passing tests can miss the reported defect. The UI might handle a missing value, null, and a positive amount, yet still display a dash for `0`. The Manager can return that task with a reproducible example and check the next submission against it.

## Workbench

In this **fictional five-team example**, the order team has 9 of 12 items approved. The highlighted question is waiting for a product decision. The [gallery](workbench-tour.md) uses a richer dataset than the offline demo.

[![Local workbench showing five teams, the current refund task, an open decision, and the next step.](assets/workbench/overview.png)](workbench-tour.md)

Explore [member and model usage](workbench-tour.md#团队与成员), the [task timeline](workbench-tour.md#任务时间线), and [Watchdog alerts](workbench-tour.md#watchdog-监控). Member and model totals group the same usage, so adding them double-counts it. Usage without a reliable task match stays unattributed.

## Install or upgrade

For a real team, use Git, Node.js 22+, Python 3.11+, and a Codex host with independent sessions and MCP tools. Use the clone command above for a clean checkout of [v0.3.0](https://github.com/huajiexiewenfeng/codex-team-runtime/releases/tag/v0.3.0). Real tasks use the host’s permissions and model quota. Skip installation if you only want the demo.

> [!IMPORTANT]
> The [installer](../scripts/install-local.py) reads tracked files, including local edits. Check the revision and working tree first. It creates a separate runtime and Python environment, configures the `team_context` MCP server, installs `manager-session` and the Watchdog package, and updates user-level `hooks.json`. Back up local customizations and wait for a safe point in active work before upgrading.

Run this from a trusted checkout with network access for Python dependencies. On Windows, use `python` if it selects Python 3.11 or later. If Node is outside PATH, append `--node` followed by the absolute path to the executable.

```sh
python3 scripts/install-local.py
```

1. Save `runtimeRoot` and `backup` from the installation receipt. Upgrades preserve the existing registry path and model policy.
2. Review `Team Runtime: preserve recipient model and reasoning` in the Codex Hooks settings or `/hooks`. Once trusted, the rule filters model and reasoning overrides from **all** of your direct `send_message_to_thread` calls, including messages outside a team.
3. Restart Codex when convenient so existing MCP connections pick up the release. Team creation, scheduled reports, and the [Watchdog background service](watchdog-background-production-20261116.md) require separate steps.

## Start a team

Send this to the Codex session you want as Manager. **This authorizes team setup.**

> Use `$manager-session` with this session as Manager. Check for an existing team and reuse it where possible. If this is our first team, create the minimum team and verify that each member is ready. Report the roles. Do not assign project work yet.

The default minimum is one Manager, one Liaison, and one Worker. Each member confirms its identity in its own session. The Manager verifies readiness. Then you can ask for a specific step.

| Step | Example request |
| --- | --- |
| Discuss | “How should we prevent duplicate refunds? Give me trade-offs before assigning work.” |
| Execute | “Implement the agreed contract. Split the UI and API work, check that a double click produces one refund, and hold the release.” |
| Resume | “Resume the refund task. What passed review, what evidence is missing, and what needs my decision?” |

A Worker can own a module across tasks. Additional Workers can run independent tasks if the host supports [dynamic pools](../skills/manager-session/references/dynamic-pool.md) and `pool_status`. The pool defaults to a limit of 10 dynamic Workers per team. An idle session may still own work awaiting approval.

## How it fits together

- The [Manager skill](../skills/manager-session/SKILL.md) defines who can assign work and who reviews it.
- [Team Context MCP](team-context.md) looks up registered roles by host and session. The [Node.js runtime](runtime-usage.md) records tasks and decisions locally.
- The [workbench](../TEAM-WORKBENCH-API.md) displays a read-only view. The host delivers messages. Check [delivery evidence](../skills/manager-session/references/delivery-recovery.md) before retrying an uncertain send.

The [L6 Liaison proposal](design/liaison-l6/README.md) and the [personal-mac development branch](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/personal-mac) describe separate experiments. Installing v0.3.0 does not enable autonomous research.

[Operations guide (中文)](operations-guide.md) · [Documentation map (中文)](README.md) · [Contributing](../CONTRIBUTING.md) · [MIT license](../LICENSE)
