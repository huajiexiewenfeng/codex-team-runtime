import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {runInNewContext} from 'node:vm';
import {assessNativeDispatchResult} from '../src/manager-dispatch-entry.mjs';
import {assessNativeSend} from '../src/host-submit-flow.mjs';

const read = path => readFile(new URL(path, import.meta.url), 'utf8');
const manager = await read('../scripts/manager-operations-functions-exec.js');
const worker = await read('../docs/optimization/functions-exec-submit-template.js');
const managerAssess = runInNewContext(manager + '\nmanagerOpsAssess');
const workerAssess = runInNewContext(worker.slice(worker.indexOf('function assessNativeSend('),
  worker.indexOf('const output = await runFixedSubmission(')) + '\nassessNativeSend');
const target = {threadId:'recipient',hostId:'local'};
const turnId = '018fda51-5907-75f3-b05e-647614f21d3a';
const cases = [
  ['dispatch', assessNativeDispatchResult],
  ['manager template', managerAssess],
  ['submission', (r,t) => assessNativeSend(r,t,'ref').outcome],
  ['worker template', (r,t) => workerAssess(r,t,'ref').outcome]
];
for (const [label,assess] of cases) {
  for (const [name,encode] of [
    ['structuredContent', value => ({isError:false,structuredContent:value})],
    ['text JSON', value => ({isError:false,content:[{type:'text',text:JSON.stringify(value)}]})]
  ]) {
    test(label+' / '+name+' accepts only explicit success for the exact recipient', () => {
      const receipt = {threadId:target.threadId,turnId};
      for (const value of [{threadId:target.threadId},target,receipt,{...target,turnId}])
        assert.equal(assess(encode(value),target),'accepted');
      for (const turnId of [null,false,1,{},[],'','   ','x y','bad\n','client-pending','REPLACE_ME','x'.repeat(129)])
        assert.equal(assess(encode({...target,turnId}),target),'unknown',JSON.stringify(turnId));
      for (const value of [{turnId},{...receipt,threadId:'other'},{...receipt,hostId:'other'},
        {...receipt,extra:true},{...receipt,error:'failed'}])
        assert.equal(assess(encode(value),target),'unknown');
      assert.equal(assess({...encode(receipt),isError:true},target),'unknown');
      assert.equal(assess({...encode(receipt),isError:undefined},target),'unknown');
    });
  }
}
