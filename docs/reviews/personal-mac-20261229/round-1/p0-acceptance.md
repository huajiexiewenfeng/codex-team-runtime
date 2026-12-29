# P0 验收记录 · 两处只读路径

[第一轮入口](README.md) · [补充观察](observations.md) · [从设计基线到受测版本的差异](https://github.com/huajiexiewenfeng/codex-team-runtime/compare/dbb279f4109794434b5e9419ca448ba8018dfed4...ddbff8147a185dbc88fac792930380125fc4aed1)

**验收日为 2026-12-29。** 当日 Mac 实际入口已观察到两项改动。下文区分仓库可复跑的合成测试、原验收组在隔离环境做的对照，以及本机切换时的只读观察。现场信息经过汇总，复跑公开测试不会访问原始记录。

## 四次变更

| 版本 | 范围 | 检查入口 |
| --- | --- | --- |
| [b146e95](https://github.com/huajiexiewenfeng/codex-team-runtime/commit/b146e9501f57fafa8b1b649a15d9e5f82fc8b77f) | 关联团队的身份读取与动态池查询共用严格的小回执核对 | [查询契约](../../../../examples/registry_pool_status.md) · [边界与异常](../../../../python/tests/test_registry_pool_status.py) |
| [015bf5b](https://github.com/huajiexiewenfeng/codex-team-runtime/commit/015bf5b960a6e70a18ba234589c24315de0bbcb5) | 识别不同接力顺序、统计已核范围、区分旧页面与缺失数据 | [显示契约](../../../../examples/rsi_window.md) · [窗口用例](../../../../python/tests/test_rsi_window.py) |
| [6c9e5db](https://github.com/huajiexiewenfeng/codex-team-runtime/commit/6c9e5db06910a290360f14d88931423ac375d1b6) | 在已核静默步骤中允许同角色附注，附注不计入推进证据 | `test_quiet_notes`、`test_quiet_note_guards` |
| [ddbff81](https://github.com/huajiexiewenfeng/codex-team-runtime/commit/ddbff8147a185dbc88fac792930380125fc4aed1) | 保留封存旧密集窗口的有效时段，按截止时刻区分待完成和未闭合 | `test_legacy_intensive_expiry` |

涉及三个程序文件、两份合成测试、两份说明。未修改研究写端、投递、模型、团队角色、调度、原生决定或计量规则。仓库与 Mac 采用同一修复逻辑，安装时保留了原环境的适配器、入口包装和受控映射。仓库文件树不能代表所有已安装文件的字节内容。

## 公开合成用例

| 输入 | 改前观察 | 本次检查 |
| --- | --- | --- |
| CEO → Liaison → Manager 与 Liaison → Manager 两种交接，原写者生成事件，传输为替身 | 两条路径的概况均为空，各增一个异常 | 两条路径各读到 5/5 次闭合，异常增量 0 |
| 完整本地诊断后静默结束的五件 | 旧口径本地完成 0 | 本地完成 5，首研和闭合均为 0。直接采样且无推理的五件，本地完成仍为 0 |
| 同一封存旧密集窗的 288 次扫描 | 旧读者只枚举到 192 | 本地完成 285、首研 284、闭合 3。第 289 件标不支持。普通旧窗仍限 192 |
| 读到缺件、重复、摘要不符或读中变化 | 可影响整段概况 | 分列缺号、拒绝、未支持和暂态。保留其余可核数。完整性不足时不能把部分数当作全量 |
| 合法的关联状态，含适配器输出恰好 4 MiB、少 1 字节和多 1 字节 | 身份读取成功，完整回显超限时池查询失败 | 身份与池查询均成功，完整输入仍受检。错误主体、损坏输入和回执类型错误仍拒绝 |

读数的顺序与来源见[写端](../../../../python/src/codex_team_context/personal_window.py)、[读端](../../../../scripts/rsi_board_data.py)、[前端](../../../../web/rsi/app.js)与[注册表实现](../../../../python/src/codex_team_context/team_registry.py)。一次扫描可以既有本地诊断又有首研，各列不能相加。接力闭合由窗口完成凭据证明，是否保留另查正式决定。

## 现场与独立对照

- **大状态。** 单独用已安装适配器核对同一批 7 个真实团队的只读前检，能完成该步的团队从 5 个增至 7 个。两个超限样本现在分别返回 64 和 67 字节。只用本人的正式入口核实本队查询结果，未冒用任何其他经理身份。未逐队唤醒会话。
- **窗口。** 原绑定窗口读到 42 次扫描、8 次本地完成、42 次首研和 6 次闭合。末件有处理结果却缺最终完成件。用同一组材料检验截止前、截止时和截止后，待完成从 1 变为 0，未闭合从 0 变为 1，闭合数未增加。
- **分段。** 两份历史材料分别只读复算。第一段的四列为 36、3、1、0，第二段为 28、12、0、0。第二段原先只认出 1 次本地完成，复查另有 11 次静默诊断。没有把这两段拼入正式看板。
- **业务字段。** 在切换时同一批 49 轮、72 项改动中，团队、轮次、目标、决定、各项及共用 Token 归属均保持一致。53 项只有部分用量，19 项缺数。已有用量只提供下界。没有取出或公开业务正文和用量流水。
- **切换和回退。** 原窗口和队列未重放。核对实际加载的注册表路径、原看板地址的响应、三档浏览器宽度和一次自然刷新。对备份副本演练恢复旧版、重新应用，配置与看板制品逐项核对一致。运行中的服务未反复切换。

这些结果仅覆盖本次入口和观测时点。看板只读一个获准来源，跨文件末检不能提供原子快照。保留 4 MiB 输出上限，预留、登记、退出等管理写入沿用原路径。未证明任意规模均可用，未测长期节省或经营收益。

## 在干净检出目录复验

验收时用 macOS、Python 3.12 和 Node.js 26。以下是离线合成测试，可在本仓库根目录的 POSIX 终端运行。需要 `python3` 具备 `venv`，且 `node` 在 PATH。命令只在临时环境中暴露当前检出的 Python 源码，供以隔离模式启动的子进程读取。只设置测试框架的模块搜索路径可能造成子进程找不到包。

```sh
python3 -IB - <<'PY'
import os, pathlib, subprocess, tempfile, venv
root = pathlib.Path.cwd()
with tempfile.TemporaryDirectory() as tmp:
    home = pathlib.Path(tmp).resolve()
    venv.EnvBuilder(with_pip=False).create(home / "venv")
    py = str(home / "venv/bin/python")
    env = dict(PATH=os.environ["PATH"], HOME=str(home), TMPDIR=str(home),
               CODEX_TEAM_CONTEXT_PYTHON=py, LANG="en_US.UTF-8")
    def run(*args):
        subprocess.run(args, env=env, check=True)
    site = subprocess.check_output([py, "-I", "-c",
        "import sysconfig; print(sysconfig.get_path('purelib'))"], env=env, text=True)
    (pathlib.Path(site.strip()) / "review.pth").write_text(
        str(root / "python/src") + "\n", encoding="utf-8")
    for test in ("test_registry_pool_status.py", "test_rsi_window.py"):
        run(py, "-IB", "-m", "unittest", "discover", "-s", "python/tests", "-p", test)
    run("node", "--check", "web/rsi/app.js")
PY
```

本次复跑结果为池查询 6 项、窗口 24 项通过，前端语法检查通过。扩展回归另用测试依赖验证了 533 项 Python 测试（含 157 个单列子例）和 49 项 Node.js 测试。两组有重叠，不将 30 项重复计入。扩展回归覆盖注册表、动态池、派工、研究窗口、RSI、应用检查及相关角色测试，未声称全仓所有平台均已验证。

## 回退边界

若出现伪闭合、误计费、角色或权限误放、原决定意外改变，先隔离对应读端。窗口改动按表中后三次变更倒序撤回，前后端一起核对。池查询可以单独撤回第一次变更。只在独立副本处理源码，逐组重跑正反例和原样本对照。回到旧读端会重新出现漏显或大状态查询限制。

运行环境恢复另核权限、当前指纹、在途任务及原备份。按受影响组件恢复上一个受信制品，核实实际加载版本和可区分新旧行为的样本。若存在后续变更或冲突，停止切换。不得拿旧任务状态覆盖新进度，不重发、不重启旧窗口。
