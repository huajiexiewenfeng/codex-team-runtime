import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {runInNewContext} from 'node:vm';
import {runFixedSubmission} from '../src/host-submit-flow.mjs';

const prompt = '原文包含 model 和 thinking，保留换行\r\n以及 "引号"';
const recipient = {threadId: 'manager', prompt};
const overrides = {
  model: 'gpt-6.1-sol', thinking: 'minimal', reasoning_effort: null,
  model_reasoning_effort: 'low', futureSetting: true,
};

for (const notificationMode of ['legacy', 'observe']) {
  test(notificationMode + ' Worker report preserves Manager settings', async () => {
    const target = notificationMode === 'legacy' ? recipient : {...recipient, hostId: 'local'};
    const original = Object.freeze({...target, ...overrides});
    const sent = [];
    const result = await runFixedSubmission({
      notificationMode,
      request: {submission: {taskId: 'video'}},
      noticeOperationId: 'report',
      submit: async () => ({status: 'submitted'}),
      prepare: async () => ({status: 'ready_to_send', sendNow: true, hostRequest: original}),
      send: async message => sent.push(message),
      assess: async () => ({outcome: 'accepted'}),
      record: async () => ({status: 'recorded'}),
    });
    assert.equal(result.nextAction, 'await-manager-review');
    assert.deepEqual(sent, [target]);
  });
}

const template = await readFile(new URL('../scripts/manager-operations-functions-exec.js',import.meta.url),'utf8');
for (const entry of ['runManagerOperations', 'runManagerDispatch']) {
  test(entry + ' strips stale overrides at the native send boundary', async () => {
    const target = {hostId: 'local', threadId: 'worker', prompt};
    const responses = [
      {status:'prepared', sendNow:true, sendClaimed:true, inputFingerprint:'a'.repeat(64),
       hostRequest:{tool:'mcp__codex_app__send_message_to_thread', arguments:{...target,...overrides}},
       resultRequestBase:{attempt_id:'attempt'}},
      {status:'recorded'},
    ];
    if (entry === 'runManagerDispatch') responses.unshift({status:'saved'});
    const sent = [];
    const tools = {
      exec_command: async () => ({exit_code:0, output:JSON.stringify(responses.shift())}),
      mcp__codex_app__send_message_to_thread: async message => {
        sent.push({...message});
        return {isError:false, structuredContent:{threadId:'worker'}};
      },
    };
    const run = runInNewContext(template + '\n' + entry, {});
    await run({tools, task:{synthetic:true}, nodeExecutable:'node', pythonExecutable:'C:/python.exe',
      runtimeRoot:'C:/runtime', requestFile:'C:/test.json', hostSendAuthorized:true, authorizationRef:'fixture'});
    assert.deepEqual(sent,[target]);
    assert.equal(responses.length,0);
  });
}
