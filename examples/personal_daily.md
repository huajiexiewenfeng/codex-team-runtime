# CEO 日常查证

先准备现有个人组织和独立学习目录。由操作员在源码根首次执行，所有路径均为规范绝对路径。目录本人 0700，文件 0600，可执行 0700，不接受链接。ORG 和 LEARN 不得嵌套。LEARN 已有 inbox 和 notes。

```sh
/usr/bin/python3 -IBS scripts/install_daily.py --org "$ORG" --learn "$LEARN" \
  --file "$PRIVATE_NOTE" --topics "$FOUNDER_DIR" --topics "$CEO_DIR"
```

两个附加选项均可省略。--file 可重复，只允许 ORG/local-only 下经批准的当前普通 Markdown（不含旧稿）。--topics 指该树内现行主题目录，末段 founder 或 ceo，每域最多一个，格式同 personal_wiki。按主题目录授权意味着后续新增主题也可见。不要将存档、密钥、其他角色资料或不允许进入当前 CEO 会话的内容放入这些位置。运行前核准授权，不自动上传。

安装写 bin/daily、daily.json，备份组织内 CEO Skill 为同目录 SKILL.before-daily.md，再原子替换该 Skill。各文件单独提交，重复安装拒绝。中断时检查上述文件，禁止盲目重装。暂停使用可由操作员将 bin/daily 移出 bin 并按备份还原 Skill。学习进程另行停用。

仅已绑定 CEO 从标准输入调用，每次都会经原 bin/wiki 核对身份。

```sh
echo '{"op":"brief"}' | "$ORG/bin/daily"
echo '{"op":"query","q":"家里助手","limit":6}' | "$ORG/bin/daily"
echo '{"op":"offer","id":"cost-review","text":"比较两种复核方式各自新增的证据。"}' | "$ORG/bin/daily"
echo '{"op":"remove","id":"cost-review","expected":"替换为原返回的完整摘要"}' | "$ORG/bin/daily"
```

正式当前页优先，同域同编号遮挡本地副本，待核页绝不回退。按可见范围检索中文子串、标题、别名、来源和正文，多个空白分隔词须同时命中。无词 brief 按类别预留位置。总命中数 total，默认最多 8 条，可指定 1 至 12 条，片段最多 320 字，输出最多 64 KiB。正式与副本用记录日期，普通文件用修改时间，待核反思用生成时间。ok:false 表示不可核，不能当作零命中。引用片段不是全文，需另查正式页。

offer 正文完整 UTF-8 最多 16000 字节。id 用小写英数开头，其后可含下划线和连字符，共 1 至 64 位。更新须带 expected 为现有摘要，同内容可重试。remove 删除匹配原件和现有同号反思。仅显示与当前原件摘要相符的本地反思，不自动采信或写回决定。来源删除或变更后迟到结果被过滤，同号同内容重新加入时无法区分等值旧结果，建议新编号。不能撤回已经展示的资料。普通独立文件及学习条目无正式来源关联，撤回时须同步移除独立副本。

适用可信本机小库，每次扫描现行资料。无模型调用、常驻或派发。同账户任意程序、冒用环境、恶意并发替换、手工回滚不在防护范围。宿主须核实原生身份与授权，私有资料和配置变更须串行。合成测试用 /usr/bin/python3 -IBS python/tests/test_personal_daily.py -v。

## 可选的空闲学习同步

默认关闭，已有配置无需迁移。以下是首次安装的另一种选择，不要与上方命令重复安装。先按 personal_learning.md 准备独立 LEARN。仅在创始人允许将本组织 Founder、CEO 当前结构页及指定 topics 的片段留存到本机学习目录时启用。两类目录不得混入凭据、对话日志或未获准材料。

```sh
/usr/bin/python3 -IBS scripts/install_daily.py --org "$ORG" --learn "$LEARN" --auto-sync
```

需要时在同一命令末尾加原有 --topics 和 --file 参数。仅授权 CEO 会话执行以下命令，禁止手填线程身份。

```sh
echo '{"op":"brief"}' | "$ORG/bin/daily"
echo '{"op":"query","q":"待查主题"}' | "$ORG/bin/daily"
```

仅无关键词 brief 同步，不随 query 写入。无后台轮询，不启动模型。每份输入使用 auto- 加域与编号的稳定摘要，附来源类别、版本指纹、自主研究问题及正文开头至多 4096 个 UTF-8 字节。标题、路径、别名、引用字段及普通 --file 不自动复制。正文里的个人信息不会自动脱敏。历史提取只取批准的结构页当前版。已同步的正式编号即使删除也继续遮挡同编号旧副本。同步记录 daily-owned.json 只留托管摘要、文件身份及正式编号摘要，禁止手动改动。启用时 auto- 前缀保留，原未知同名项不会接管。

sync 为 synced 表示此次成功，pending 表示学习器占锁，failed 表示未完全同步。ok 只表示检索成功。invalid_topics 表示有结构页不可核，learning_unavailable 表示学习目录不可用。遇到异常先查正式 Wiki，不把结果缺席等同于没有旧决定。损坏的反思单独跳过。每次检索按当前页、托管记录、原件摘要和可用的 generation 重核反思，旧版无 generation 时仅按已有证据核对。遇到冲突、损坏或非托管文件不强删。

撤回或更正后立即执行无词 brief。离线、故障、持锁时内盘原件和反思可能留到下一次成功同步，之前学习器仍可能处理旧副本。紧急撤销请先停用学习器并核查副本。单文件原子写，跨目录无事务，崩溃留下的不明项需操作员核实。仅适用可信本机小库，不代管手动 offer、备份或其他历史副本。

## 可选的前台视频概况

仅在已批准的同一组织和观察器之间连接。无配置时保持原状。只需一次操作，先暂停本组织 daily 操作，确认可信私有目录、源版本和安装记录。现有 D 直接使用以下命令，不重跑 install_daily。首次部署则先按上文安装 daily，再连接。WATCH 是已安装的 E 可执行文件的规范绝对路径，WATCH_SHA256 是安装者独立核准的完整可执行文件摘要，包含该部署特有的头部。不要直接把未核实的现场值作为批准依据。

```sh
/usr/bin/python3 -IBS scripts/connect_daily.py --org "$ORG" --watch "$WATCH" --sha256 "$WATCH_SHA256"
```

连接器核对 E 程序、组织、观察器与 Wiki 的固定摘要及 D 版本。已安装的原 D 将先备份 bin/daily 和 CEO Skill 到 ORG/before-video 的 daily 和 SKILL.md，再逐件原子替换。若已是新版则无需替换。最后新建 ORG/daily-video.json，内含路径和摘要。冲突即停，检查备份与现场，不盲目重装。它不启动刷新、不改观察器、绑定、daily.json 或学习资料。仅支持可信同账户环境，禁止并发替换文件或手工改连接配置。

由原绑定 CEO 在获准的前台执行，不手填身份。

```sh
echo '{"op":"brief"}' | "$ORG/bin/daily"
```

只有无关键词 brief 追加 video。退出组织数据锁后仅调用一次固定 watch refresh，子进程仅传当前线程身份，等待上限 4 秒。无须观察循环驻留，不改变系统权限。超时终止本次调用进程组，不能推断观察器是否已更新索引。失败时 video.ok 为 false，数量为 null，lastSuccess 即使存在也只代表上次成功时间。若身份或记忆查询失败，整个入口按原规则拒绝。概况不证明实际视听、盲判、脱敏或交付验收。

停用时由授权部署者核实并移走本组织 daily-video.json 至受保护的未占用位置，下次 brief 即不刷新。若需恢复原 D，先停用并确认无调用，再核对 before-video 中原备份，分别原子恢复 bin/daily（700）和 skills/ceo-session/SKILL.md（600）。不要恢复更早的 SKILL.before-daily.md。

## 片段与学习覆盖

partial 为 true 时，显示片段与当前正文不完全一致。即使正文很短，命中位置之前的限定条件也可能未显示。涉及判断时按原权限核对当前页，不据片段推断全文。

已启用自动同步的无词 brief 额外返回 learning_coverage。full 和 excerpt 分别统计本次获准结构主题的全文包与节选包，按实际同步包去掉自身前缀后与正文的 UTF-8 字节比较。每组 total 为包数，first_quiet 为有正常首步结束记录且无笔记的已确认数，candidate 为有匹配待核笔记的数量，unknown 为其余证据不足的数量。首次未读、缺记录、挂起或故障不能据此断言安静。同步失败、锁忙或无法核对时整个字段为 null。仅说明传入范围及记录情况，不能证明模型理解、结论正确或人工节时。
