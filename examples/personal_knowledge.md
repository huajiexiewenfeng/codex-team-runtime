# 个人组织四类 Wiki

每次由原绑定会话向同一个 `"$ORG/bin/wiki"` 输入一份 JSON。先检查 status 与本人角色。Founder 决定和 CEO 研究仅 CEO 可读写。team 允许三方读，Liaison 写研究、Manager 写事实。shared 允许三方读，均可新建 method 或 research，只有原作者能修订。限三方都可见且有依据的内部知识，不能把私人资料、未核反思或其他团队内容自动搬入。

```sh
printf '%s\n' '{"op":"status"}' | "$ORG/bin/wiki"
printf '%s\n' '{"op":"put","scope":"shared","id":"contrast","kind":"method","expected":0,"title":"对照方法","aliases":["配对比较"],"body":"两版使用同一批样本。","sources":["example:review-1"]}' | "$ORG/bin/wiki"
printf '%s\n' '{"op":"find","scope":"shared","q":"配对"}' | "$ORG/bin/wiki"
printf '%s\n' '{"op":"get","scope":"shared","id":"contrast"}' | "$ORG/bin/wiki"
```

跨域 find 和 rebuild 只查可读域。history 代替 get 查看版本。修订前读现行页，提交完整新页，expected 取上次 revision。原请求重放不追加，冲突需重新核对。withdraw 使用 scope 和 source，由该域最先引用者执行。受影响版本清除正文、标题及来源文本，当前失去依据时置 needs_review，不回退旧判断。重验须以新证据和当前修订号再提交。来源键各域独立，若同一依据在多域独立引用，需要逐域撤回。不要重用或改名恢复已撤依据。

## 显式导航

在两页都获准共享且已核实的情况下，原作者从自己的页面出发跨 team 与 shared 联结。以下假设两个端点都在第 1 版。每行单独送入 `"$ORG/bin/knowledge"`，该入口通过原 wiki status 确认身份。

```json
{"op":"link","scope":"shared","id":"contrast","revision":1,"target":{"scope":"team","id":"check","revision":1}}
{"op":"links","scope":"team","id":"check"}
{"op":"unlink","scope":"shared","id":"contrast","revision":1,"target":{"scope":"team","id":"check","revision":1}}
```

links 在任一现行端点查询，返回 source 和 target 的域、编号和版本。再用 wiki get 核对返回版本仍一致。只导航，不复制页面，不授予来源或读写权。端点修订或撤回后原联结不再显示，失效页本身拒绝查询。解除后相同有向版本对不能复活，重新核实且已有新版本才能重新联结。联结登记仅留版本定位和开关，使用与原库相同的目录锁。没有自动传播、通知或外部动作。

## 安装和回退

Manager 在 source 根使用可信私有绝对路径。全新组织先按原安装器要求传入已核实的三方绑定和本机模型目录。现有组织跳过第一条。

```sh
/usr/bin/python3 -IBS scripts/install_personal.py --root "$ORG" --models "$MODELS" --ceo "$CEO" --liaison "$LIAISON" --manager "$MANAGER"
/usr/bin/python3 -IBS scripts/install_knowledge.py --org "$ORG"
```

先暂停相关前台操作并确认无旧进程在途。检查原 bin/wiki 字节、部署目录、原库代码与 Skill，保留 .knowledge-before 下首次安装前的两件。仅替换 personal_wiki.py 及组织内 personal-wiki Skill，增加 bin/knowledge。原 bin/wiki、绑定、其他 Skill、模型与 daily 配置不变。数据按需创建。每文件原子替换，多文件非整体事务。中断后维持停用，以同一份源码重跑或回退。未知版本、路径、权限或异物拒绝，不能强制覆盖。所有操作依赖受控同账号和原生环境，无法防御同账号恶意改写或自报身份。

```sh
/usr/bin/python3 -IBS scripts/install_knowledge.py --org "$ORG" --rollback
```

恢复首次备份并移除匹配的补充入口，保留数据、备份与撤回记录。在旧三域组织上回退后 shared 不可经旧入口访问。新安装本来就包含四域，回退仅去除独立导航入口。回退后不使用旧缓存，重启前台并核实当前版本。
