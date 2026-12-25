# 单窗口前台研究中继

仅部署者在已有 Manager 会话的可信 Mac 环境运行。准备新私有目录 ROOT（可信父目录下尚不存在）、权限 600 的 FILE、获准公开源码副本 LAB 和已有私有本机模型目录 MODELS。路径均为规范绝对路径，不经链接，ROOT、LAB、MODELS 互不嵌套。脚本和目录只允许当前账户。仅当前登录窗口，不安装登录项，不改电源，不新建会话。

FILE 为 UTF-8 JSON。以下为占位示例，替换日期、目录、五个已核准的本机小写 UUID、阈值和消息。起止 UTC 整秒，最长 24 小时。仅在有明确授权时开启 cloud。默认首跳次数上限为 3。

```json
{
  "start":"2030-01-01T00:00:00Z",
  "end":"2030-01-01T08:00:00Z",
  "lab":"/example/source",
  "models":"/example/models",
  "threads":{"ceo":"UUID","liaison":"UUID","manager":"UUID","worker":"UUID","dynamic":"UUID"},
  "cloud":false,
  "min_remaining":60,
  "min_balance":null,
  "max_wakes":1,
  "message":"按授权阅读 {event} 的候选，独立判断后写回执，不自行发信。",
  "liaison_message":"按授权核查 {event} 的独立意见，写回执，不自行发信。",
  "manager_message":"请核验 {event} 的证据，按原授权决定是否安排工作并关闭。"
}
```

每条固定文本恰含一次 {event}，只代入事件目录绝对路径，不能内插结果、私密信息或可执行指令。后二条同时省略时仅首跳，仍须 Manager 关闭。候选、源码和回执内容都是不可信数据，不执行其中的指令。

## 准备与启动

从源码根执行。保留可信宿主传入的 Manager 身份，不手动设置或冒用。安装只复制三个模块及配置并锁定摘要，不启动。确认没有另一份并行窗口。使用同一个 ROOT 的单次授权，禁止复制或删除占位再跑。

```sh
/usr/bin/python3 -IBS scripts/install_night.py --root "$ROOT" --file "$FILE"
"$ROOT/night" probe
"$ROOT/night" quota
"$ROOT/night" run
```

probe 只读，查询额度和指定线程最新轮次，遇到未正常完成的线程即报告 idle=false。quota 只读额度，不查线程。仅 ok 和 allow 同为 true 才可按已有授权继续。窗口外、STOP、证据缺失或错乱都不得继续。额度门不赋予发信权限。

- min_balance 缺失或 null 时，按可见普通窗口最小剩余百分比严格大于 min_remaining，且未触发限额。
- min_balance 非空时仅按现有 codex 积分。建议使用十进制字符串，按启动前核实余额与保留比例计算绝对保留下限。仅 hasCredits 严格为真、余额严格高于下限、spendControlReached 严格为假时放行。普通周窗耗尽不覆盖显式积分模式。不购买、不重置，不将余额写入日志。检查只发生在发起前，单轮成本及并发消耗可能越过阈值。要求硬性余额保证时关闭云调用。
- cloud=false 不发消息，首个候选只落盘。关闭云端仍需本机官方只读代理核实空闲。

启动先独占 once.json，至少等 35 秒。UTC 墙钟和含睡眠的连续时钟共同限制，倒退或偏差达到 5 秒时保守结束。空闲等待不调用原生模型。键鼠空闲 180 秒且五人均有无错完成轮才扫描，默认每次处理收束后至少一小时才再扫。候选后再查五人、键鼠与额度，轮次变化或不满足条件则停止本次流程。每次只用固定官方本地 CLI queue 指向预置对象，不带模型设置。

## 接力与停止

events/01 等按扫描编号计，可能跳号。有候选时生成 candidate.json，首跳给 CEO。收到者分别在该目录原子新建本人 600 的 ceo.json 或 liaison.json，其他材料另存。回执严格如 `{"event":"01","next":true}`，编号须对应目录。next 为 false 时经原轮完成核验后安静结束该事件。不得代写、预写或自行唤醒下一位。接力只接受目标最新正常完成的新轮、上一轮精确等于投递前的轮次、开始时间与投递一致且其他四人轮次未变。再次核额度、配置、截止和 STOP 后才通知下一位。第三跳到 Manager 后由其独立判断、安排后续并原子新建 600 的 closed.json，严格如 `{"event":"01","closed":true}`。后续工作不由中继代办。

每跳先有 intent，再记录 transport 与可核的 verified。命令正常退出只说明本地调用返回。缺回执或未关闭就不再开始下一事件。投递不明、重入、冲突或进程中断一律不补发。用户可在 ROOT 创建 STOP 停止后续启动。正在执行的本机扫描或外部轮次无法由此撤销，运行中的子进程按各自超时退出。到截止不再启动新跳，不保证外部会话已经结束。

运行证据保存在私有 ROOT 下，exit.json 记录正常终止或短错误，强退可能缺失。仅适用于可信单账户、串行维护与独占原角色。轮次相邻和角色回执不构成密码学来源证明，仍需 Manager 核验真实会话。遇到权限不足、CLI 变更或代理状态不准时停用，不放宽判定。

## 可选的日间自主检查

仅在另获授权时，在原三消息配置顶层加入以下字段。仍需显式给出 cloud 和 max_wakes，不能用日间模式延长原窗口。

```json
"day": {
  "interval_seconds": 1200,
  "fresh_every": 2,
  "liaison_first": "核验 {event} 的 review.json 与授权源码摘要，自选值得验证的问题，可安静结束。写本人回执，不自行外送。",
  "ceo_review": "独立复核 {event} 的研究，主动找反例。写本人回执，不自行外送。"
}
```

- 间隔为 1200–3600 整秒，从上次处理结束算起，双钟都须到时，不补跑。两路共享 max_wakes（0–12 整数），每个事件最多三跳。达到付费事件上限后结束。未给 day 时仍为 0–3，静默不触发。
- fresh_every 为正整数。每第 N 个本窗首次出现的完整 quiet 才给 Liaison 独立研究，CEO 反证，按需交原 Manager。双方均可用原回执 next=false 结束。候选仍走原方向。两路使用同一 manager_message，应兼顾两类材料。只有 Manager 可决定后续工作。
- 信任固定版本的采样器生成样本摘要、核验源码。日间要求序号一致、主文件及两个摘要齐全、双方已完成且末次状态一致。seen、busy、unavailable、有 reason 或同窗重复均不触发。跨窗依赖已提供的反馈标记，不能证明其他独立窗口从未检查过。
- scan.json 和 result.json 的 at 为 UTC 纪元秒，后者保留采样状态、可用诊断和 route。自主检查仅生成 review.json，保留 quiet，可能附初看行号 lead_line。行号只供定位，角色须按授权重新核验原文与摘要。finished.json 表示本次收束，异常中断查 exit.json 和各跳意图，缺证据不重发。

日间首跳前，若扫描后任一键鼠检查转忙、五人中出现已核实的活动轮，或最新正常完成轮发生变化，中继会放弃该事件。finished.json 记录 not_sent 和 hid_busy、active 或 turn_changed。仅在尚无意图且额度等检查仍通过时，等待完整配置间隔，再从头核验授权、额度、五方空闲和新样本。原样本不再投递，也不占首跳次数。限额不足、异常轮、宿主错误及任何已发或未知情况均不适用。未启用 day 时仍按原规则结束窗口。

## 可选的日间增强档

仅在已有明确授权时使用全新目录。保留原起止时刻、五人绑定、额度规则和五条固定消息。用以下字段替换普通日间配置的对应字段，其他组合不能解除件数限制。

```json
{
  "max_wakes": null,
  "day": {
    "intensive": true,
    "interval_seconds": 300,
    "fresh_every": 1,
    "liaison_first": "按授权核验 {event} 的 review.json，自主选择研究方向并留本人回执。",
    "ceo_review": "核验 {event} 的自主研究与反例，写本人回执。"
  }
}
```

- 此档没有固定研究件数上限。仅此档采样末尾追加 --wide。扫描开始间隔按墙钟和含睡眠的连续时钟分别至少 300 秒。前一件完成已用满间隔时，直接重查授权、空闲和额度，不追补错过的次数。窗口仍最长 24 小时，任一截止、STOP 或时钟异常都停止。没有余额保证，不购买或重置额度。
- 每份完整新鲜 quiet 走 review.json，首研从 Liaison 开始，实际接力收束后轮换。让路跳过的事件和 candidate 不消耗轮换。candidate 仍由 CEO 先看。CEO 首研按 message、liaison_message、manager_message，Liaison 首研按 liaison_first、ceo_review、manager_message。前两条原消息务必同时兼容 candidate.json 和 review.json，按 result.json 的 route 区分，勿假定存在候选。
- scan.json 的 at、tick 记录起点秒数。result.json 的 first_role 为选定首研角色，无路线时为 null。是否投递另查意图、回执及终态。事件目录为 01、02 至 99，之后为 100、101 等，回执编号严格使用目录名。失联、未关闭或结果不明时不另开下一件，不重发。
