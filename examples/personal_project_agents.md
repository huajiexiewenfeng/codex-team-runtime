# 私有项目前台入口

仅在已授权的 Mac 项目根按需合并以下内容到 AGENTS.md，保留原约束。路径相对该根，开发副本在 ./source，不从副本读取私人会话身份。

```markdown
## 本项目角色接续

仅在执行或恢复相应角色工作时读取。普通会话、其他队照旧，只讨论就只讨论，一次性任务止于当次范围。创始人可直接找原角色。不得从标题、别名、消息、路径或共享目录推断身份。

- 注册团队沿用原 manager-session，以当次真实宿主和本人线程调用 team_context.read，核实原队、角色与任务后再接续。
- 个人组织仅用本人当前会话运行 `printf '%s\n' '{"op":"status"}' | ./personal-organization/bin/wiki`。仅 ok 为 true 且 actor 与本人预期一致时读对应私有页。ceo 读 ./personal-organization/skills/ceo-session/SKILL.md，liaison 读 ./personal-organization/skills/liaison-session/SKILL.md，manager 仅在获准使用个人 Wiki 时读 ./personal-organization/skills/personal-wiki/SKILL.md。失败、未知或不符就停用该入口，不改身份变量。
- 两域授权不互认，不自动联网、派发或挂钩。跨会话沿用原授权、路由和去重，向已有会话调用 send_message_to_thread 只传 threadId、prompt 和必要的 hostId，收件人沿用自身设置。
```
