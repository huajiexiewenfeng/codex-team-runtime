# 个人组织的可逆改进试用

在已装四域 Wiki 的独立组织，source 根运行 /usr/bin/python3 -IBS scripts/install_improve.py --org "$ORG"。绑定会话逐行传一份 JSON 至 "$ORG/bin/improve"。所有写入按 expected 等于当前 version，原角色同请求重放不追加。id 自选小写字母数字、下划线或连字符，首位字母数字，最多 48 位。下例仅合成，依据和证据用本队可查短引用，不贴私人原文。

1. CEO 或 Liaison 经 bin/wiki get 确认 team/shared 原页，再提案。三角色均可 get 查看进度和历史。

```json
{"op":"propose","id":"sample","expected":0,"source":{"scope":"shared","id":"contrast","revision":1},"basis":"已核对照记录","hypothesis":"换序可减少遗漏","risk":"可能增加误报"}
{"op":"get","id":"sample"}
```

2. Manager 可直接 stop。愿意试用则先 plan，成功后才在私有范围试用。metric 写明同一指标、单位、样本及方法，direction 为 lower 或 higher，before 和 after 为同尺度整数（可事先约定放大倍数），guard 写明必须维持的条件。proof 为各自可复查的独立证据引用。

```json
{"op":"plan","id":"sample","expected":1,"original":"old-a","change":"仅调换检查顺序","rollback":"恢复 old-a","metric":"同一组十例的遗漏数","direction":"lower","before":3,"guard":"不得新增误报","proof":"check-before"}
{"op":"measure","id":"sample","expected":2,"candidate":"new-b","metric":"同一组十例的遗漏数","after":1,"guard":"pass","effects":"未新增误报","proof":"check-after"}
```

3. CEO 或 Liaison 先 get 再 review，Manager 最终 decide。choice 均取 keep/retry/withdraw/stop。keep 需量值改善、保护通过、证据独立、复看建议一致。未决可由 Manager 直接 decide stop 或 withdraw。after、测后 proof 可为 null，测后 guard 可为 pass/fail/unknown/conflict。retry 后用新 id 重新提案，附 previous 指向旧 id，已结束项目也可如此续查。

```json
{"op":"review","id":"sample","expected":3,"choice":"keep","reason":"独立复算确认改善且未增加误报"}
{"op":"decide","id":"sample","expected":4,"choice":"keep","reason":"限本次私有版本保留"}
{"op":"get","id":"sample"}
```

结案 get 返回 wikiDraft，提议人可核实后将其直接送原 bin/wiki，稳定 id 防止重复。仅给出不含原文的历史方法摘要与复核入口，当前效力必须重新 get。来源失效时仅显示状态，不再给历史内容或草稿。工具不执行试用、回退、派单或模型调用。

## 操作边界

- 每个角色在自己的原生会话执行。用下面的命令读取现有试用，其他请求同法传入完整 JSON。动态文本用 JSON 序列化，禁止拼入 shell。字符串用单行、无首尾空白、NFC 文本，最多 2048 字符，指标整数绝对值不超过 10 的 18 次方。
- Manager 在 plan 前独立核实来源、授权、原版及基线，批准的改变只限列明的可逆范围。核对 measure 所述候选与实测版本，确认样本、条件和尺度一致；填入实际副作用，不能用未见数据冒充没有。proof 使用不同且独立可查的记录标识，缺测后记录填 null。工具只校验格式和引用差异，无法验证测量真实性、证据独立性或自然语言矛盾。存在矛盾填 conflict，事后发现问题则停止、撤回或另案重验。
- 每人最多复看一次，优先由另一角色独立检查，至少一次复看才可 keep 或 retry。第二人也复看时 decide 的 expected 相应增加。已结案单不会改写。缺少基线则直接停止，例如提议后 Manager 传入下方第二条。撤回与停止只记决定，实际撤销由 Manager 核实后执行。
- get 返回 history、stage、version，实测后有 comparison。better 仅表示数值方向改善且保护通过；worse、unchanged、unknown、blocked 均不能保留。仅合法 get 在锁内确认未找到记录时返回 `not_found`，仍退出 1。其他错误（包括 `improve_rejected`）均须核查。两种情况都不授权重发，禁止猜测已写入或跳过阶段。
- 只有提议人结案后可取 wikiDraft。确认有共享价值，重新 get 核对来源仍有效后，把完整草稿作为单次请求发给同组织 bin/wiki。草稿仅保留历史处置、通用方法教训和试用定位，禁止带入私人材料。独立写入的摘要不动态删除；原来源撤回或换版后不得再作依据，提议人通过原 bin/wiki withdraw 撤回草稿的独立来源。两次调用不具备跨命令原子性。
- 身份来自当前会话的 bin/wiki status，不接受请求自报身份。仅信任受控本机同账号环境和私有目录。先升级四域 Wiki，再安装本工具。安装器拒绝已有同名文件，固定入口与库摘要。运行只在 data/.improve 保留每个 id 的私有历史，目录锁与 Wiki 共用。摘要能发现意外损坏，不能抵御同账号篡改。入口停用时先停手动调用，核对后仅移除本次新增的 bin/improve，保留旧记录。Wiki 版本变化后需重新核对兼容性。

```sh
printf '%s\n' '{"op":"get","id":"sample"}' | "$ORG/bin/improve"
printf '%s\n' '{"op":"decide","id":"sample","expected":1,"choice":"stop","reason":"尚无可比基线"}' | "$ORG/bin/improve"
```

### 提案前查重

先用上面的 get 查询。退出 0 时沿用原记录或 stale 结果。退出 1 且仅返回 `{"ok":false,"error":"not_found"}` 时，表示在锁内核实时该编号没有记录。这不预留编号、不证明撤回，也不授权写入或重发。任何其他失败（含旧入口的 improve_rejected）均视为未知，先查身份、安装、目录权限和记录完整性，不据此重提。依赖原私有目录和协作锁，不能识别查询前已被移走的历史。实验候选不得直接覆盖在用入口。
