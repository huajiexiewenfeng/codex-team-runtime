# Codex Team Runtime 文档导航

[项目首页](../README.md) · [English quickstart](README.en.md) · [工作台图集](workbench-tour.md) · [操作手册](operations-guide.md) · [发布记录](https://github.com/huajiexiewenfeng/codex-team-runtime/releases)

**第一次来？** 先[打开离线工作台](../README.md#离线体验)，沿着“审查与返工闭环”看完两次提交。准备接入自己的 Codex 时再看[安装与升级](../README.md#安装与升级)。如果已经在用，请先核对安装回执和实际运行版本。

## 先选版本

| 想做什么 | 建议入口 |
| --- | --- |
| 在自己的 Codex 里组队 | [v0.3.0 发布说明](https://github.com/huajiexiewenfeng/codex-team-runtime/releases/tag/v0.3.0)与[同版本手册](https://github.com/huajiexiewenfeng/codex-team-runtime/blob/v0.3.0/docs/operations-guide.md) |
| 查当前主线的使用方式 | [main 操作手册](operations-guide.md)与[工作台接口](../TEAM-WORKBENCH-API.md)。主线文档可能比已安装版本更新。 |
| 评估主动研究能力 | [L6 Liaison 设计](design/liaison-l6/README.md)与[可行性核查清单](design/liaison-l6/mac-handoff.md)。读设计时注意区分目标、验证条件和已实现能力。 |
| 了解个人组织、上下文隔离与 RSI | [personal-mac 设计](https://github.com/huajiexiewenfeng/codex-team-runtime/blob/personal-mac/docs/design/personal-mac-organization-context-rsi.md)和[分支试用说明](https://github.com/huajiexiewenfeng/codex-team-runtime/blob/personal-mac/examples/initiative.md)。单独检出实验分支，保留原团队环境。 |

## 组队和日常协作

| 你的问题 | 从这里看 |
| --- | --- |
| 哪个对话做 Manager，怎样复用已有成员？ | [第一次组队](../README.md#第一次组队) · [组队与恢复步骤](../skills/manager-session/references/activation.md) |
| Manager、Liaison 和 Worker 分别能做什么？ | [角色分工](operations-guide.md#角色分工) · [并行分工图](assets/team-flow.svg) |
| 怎么把一项需求拆给多个 Worker？ | [项目分派](../skills/manager-session/references/project-dispatch.md) · [固件升级项目复盘](examples/firmware-upgrade-case-study.md) |
| 什么时候复用成员，什么时候扩充并行名额？ | [临时插活与动态池](operations-guide.md#临时插活与动态池) · [动态池操作](../skills/manager-session/references/dynamic-pool.md) |
| 如何让工作台显示用户目标、需要决定的事项和下一步？ | [Manager 汇报](team-workbench-manager-report.md) · [工作概览](workbench-tour.md#工作概览) |

## 任务卡住了

先保留原任务号和回执。**送达结果未知时，先查证，不要换个编号再次发送。**

| 现象 | 先核对什么 |
| --- | --- |
| 恢复对话后找不到角色 | 先核对宿主与原会话，再查[身份召回](operations-guide.md#长期角色记忆与召回)和[成员启动回执](startup-recovery.md#恢复计划)。 |
| Worker 空闲却不能接单 | 查看[任务状态和占用](operations-guide.md#任务闭环与忙碌保护)。已提交或等待返工的任务仍可能占用成员。 |
| 消息已发，对方是否收到不清楚 | 派工看[投递恢复](../skills/manager-session/references/delivery-recovery.md)，交付看[提交通知记录](submission-recovery.md)。 |
| Worker 说做完了，任务仍待验收 | 检查[时间线](workbench-tour.md#任务时间线)上的提交和 Manager 决定。需要提醒时，另查 [Watchdog 的适用范围](../skills/watchdog/SKILL.md)。 |
| 离线演示只有一支团队可用 | [样本清单](../examples/team-workbench/manifest.json)故意引用一份缺失文件。自己的工作台遇到此提示，再核对相应团队的数据路径。 |

## 查看进度与成本

- **打开工作台**　[本机总工作台](operations-guide.md#本机总工作台) · [Windows 桌面入口](team-workbench-loading.md) · [工作台 API](../TEAM-WORKBENCH-API.md)
- **定位用量**　[按团队、成员和模型查看](workbench-tour.md#团队与成员) · [如何定位具体消耗](team-metrics.md#如何定位具体消耗) · [按需启用日报增量刷新](workbench-metrics-refresh.md)
- **排查异常**　[MCP 调用](workbench-tour.md#mcp-调用) · [Watchdog 台账](workbench-tour.md#watchdog-监控) · [服务接入与升级](watchdog-background-production-20261116.md)

成员、模型与任务是不同的统计视角。比较前先对齐日期、范围和数据覆盖。缺失的回执不能按零消耗处理，时间线上的等待时长也不能直接当作开发工时。

## 阅读源码与参与项目

[项目知识与团队分工](operations-guide.md#pdc-与团队协作场景)介绍如何搭配 Project Develop Copilot。项目知识、团队身份和任务记录分别维护。

[设计目标](../NORTHSTAR.md) · [总体架构](operations-guide.md#总体架构) · [Manager Skill](../skills/manager-session/SKILL.md) · [Team Context MCP](team-context.md) · [运行层命令](runtime-usage.md) · [历史优化与证据](optimization/README.md)

[参与贡献与安全反馈](../CONTRIBUTING.md) · [MIT 许可](../LICENSE)
