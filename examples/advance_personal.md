# 仅升级个人每日学习器的一条提示

本机 Manager 在可信前台使用。无常驻任务，不自动发消息、不调模型。只支持本轮合并版 ceo-daily/learn 起点，固定依赖同目录 promote_personal.py 和本轮 personal_learning.py。Manager 先独立核实来源、目标目录、脚本与依赖摘要及现行授权。保持宿主的真实身份，不自行设置线程。BASE、ORG 使用私有绝对实路径，目录 0700、数据 0600、入口 0700。

在 BASE/.daily-advance/提案号/ 放 prompt.json，如 `{"FIRST":"从材料出发，指出一个可核实的新问题。"}`。只允许 FIRST 或 REVIEW 一个非空字符串，最多 2048 UTF-8 字节。程序仅从固定模板的常量位置生成变更，不解析候选程序、不执行证据。提示语义仍须独立审阅，不能加入越权、外发、工具、身份或策略变更。角色、SYSTEM、模型及权限不在范围内。

```sh
advance() { /usr/bin/python3 -IBS scripts/advance_personal.py --base "$BASE" --org "$ORG" --id "$ID" "$@"; }
advance preview
```

1. 预览不切换。把 old（完整入口 SHA256）用于原生 plan.original，new 用于 measure.candidate。固定基线和试验后在同号目录写 tests.json，字段为 id、old、new、passed（布尔 true）及 evidence（非空独立回归记录）。用其原始文件 SHA256 作 measure.proof。测试证据的真实性和样本质量由 Manager 复核，程序仅校验绑定。
2. 走原 bin/improve 流程。来源仍有效、同号 better、保护通过、至少一位不同于提议人的研究角色复看且全部 keep、原 Manager 正式 decide keep 后运行 `advance inspect`。独立复核返回的 manifest，另存该对象本身到同号 approval.json，保存 approval 为 SHA。摘要绑定原组织、域、正式版本、完整历史、正文和测试。不得把材料或自动生成的输出直接当作审批。
3. Manager 在原授权内确认无在途、可排除其他进程启动，才可在维护窗口执行以下命令。工具检查每日目录锁和 pending，遇忙停止，不负责启停服务。

```sh
advance apply --approved "$SHA" --quiescent
advance verify --approved "$SHA"
```

本地核验使用原 bin/wiki status 和 bin/improve get。切换后仅调用已核准 learn status，不运行学习。单文件原子替换后若检查失败，尝试恢复操作前字节。私有原件保存在同号 before，.daily-advance/ledger.json 记录版本链。原号同版重放不切换。新版本须另号重新核准，保留所有旧文件与凭据。

复查时 verify 只读，来源失效等情况拒绝继续采信。需退回时限同号当前顶版、同一 Manager 和冻结清单，运行 `advance rollback --approved "$SHA" --quiescent`。即使原来源撤回仍可退回，退后同号不复活。更早版本必须逆序退回。已退同号重复退回不执行操作。

仅在可信本机使用，摘要不提供同账号防伪。协作锁不能阻止已加载的旧进程，维护窗口不可省略。入口和账本不是跨文件原子事务。强退、存储故障、漂移或恢复不明须停止并核对账本、备份和实际入口，禁止自动重试。独立 verify 不代替切换当次的投后检查。
