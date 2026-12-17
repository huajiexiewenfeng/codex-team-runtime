import { localDate } from './metrics-daily.mjs';

const fields = ['total', 'net', 'cachedInput', 'nonCachedInput', 'output'];
const key = (id, role) => JSON.stringify([id, role]);
const check = condition => {
  if (!condition) throw Error('Inconsistent workbench usage breakdown');
};

const bound = ({ binding }) => binding.status === 'bound' &&
  !/^(?:client-new-thread|pending):/.test(binding.threadId);

// Match render.mjs conversationEntry. A Desktop URL cannot select a host.
const desktopId = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const realSource = source => ['manual', 'host-observation'].includes(source.kind);
function threadOf(member, allowLinks) {
  const { binding } = member;
  return allowLinks && bound(member) && binding.hostId === 'local' && desktopId.test(binding.threadId)
    ? binding.threadId : null;
}

// A daily member row carries only memberId + role. The metrics producer assigns
// usage from round snapshots, so a current name or a bare thread ID is not proof.
function historicalOwners(state, members, asOf) {
  const history = new Map();
  for (const round of state.rounds) {
    if (round.openedAt > asOf) continue;
    for (const member of round.members) {
      if (!bound(member)) continue;
      const id = key(member.id, member.role);
      const { hostId, threadId } = member.binding;
      const identity = JSON.stringify([hostId, threadId]);
      if (!history.has(id)) history.set(id, identity);
      else if (history.get(id) !== identity) history.set(id, null);
    }
  }
  const owners = new Map();
  state.members.forEach((member, index) => {
    const id = key(member.id, member.role);
    const { hostId, threadId } = member.binding;
    if (bound(member) && history.get(id) === JSON.stringify([hostId, threadId]))
      owners.set(id, members[index]);
  });
  return owners;
}

function records(metrics) {
  const count = metrics.total.knownRecords + metrics.total.missingRecords;
  check(Number.isSafeInteger(count) && fields.every(k =>
    metrics[k].knownRecords + metrics[k].missingRecords === count));
  return count;
}

function row(date, metrics) {
  return [date, ...fields.map(k => metrics[k].known), records(metrics)];
}

// Retain null if none of the remaining records observed a field. Subtracting
// amounts alone would turn "all unknown" into a spurious measured zero.
function remainder(day, groups) {
  const count = day.records - groups.reduce((sum, g) => sum + records(g.metrics), 0);
  check(count >= 0);
  const values = fields.map(k => {
    let { knownRecords, missingRecords, known } = day.totals[k];
    known ??= 0;
    for (const { metrics } of groups) {
      knownRecords -= metrics[k].knownRecords;
      missingRecords -= metrics[k].missingRecords;
      known -= metrics[k].known ?? 0;
    }
    check(knownRecords >= 0 && missingRecords >= 0 && known >= 0 && (knownRecords > 0 || known === 0));
    return knownRecords ? known : null;
  });
  return [day.date, ...values, count];
}

const credential = /^(?:sk[-_]|gh[pousr]_|github_pat_|xox[baprs]-|(?:bearer|token|api[-_]?key|secret|password)(?:[-_.]|$))/i;
const pathRoot = /^(?:users|home|root|etc|usr|tmp|var|mnt|workspace|windows|private|appdata)$/i;
function modelName(value) {
  if (typeof value !== 'string' || value.length > 128) return '未知模型';
  const parts = value.split('/');
  if (parts.some(part => credential.test(part))) return '未知模型';
  if (parts.length === 1) return /^[a-z0-9][a-z0-9._+-]*$/i.test(value) ? value : '未知模型';
  // Only a single provider namespace. Dots in its model denote numeric
  // versions, never path traversal, hidden files or filename extensions.
  const [provider, model] = parts;
  return parts.length === 2 && /^[a-z0-9][a-z0-9_-]{0,62}$/i.test(provider) &&
    !pathRoot.test(provider) && /^[a-z0-9][a-z0-9_+-]*(?:\.[0-9][a-z0-9_+-]*)*$/i.test(model)
    ? value : '未知模型';
}

function addModel(models, name, current) {
  if (!models.has(name)) models.set(name, { name, days: [] });
  const { days } = models.get(name);
  const prior = days.at(-1);
  if (prior?.[0] !== current[0]) days.push(current);
  else {
    // Several undisplayable model names can share the unknown bucket.
    for (let i = 1; i < current.length; i++)
      if (current[i] !== null) prior[i] = (prior[i] ?? 0) + current[i];
  }
}

// Inputs are validated state and the optionally available, team-checked
// published report. This projection never opens a session or a raw log.
export function projectWorkbenchRoster(state, daily, clean) {
  const allowLinks = realSource(state.team.source) && state.events.every(e => realSource(e.source));
  const members = state.members.map(member => ({
    name: clean(member.name),
    role: member.role,
    life: member.lifecycle === 'exited' ? 'exited' : bound(member) ? 'active' : 'unknown',
    thread: threadOf(member, allowLinks),
    days: [],
  }));
  const result = {
    registryName: clean(state.team.name),
    members, models: [], days: [], unassigned: [],
    asOf: daily?.asOf ?? null,
    from: daily?.from ?? null,
    to: daily?.to ?? null,
    timeZone: daily?.timeZone ?? null,
    partial: !daily || daily.limitations.some(item => item.code === 'local_refresh_partial'),
  };
  if (!daily) return result;
  check(daily.sourceVersion <= state.version && daily.from <= daily.to && daily.to <= localDate(daily.asOf));
  const owners = historicalOwners(state, members, daily.asOf);
  const models = new Map();
  let previous;
  for (const day of [...daily.days].sort((a, b) => a.date.localeCompare(b.date))) {
    check(day.date !== previous && day.date >= daily.from && day.date <= daily.to &&
      new Date(day.date).toISOString().slice(0, 10) === day.date);
    previous = day.date;
    check(records(day.totals) === day.records);
    check(new Set(day.byModel.map(g => g.model)).size === day.byModel.length);
    check(new Set(day.byMember.map(g => key(g.memberId, g.role))).size === day.byMember.length);
    check(remainder(day, day.byModel).at(-1) === 0);
    check(remainder(day, day.byRole).at(-1) === 0);
    // Unknown-role records have no byMember row. An absent role is not zero.
    const unknown = day.byRole.filter(g => g.role === 'Unknown');
    check(unknown.length === 1 && remainder(day, [...day.byMember, ...unknown]).at(-1) === 0);
    if (!day.records) continue;
    result.days.push(row(day.date, day.totals));
    if (fields.some(k => day.totals[k].missingRecords > 0)) result.partial = true;
    const assigned = [];
    for (const group of day.byMember) {
      const owner = owners.get(key(group.memberId, group.role));
      if (!owner || !records(group.metrics)) continue;
      owner.days.push(row(day.date, group.metrics));
      assigned.push(group);
    }
    const rest = remainder(day, assigned);
    if (rest.at(-1) > 0) result.unassigned.push(rest);
    for (const { model, metrics } of day.byModel)
      if (records(metrics)) addModel(models, modelName(model), row(day.date, metrics));
  }
  result.models = [...models.values()];
  return result;
}
