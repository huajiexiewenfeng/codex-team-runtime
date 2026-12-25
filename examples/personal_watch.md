# 在 Codex 前台查看视频交付概况

Manager 在当前授权的 Codex 终端设置 ROOT 为已安装 C 的私有内盘目录，ORG 为现有独立个人组织的私有内盘目录。两者为相互分开的规范绝对路径，所在目录可信，均已由本人核实。使用与 C、bin/wiki 安装时一致的源码，在 source 根执行。

```sh
/usr/bin/python3 -IBS scripts/install_watch.py --root "$ROOT" --org "$ORG"
"$ROOT/watch" run
```

安装仅新增 watch，已有同名项拒绝。安装不会启动进程。第二行按需执行，仅限安装时的 Codex 会话。首次立即刷新，随后每次完成后睡眠 300 秒。前台保持打开，首次及错误或计数变化时输出一行。用 Ctrl-C 停止，等待退出后同一会话重新执行第二行即可。无登录项、不唤醒机器。单实例锁随退出释放，处理进度沿用 C 私有索引。若仅需按次查询，省略第二行。

## 可交给 CEO 和独立 Liaison 的接入说明

Manager 把以下命令的 ROOT 换为核定内盘目录，角色仅在与视频接收有关的工作中自行调用。使用原绑定的 Codex 会话，保留原生 CODEX_THREAD_ID，不手填身份。

```sh
"$ROOT/watch" status
"$ROOT/watch" refresh
```

status 只看上次记录。需要最新概况时直接执行 refresh，观察进程未运行时也可用。两者均先调用原 bin/wiki 的 status 操作，身份不符即停。成功退出 0。pending 表示累计待验数，unresolved 表示最近成功扫描时未解析数，lastSuccess 是最近一次成功检查的 UTC 时刻。计数不能表明质量、审批或发布情况。任何问题均由人决定后续，不自动派单或标记。

退出 2 或 ok 为 false 时，缓存不可当成新结果。not_scanned 为尚无观察，source_unavailable 表示来源打不开或读取失败，invalid_or_changed 表示结构、绑定或读时稳定性检查失败。rejected_or_busy 可能是 C 正在处理，denied_busy_or_invalid 表示身份、实例锁、安装完整性或执行异常。来源不可用时，运行中的观察器仍只按原周期尝试同一入口，不改权限或另找来源。

只调用固定的 shadow once/status，沿用 C 的普通读取权限。输出不带短码或处理历史。信任当前用户、Codex 环境、已核实的本地程序和私有目录，不能防同账户篡改或伪造环境。部署前由 Manager 确认内盘位置。程序绑定安装路径、C 配置、C 与 Wiki 入口摘要。更换版本、配置或需要另一个 Manager 会话接管时，先停旧进程，核实后只移除本次新增的 ROOT/watch，再在新会话重装。勿改原索引或登录项。
