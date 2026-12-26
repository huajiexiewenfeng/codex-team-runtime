# 本地 CEO 与 Liaison 工作台

选择仓库外独立的私有绝对目录，以下用 WORK 表示，勿改系统 HOME。准备本地模型接口要求的 models.json。用文本编辑器写 Founder.md，说明目标、偏好和底线。把授权阅读的短交付另存为 inbox 下的 UTF-8 Markdown 文件。两个角色仅作本地分析，不发消息或执行建议。

从源码根运行。将示例路径替换为实际私有目录，首次创建空收件箱。

```sh
WORK=/absolute/private/wiki
mkdir -p "$WORK/inbox"
wiki() {
  PYTHONPATH=python/src python3 -B -m codex_team_context.local_wiki "$WORK" "$@"
}
wiki status
printf '%s\n' '现在最值得先做什么？依据是什么？' | wiki ask
wiki run
open "$WORK/CEO.md" "$WORK/Team.md"
```

- ask 从标准输入读取一个问题，先存入 inbox，再处理全部新增资料。也可直接写入新文件并执行 run。按修改时间、文件名排序。相同内容改名不重办，重复提问请写明新的条件。保留原文件，需要更正长期偏好就更新 Founder.md 后 run。
- status 只读，显示轮次、待处理数量、创始人意图变化和最近结论。首次无材料或无变化返回 idle，不加载模型。已有历史时仅修改 Founder 也会触发一轮。
- 两角色并行初看，CEO 再综合本轮 Liaison 原话。仅当 ask 的问题命中本批去重后的新增内容时，三次分析均用顶层 questionIndex 指向 inbox 中的本题（从 0 计），优先回应它。该索引不写入历史。模型只收 Founder、最近三轮双方摘要、最近一批末三条背景材料及新增内容。长期决定在 CEO.md，团队观察在 Team.md，按时间追加展示文件及内容摘要。用本地文本阅读器查看。角色建议均需自行核实。
- 私有 .wiki.json 保存每轮来源快照、结论和输入指纹，作为两页的共同依据。三者均勿手改或提交仓库。目录锁竞争返回 busy，失败返回 error，退出码均为 2。先 status 核对，确认后手动 run。落账前中断可能需要重新计算，落账后写页中断会按原记录补齐。若手改生成页，请先独立备份并移出后再运行。运行中不要修改目录。
- 仅适合可信本地小规模资料，短文本应控制在模型上下文内。模型回复只按缩进文本保存，不执行。目录锁协调本工具进程，不防同账户其他写者、恶意回滚或模型误判。没有后台监听、外发、自动重试或团队派单。

替身复核不依赖真实模型或配置。

```sh
PYTHONPATH=python/src python3 -BS -m unittest discover -s python/tests -p 'test_local_wiki.py' -v
```
