# Mac 单队视频交付观察

由 Manager 在 source 根执行。先将 STATE 设为唯一授权 state.json 的规范绝对路径，TEAM 为原 team.id，START 为含起点的 UTC 时间（如 2026-12-12T05:01:02.009Z）。选择内盘本人可信目录下的新路径，父目录已存在，和来源目录分开。不要使用链接。只在新目录生成私有副本及候选登录项，安装不加载。

```sh
ROOT="$HOME/Library/Application Support/VideoShadow"
LABEL=$(/usr/bin/python3 -IBS scripts/install_shadow.py --root "$ROOT" --state "$STATE" --team "$TEAM" --start "$START") || exit 1
echo "$LABEL"
"$ROOT/shadow" once
"$ROOT/shadow" status
"$ROOT/shadow" pending
```

先确认 once 成功。CEO 用 status 看上次成功、错误、待处理、已登记和未解析数及前 20 个短码。pending 返回完整待验摘要和匿名定位码。退出 2 时不要将缓存当作新结论。source_unavailable 表示来源无法打开或读取，包括卷未挂载或系统拒绝访问。invalid_or_changed 表示绑定、结构或读取一致性未通过。rejected_or_busy 时检查私有目录、输入与竞争。前台 once 可独立运行，不改变访问权限。

仅 Manager 完成独立盲审锁定后，向以下命令的 stdin 提供一份 JSON，形如 `{"proof":"凭据文件的完整 SHA256","videos":["已核视频的完整 SHA256"]}`，所有摘要使用 64 位小写十六进制，整包不超过 1 MiB。

```sh
"$ROOT/shadow" mark < "$BATCH"
```

同凭据同集合重放无效果，未知视频、重复成员、部分交叉和冲突均整批拒绝。登记只关联人工提供的摘要，不证明媒体、凭据内容或验收结果。保留累计发现，源中后续删除不自动删除已登记历史。

## 可选登录项

确认 LABEL 为本次安装输出，登录域和文件名均未被使用。只在本人已有 LaunchAgents 目录内执行。文件已存在、标签占用或来源不明时停止。

```sh
DOMAIN="gui/$(id -u)"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
( set -C; umask 077; test ! -L "$PLIST" && test ! -e "$PLIST" && cat "$ROOT/$LABEL.plist" > "$PLIST" ) &&
  launchctl bootstrap "$DOMAIN" "$PLIST"
```

登录后低优先级运行一次，之后约每 300 秒检查一次，休眠不唤醒。用 launchctl print "$DOMAIN/$LABEL" 核对入口及退出码，并核对 status 时间。后台若无法访问外卷，停用后保留前台 once。只对本人刚加载且已核实路径相符的项停用。

```sh
cmp "$ROOT/$LABEL.plist" "$PLIST" && launchctl bootout "$DOMAIN/$LABEL" &&
  cmp "$ROOT/$LABEL.plist" "$PLIST" && rm "$PLIST"
```

确认已卸载且无需保留索引后，可由本人移除独立 ROOT 目录。不要删除源文件。

## 可见范围

每轮只打开绑定文件，按设备、文件号、大小、修改及状态变化时间判断是否需重新解析。变化或上次失败时完整解析 JSON，只对 submit 提取必要字段，不访问素材、审批或工单详情。按常见视频后缀或 video/ 媒体类型识别，无法解析的提交或视频计入 unresolved。没有可识别类型的其他文件名按非视频处理。相同摘要跨提交去重，改版另计，起点后迟到事件仍可发现。有效性依赖来源保留事件及摘要准确性。两次观察间已消失的事件无法补回。

目录锁串行化同一副本，原子替换索引。配置、程序和本地目录须由可信用户控制，不抵御同账户恶意改写或路径竞争。仅在内盘独立使用。无模型、网络、自动验收、外发或 B 收件箱写入。
