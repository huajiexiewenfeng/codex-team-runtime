# 个人版单组升级

仅可信 Mac 本地维护者使用。BASE 与 ORG 取独立核准的绝对实路径，私有目录 0700、程序 0700、模块与数据 0600，拒绝链接。先核对工具和源清单。每批限一个 group，hub 同时覆盖 organization-cycle 的 cycle、personal_learning.py 和 ORG/bin/explore，daily 仅 ceo-daily/learn，wiki 仅 l6-personal-mac/source/python/src/codex_team_context/local_wiki.py。不得将此工具用于其他文件。hub 还核实宿主提供的 CODEX_THREAD_ID 与原 owner，不能自行设置或改绑。

在已验收的源码根执行，路径含空格也需保留引号。

```sh
ship() { /usr/bin/python3 -IBS scripts/promote_personal.py --base "$BASE" --org "$ORG" --group "$GROUP" "$@"; }
GROUP=hub
ship
```

默认只核对。old 输出 files 中每件安装字节的旧、新 SHA-256 和 approval。Manager 独立核对版本、私有目标、完整差异与回归，保存清单，将核准清单的 approval 原值填为 SHA。它是路径、分组和清单的摘要，不认证操作者，不可直接把预检输出管道送进写入口。新旧正文均有固定指纹，Explore 按原安装器的七个 pin 和原绝对路径精确渲染。后续同范围升级仍需独立审查新旧摘要并更新固定值，不能通过调用参数换载荷。

仅在 Manager 确认无在途、已阻止新进程启动和并发修改的维护窗口中使用写命令。工具本身不启停任何服务。协作锁覆盖 BASE 及对应的 ORG/data 和 hub、学习目录或工作台 personal-local 目录及已有 .resident.lock。它们不阻止程序先加载旧代码再等待锁。忙或 pending 时停止，未结 ticket 也须原负责人核实，不清记录。无法确保静默就不切换。

```sh
ship apply --approved "$SHA" --quiescent
ship verify --approved "$SHA"
```

apply 先在 BASE/.promote-加完整摘要的目录留存 0600 原件，再逐文件同目录原子替换。核对字节、语法、权限、绑定及备份，投后异常或部分失败尝试恢复本次操作前的精确字节和模式。verify 为独立只读复查，失败由 Manager 先隔离并核实，不自动重试。需要退回时在相同维护条件下执行

```sh
ship rollback --approved "$SHA" --quiescent
ship
```

预期 old。若进程被强杀，先用默认命令确认 old、new、mixed 或拒绝。仅 new 或已知两版的 mixed 可凭原 approval 和无损备份退回。restored_preoperation 表示恢复至本次操作前，可能仍是混版。recovery_required、未知漂移或备份损坏都应停用该组并交原负责人核查，不能手改摘要或覆盖未知字节。保留原候选源码用于回退。单文件替换不提供跨文件事务，不防同账号恶意写入、断电或绕过协作锁的进程。不写配置、状态、用户资料或服务，未做在线行为测量。
