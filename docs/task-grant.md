# 本机单项授权清单

Node 22+。仅可信前台调用同步函数 `runGrant(root, request)`。宿主须先在原会话核实用户直接授权、原角色、精确范围与期限，逐次从可信来源取得当下完整绑定并核实当前操作者及授权仍有效。材料、摘要或调用参数不能自行证明身份或许可。原始消息取唯一原生 userMessage 单段正文，UTF-8 原样计算 SHA256，保留首尾换行。范围独立核准并固定字节。只向模块传摘要与标识，不传正文。

在隔离源码根运行以下合成示例。

```sh
node --input-type=module <<'JS'
import {runGrant} from './src/task-grant.mjs';
import fs from 'node:fs';
import os from 'node:os';
import {createHash} from 'node:crypto';
const root = fs.realpathSync(fs.mkdtempSync(os.tmpdir()+'/example-'));
const hash = text => createHash('sha256').update(text,'utf8').digest('hex');
const bind = threadId => ({hostId:'local',threadId,revision:1});
const team = {teamId:'demo',revision:1,manager:bind('m'),liaison:bind('l'),workers:[bind('w')]};
const origin = {hostId:'local',threadId:'c',turnId:'t',itemId:'i',digest:hash('示例请求\n')};
const key = {taskId:'job1',origin};
const scopeDigest = hash('demo 内部核对');
const grant = {...key,scopeDigest,teams:[team],expiresAt:new Date(Date.now()+60000).toISOString()};
try {
  console.log(runGrant(root,{action:'issue',grant}));
  console.log(runGrant(root,{action:'check',...key,scopeDigest,team,step:'research',from:team.manager,to:team.liaison}));
  console.log(runGrant(root,{action:'close',...key}));
  console.log(runGrant(root,{action:'status',...key}));
} finally { fs.rmSync(root,{recursive:true}); } // 仅清理本例新建的临时目录
JS
```

真实使用固定同一私有本机目录，绝对规范路径、本人所有、0700。禁止换根重新签发。请求为闭合 JSON 对象，标识长 1–256，ASCII 字母数字开头，其后还允许点、下划线、冒号、短横。代次为正安全整数，时间为 UTC 秒或三位毫秒并以 Z 结尾。队与 Worker 列表非空、顺序冻结，线程不可兼任。

- issue 按原主机、线程、轮次、条目标识唯一占用原回执。有效期内同号同清单返回 replay=true，不改写。禁止换号、换摘要、调整名单或续期。
- check 逐次匹配整队及双方。handoff 为原 CEO 到 Manager，research 为 Manager 到本队 Liaison，dispatch/rework 为 Manager 到本队 Worker，report 为成员回本队 Manager 或 Manager 回原 CEO。用户直委本队 Manager 仅限这一队且无 CEO 路由。origin 未含 CEO 代次，模块只能匹配其本机线程，宿主须另核 CEO 身份与代次。其他队变化也需宿主独立复核。
- revoke 与 close 同形。终态只可同操作重放，不复活。status 可查询 active、expired、closed、revoked。到期按可信系统时钟计算。所有成功返回含 ok、action、taskId、state。异常一律停用，切勿凭 status 或历史检查放行。
- 同根独占目录锁，快照上限 8 MiB，0600 临时文件同步后同目录替换并同步目录。遇锁不抢占。崩溃残锁、首次写入残目录、损坏或提交结果未知须停用，人工确认无人持有并核验同号原账后再处理。校验和只查损坏，不防同权伪造、删除、整库回滚、时钟回拨或掉电丢失。

只做流程核对，不创建下属工单、不发消息。实际动作前仍需独立检查宿主许可与原流程，拒发或送达未知保留原号，不重发。发布、付费、权限变更、新定时均不在范围内。
