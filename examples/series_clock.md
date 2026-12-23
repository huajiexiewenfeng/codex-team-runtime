# Mac 实验域的双时钟保护

仅可信 Manager 建立全新私有目录时，在原 init JSON 中显式加 `"clockPolicy":"mac-continuous-v1"`。使用原入口和绝对规范路径，父目录须私有，目标目录必须不存在。以下为合成示例，在 source 下执行。

```sh
umask 077
base=$(mktemp -d /private/tmp/series-clock.XXXXXXXX)
end=$(($(date +%s)+300))
CODEX_THREAD_ID=manager /usr/bin/python3 -IB examples/series_wake.py init "$base/domain" <<JSON
{"team":"demo","epoch":1,"goal":"demo","revision":1,"binding":1,"manager":"manager","liaison":"liaison","approval":"demo-only","expires":$end,"clockPolicy":"mac-continuous-v1"}
JSON
```

沿用 stage、send、bind、claim、submit、freeze 及原号对账操作。新进程直接使用原目录，勿重新 init。每次仍查本地角色、原许可、PAUSED、REVOKED 与墙钟期限。只有同一开机期、有效期内的 prepared 首次 send 可取得一次资格。提交后即使返回前中断也保留 uncertain，只允许凭原始证据核对。宿主必须自行核对原生身份、批准和真实轮次，并在外部动作前检查时效。禁止缓存发送资格跨暂停复用。模块无外发能力，无法原子覆盖宿主离开函数后的停顿。

新域在同一 SQLite 事务中保存 kern.bootsessionuuid、墙钟、含睡眠的 mach_continuous_time 和按 timebase 换算的纳秒截止。取墙钟前后夹测连续时间，采样跨度上限 50 ms。用较早读数加墙钟剩余额度确定截止，较晚读数判过期。任一截止达到即拒绝。两种累计时长相差超过 250 ms、低于上次成功事务记录、开机变化或证据异常均拒绝。时钟调整可能导致保守拒绝。原许可摘要在时钟记录中，记录摘要进入 authority 和事件 scope，最近读数另附绑定 scope 的校验和。校验和用于发现损坏，同用户恶意改库或整库回滚不在保护范围。仅支持 Mac 原生时钟，不回退。旧域无 clock 表，沿用原摘要，禁止原地切换。
