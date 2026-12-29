# 参与 Codex Team Runtime

[项目首页](README.md) · [English](#contributing) · [文档导航](docs/README.md) · [已有问题](https://github.com/huajiexiewenfeng/codex-team-runtime/issues)

## 反馈问题

这个仓库公开可见。优先用[离线演示](README.md#离线体验)或最小的虚构团队复现，先确认是否已有同类问题。请说明以下信息。

- 分支或版本、操作系统、Node.js 版本。涉及安装或 MCP 时，附 Python 版本。
- 最少复现步骤、预期结果、实际结果。指出问题发生在组队、分派、提交、验收还是恢复阶段。
- 如果涉及工作台，注明是内置样本还是自己的配置。说明缺的是整个团队、单条任务还是一项指标。

**请勿公开访问令牌、工作台完整网址、真实会话内容、成员标识、Registry、团队状态文件或使用量日志。** 截图请遮挡本机路径、账号和项目资料。敏感材料无需上传。

## 提交修改

从目标分支创建独立工作分支。一个改动解决一个问题。修复时尽量提供改前失败、改后通过的最小用例。说明验证过的系统、仍未覆盖的场景，以及对旧状态和已有团队的影响。

| 修改范围 | 可先运行的检查 |
| --- | --- |
| 工作台 | `node --test test/team-workbench-server.test.mjs`，再按[体验步骤](README.md#离线体验)打开任务明细 |
| 会话投递 | 下面的 Node.js 与 Python 测试，对应[仓库检查流程](.github/workflows/thread-message-policy.yml) |
| 文档和示例 | 在干净的检出目录核对命令、相对链接、图片和跨页标题。涉及安装先检查 `python3 scripts/install-local.py --help` |

使用 Node.js 22+ 和 Python 3.11+。以下命令在仓库根目录运行，Windows 可用指向同一版本的 `python`。

```sh
python3 test/thread_message_install.py
node --test test/thread-message-policy.test.mjs test/worker-structured.test.mjs
node --test test/manager-shell-compat.test.mjs test/submission-notice.test.mjs
```

请用临时目录和合成数据测试，避免向真实会话发送消息或改写在用配置。提交前用 `git diff --cached` 确认没有夹带运行数据或无关文件。

## Contributing

[Search existing issues](https://github.com/huajiexiewenfeng/codex-team-runtime/issues) before reporting a bug. Include the revision, OS, runtime versions, steps, expected and actual results. A reproducer using the [offline demo](docs/README.en.md#offline-demo) is ideal.

This is a public repository. Keep credentials, full workbench URLs, real identifiers, messages, registries, team state, and usage logs out of issues and commits. Redact screenshots and use fictional data.

Work on a branch based on the intended target. Keep the change focused. Describe how to reproduce the problem, the checks you ran, remaining gaps, and any effect on existing teams or stored state. For workbench changes run `node --test test/team-workbench-server.test.mjs`. The commands above cover the thread message policy. Review `git diff --cached` before committing.

[MIT license](LICENSE)
