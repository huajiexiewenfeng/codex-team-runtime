// Trusted Manager only. Paste this function into functions.exec with an approved stage adapter.
async function wakeHost(tools, stage, {key, approval, managerTurn}) {
  const step = (op, data) => stage(op, {key, ...data});
  const ids = await step("start", {approval, managerTurn});
  async function read(threadId) {
    const raw = await tools.mcp__codex_app__read_thread({
      hostId:"local", threadId, includeTurns:true, turnLimit:1,
      includeOutputs:false, itemLimit:1, maxOutputCharsPerItem:0
    });
    if (raw.isError) throw Error("read refused");
    const value = raw.structuredContent ?? JSON.parse(raw.content[0].text);
    const t = value.thread;
    const x = (t.turns ?? value.turns)[0];
    if (t.id !== threadId || (value.hostId ?? t.hostId) !== "local" ||
        (t.hostId != null && t.hostId !== "local")) throw Error("identity");
    return {hostId:"local", id:t.id, cwd:t.cwd, type:t.status.type,
            turn:{id:x.id,status:x.status,error:x.error,startedAt:x.startedAt,completedAt:x.completedAt}};
  }
  async function snapshot() {
    return {manager:await read(ids.manager), liaison:await read(ids.liaison)};
  }
  const event = await step("freeze", {rows:await snapshot()});
  const {hostId,threadId,prompt,until} = await step("intent", {rows:await snapshot()});
  if (hostId!=="local" || threadId!==ids.liaison || !prompt || !(Date.now()<until*1000))
    throw Error("delivery guard");
  let raw;
  try {
    raw = await tools.mcp__codex_app__send_message_to_thread({threadId,prompt,hostId});
  } catch {
    raw = {isError:true,content:[],transport:"exception"};
  }
  const receipt = await step("record", {raw});
  const row = await read(ids.liaison);
  if (row.turn.id!==receipt.turnId) throw Error("unconfirmed active turn");
  return {event,receipt,ticket:await step("ticket",{row})};
}
