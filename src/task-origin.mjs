// Closed projections supplied in memory by a trusted, read-only host adapter.
import {createHash} from 'node:crypto';

function requireEvidence(ok) {
  if (!ok) throw new Error('invalid_origin');
}

function exact(value, keys) {
  requireEvidence(value && Object.getPrototypeOf(value) === Object.prototype &&
    Reflect.ownKeys(value).length === keys.length && keys.every(k => Object.hasOwn(value,k)));
}

function identifier(value) {
  requireEvidence(typeof value === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,255}$/.test(value));
}

export function digest(text) {
  requireEvidence(typeof text === 'string' && text.isWellFormed());
  return createHash('sha256').update(text,'utf8').digest('hex');
}

export function originKey(origin) {
  exact(origin,['hostId','threadId','turnId','itemId','digest']);
  requireEvidence(origin.hostId === 'local' && typeof origin.digest === 'string' &&
    /^[a-f0-9]{64}$/.test(origin.digest));
  for (const id of [origin.threadId,origin.turnId,origin.itemId]) identifier(id);
  // Scope, team, hop, retries and even a conflicting digest cannot split a question.
  return digest(JSON.stringify([origin.hostId,origin.threadId,origin.turnId,origin.itemId]));
}

function plain(text) {
  requireEvidence(typeof text === 'string' && text.isWellFormed() && text.trim() && !text.includes('\0'));
  // Reject transport wrappers even if pasted into a userMessage. This cannot
  // establish authorship; the host must independently verify provenance.
  const view = text.normalize('NFKC').replace(/[\p{Cf}]/gu,'');
  const wrappers = [
    /send_user_message_question_reply|["']questionItemId["']\s*:/iu,
    /(?:<|&lt;)\s*\/?\s*(?:codex_delegation|source_thread_id|codex_app|environment_context)\b/iu,
    /\[codex-team-runtime\s+E0\d|<\|(?:im_start|im_end|assistant|user|system)\|>/iu,
    /^\s*(?:[>「【\[]\s*)?(?:CEO|Manager|Worker|Liaison|assistant|system|developer|user|转述|转发|代传|代发|转达|Forwarded message)\s*[:】\]]/imu,
    /["'](?:role|source_thread_id|messages|codex_delegation)["']\s*:|\[(?:truncated|已截断)\]/iu
  ];
  requireEvidence(!wrappers.some(pattern=>pattern.test(view)));
}

// The host pins the full ordered options and the one affirmative answer
// independently. No parsing of natural-language intent or substring matching.
export function projectNativeConfirmation(view, origin, confirmation) {
  exact(confirmation,['questionItemId','answerItemId','question','options','answer']);
  const {questionItemId,answerItemId,question,options,answer} = confirmation;
  identifier(questionItemId);
  identifier(answerItemId);
  requireEvidence(/^call_[a-zA-Z0-9_-]+$/.test(questionItemId) &&
    Array.isArray(options) && options.length >= 2 && new Set(options).size === options.length &&
    options.includes(answer));
  for (const line of [question,...options]) {
    plain(line);
    requireEvidence(line.trim() === line && !/[\r\n\u2028\u2029]/u.test(line));
  }

  exact(view,['thread','turns']);
  requireEvidence(Array.isArray(view.turns) && view.turns.length === 1);
  const [turn] = view.turns;
  exact(turn,['id','items']);
  requireEvidence(Array.isArray(turn.items) && turn.items.length === 3);
  const [item,q,a] = turn.items;
  exact(q,['id','type','text']);
  requireEvidence(q.type === 'agentMessage' && q.id === questionItemId &&
    q.text === [question,...options.map(option=>'- '+option)].join('\n'));
  exact(a,['id','type','content']);
  requireEvidence(a.type === 'userMessage' && a.id === answerItemId &&
    Array.isArray(a.content) && a.content.length === 1);
  const [block] = a.content;
  exact(block,['type','text']);
  requireEvidence(block.type === 'text' && typeof block.text === 'string' && block.text.isWellFormed());
  const wrapped = /^<send_user_message_question_reply>\s*([\s\S]*?)\s*<\/send_user_message_question_reply>\s*$/u.exec(block.text);
  requireEvidence(wrapped);
  // Three string keys and three string values. Reject duplicate keys even
  // when JSON.parse would silently retain only the last occurrence.
  requireEvidence(wrapped[1].match(/"(?:\\.|[^"\\])*"/gu)?.length === 6);
  let rows;
  try { rows = JSON.parse(wrapped[1]); }
  catch { throw new Error('invalid_origin'); }
  requireEvidence(Array.isArray(rows) && rows.length === 1);
  const [reply] = rows;
  exact(reply,['questionItemId','question','answer']);
  requireEvidence(reply.questionItemId === JSON.stringify(['request_user_input_async',q.id,0]) &&
    reply.question === question && reply.answer === answer);

  const projected = {thread:view.thread,turns:[{id:turn.id,items:[item,
    {type:'question',id:q.id,question},
    {type:'answer',id:a.id,questionItemId:q.id,answer}
  ]}]};
  verifyOrigin(projected,origin,{questionItemId,answerItemId,question,answer});
  return projected;
}

export function verifyOrigin(view, origin, confirmation=null) {
  if (confirmation && Object.hasOwn(confirmation,'options')) {
    projectNativeConfirmation(view,origin,confirmation);
    return true;
  }
  originKey(origin);
  exact(view,['thread','turns']);
  exact(view.thread,['hostId','id']);
  requireEvidence(view.thread.id === origin.threadId && view.thread.hostId === origin.hostId &&
    Array.isArray(view.turns) && view.turns.length === 1);
  const [turn] = view.turns;
  exact(turn,['id','items']);
  requireEvidence(turn.id === origin.turnId && Array.isArray(turn.items) &&
    turn.items.length === (confirmation === null ? 1 : 3));
  const [item,q,a] = turn.items;
  exact(item,['id','type','content']);
  requireEvidence(item.id === origin.itemId && item.type === 'userMessage' &&
    Array.isArray(item.content) && item.content.length === 1);
  const [block] = item.content;
  exact(block,['type','text']);
  plain(block.text);
  requireEvidence(block.type === 'text' && digest(block.text) === origin.digest);
  if (confirmation !== null) {
    exact(confirmation,['questionItemId','answerItemId','question','answer']);
    exact(q,['id','type','question']);
    exact(a,['id','type','questionItemId','answer']);
    identifier(q.id);
    identifier(a.id);
    plain(q.question);
    plain(a.answer);
    requireEvidence(new Set([item.id,q.id,a.id]).size === 3 && q.type === 'question' && a.type === 'answer' &&
      q.id === confirmation.questionItemId && q.id === a.questionItemId && a.id === confirmation.answerItemId &&
      q.question === confirmation.question && a.answer === confirmation.answer);
  }
  return true;
}

export function mergeGaps(results, handledKeys=[]) {
  const handled = new Set(handledKeys);
  const grouped = new Map();
  for (const result of results) {
    if (result?.status !== 'gap') continue;
    exact(result,['ok','status','sendNow','askUser','key','missing']);
    requireEvidence(result.ok === false && result.askUser === false && result.sendNow === false &&
      typeof result.key === 'string' && /^[a-f0-9]{64}$/.test(result.key) &&
      Array.isArray(result.missing) && result.missing.every(x=>['scope','teams','expiry','actions'].includes(x)));
    if (handled.has(result.key)) continue;
    if (!grouped.has(result.key)) grouped.set(result.key,new Set());
    for (const field of result.missing) grouped.get(result.key).add(field);
  }
  return Array.from(grouped,([key,fields])=>({key,missing:[...fields].sort(),askUser:false,sendNow:false}));
}

// Bind once to a locator independently established by the host. Never search by
// title or use a downstream request to choose a thread. No tool enumeration.
export function bindReader(origin, readThread) {
  originKey(origin);
  const {hostId,threadId,turnId,itemId} = origin;
  requireEvidence(typeof readThread === 'function');
  return async locator => {
    exact(locator,['hostId','threadId','turnId','itemId']);
    requireEvidence(locator.hostId===hostId && locator.threadId===threadId &&
      locator.turnId===turnId && locator.itemId===itemId);
    return readThread({hostId,threadId,turnId,itemId});
  };
}
