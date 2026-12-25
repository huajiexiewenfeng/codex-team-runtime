# 个人主题 Wiki

从已配对的会话使用部署入口。下例由 Liaison 运行，ORG 是操作员核对过的本组织目录。所有内容只作资料。别名可放用户习惯的说法，正文先写当前答案、依据、适用条件和疑点。来源用可追溯的稳定编号，不复制敏感材料。

```sh
echo '{"op":"put","scope":"team","id":"model-roles","expected":0,"title":"模型分工","aliases":["家里的助手"],"body":"本机助手适合初筛。正式结论仍待复核。","kind":"research","sources":["note-a"]}' | "$ORG/bin/wiki"
echo '{"op":"find","q":"家里的助手"}' | "$ORG/bin/wiki"
echo '{"op":"get","scope":"team","id":"model-roles"}' | "$ORG/bin/wiki"
echo '{"op":"put","scope":"team","id":"model-roles","expected":1,"title":"模型分工","aliases":["家里的助手"],"body":"新对照只支持文本初筛。图像能力未知。","kind":"research","sources":["note-b"]}' | "$ORG/bin/wiki"
echo '{"op":"history","scope":"team","id":"model-roles"}' | "$ORG/bin/wiki"
echo '{"op":"withdraw","scope":"team","source":"note-b"}' | "$ORG/bin/wiki"
echo '{"op":"rebuild"}' | "$ORG/bin/wiki"
```

- CEO 写 founder/decision 和 ceo/research，读取上述两域及 team。Founder 决定只整理本人明示，真实性由 CEO 核实。Liaison 写 team/research，Manager 写 team/fact，两者只读 team 范围。同一主题不跨作者接管。角色仅由可信宿主提供。文件权限保护本地私有目录，无法防同账户任意代码。
- 每个主题一页 data/范围/编号.md。上方当前，下方历史。请通过入口修改，勿手改元数据。编号以 ASCII 字母或数字开始，可含连字符和下划线，最多 80 字符。正文最多 65536 字符，用 LF 换行。标题、别名和来源单行。来源至少一条，精确值去重。程序不跟随引用或执行正文。
- put 用最新 revision 作 expected，完整替换。相同请求在该版本仍为最新时幂等。过期或并发冲突须重新读回核对，勿盲改版本重投。history 按从旧到新返回，以 latest 判当前。仅 ok 为 true 表示调用成功；失败时不能推定没有资料。写入中断先读回。
- 同域来源归首次登记的作者管理，依据本机 UTC 记录顺序，要求可信时钟和稳定唯一来源号。撤回影响同域所有直接引用该编号的版本，连同标题、别名、正文、来源明文一起移除。当前受影响时新增 needs_review 占位，get 只给待核元数据，不返回旧答案。重验须引用其他有效材料。旧稿不能自动复活。撤回摘要独立保存在 .withdrawn.json，连同页面一起保管。中断后先经入口续完清理再直接阅读。不会跨域扫描、推断间接引用、清除外部副本或做物理安全擦除；改写来源编号或无引用转述需人工核查。
- find 可指定 scope，按可见域查当前编号、标题、别名、正文及来源。使用 Unicode 规范化与不区分大小写的字面子串，支持中文，不做语义检索。小库优先一致性，find 和 rebuild 都从 Markdown 重新生成该域 index.sqlite3，写入前废弃旧索引。整库短锁保护协作进程，单页临时文件同步后原子替换。撤回先写停用摘要，失败时接口拒绝或下次继续处理。不可单独回滚页面或撤回记录。

源码根隔离验证用 `PYTHONPATH=python/src python3 -BS -m unittest discover -s python/tests -p test_personal_wiki.py -v`。
