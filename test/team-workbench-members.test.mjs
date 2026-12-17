import test from "node:test";
import assert from "node:assert/strict";
import { buildMembersView, membersCsv, renderMemberRows } from "../src/team-workbench-members.mjs";

function fixture() {
  const prior = ["2026-01-01", 30, 10, 20, 6, 4, 1];
  const zero = ["2026-01-08", 0, 0, 0, 0, 0, 1];
  const gap = ["2026-01-08", 40, 15, 25, 10, 5, 1];
  const today = ["2026-01-08", 40, 15, 25, 10, 5, 2];
  const other = ["2026-01-08", 50, 18, 32, 11, 7, 1];
  return {
    asOf: "2026-01-07T16:10:00.000Z",
    teams: [
      { id: "first", name: "甲组", roster: {
        partial: true, registryName: "甲组原名", days: [prior, today], unassigned: [gap],
        members: [
          { role: "Manager", name: "Manager", life: "active", thread: "manager-1", days: [zero] },
          { role: "Worker", name: "成员甲", life: "exited", thread: "worker-1", days: [prior] },
          { role: "Worker", name: "无绑定成员", life: "unknown", thread: null, days: [] },
        ],
        models: [{ name: "model-a", days: [prior, today] }],
      } },
      { id: "second", name: "乙组", roster: {
        days: [other], unassigned: [], partial: false,
        members: [{ role: "Liaison", name: "Liaison", life: "active", thread: "shared-2", days: [other] }],
        models: [{ name: "model-a", days: [other] }],
      } },
    ],
  };
}

test("members aggregate overlapping calendar days and separate unassigned usage from the member subtotal", () => {
  const data = fixture(), original = structuredClone(data);
  const view = buildMembersView(data);
  assert.deepEqual(view.days, [
    ["2026-01-01", 30, 10, 20, 6, 4, 1],
    ["2026-01-08", 90, 33, 57, 21, 12, 3],
  ]);
  assert.equal(view.subtotal, 80);
  assert.equal(view.unassigned, 40);
  assert.equal(view.v[1], view.subtotal + view.unassigned);
  assert.deepEqual(view.rows.map(r => r.label), ["乙组 · Liaison", "成员甲", "甲组 · Manager", "无绑定成员"]);
  assert.equal(view.models.length, 1);
  assert.equal(view.models[0].teams.length, 2);
  assert.deepEqual(view.models[0].days, view.days);
  assert.deepEqual(data, original);
});

test("members use Beijing dates, preserving blank days, known zeros, and members without activity", () => {
  const data = fixture();
  const view = buildMembersView(data, { preset: 7, teamId: "first", unit: 2 });
  assert.equal(view.range.from, "2026-01-02");
  assert.equal(view.range.to, "2026-01-08");
  assert.equal(view.range.length, 7);
  assert.equal(view.unassigned, 15);
  assert.equal(view.rows.length, 3);
  assert.equal(view.rows[0].v[2], 0);
  assert.equal(view.rows[1].v[2], null);
  assert.equal(view.subtotal, 0);
  const empty = buildMembersView(data, { from: "2026-01-02", to: "2026-01-06" });
  assert.equal(empty.rows.length, 4);
  assert.equal(empty.v[1], null);
  assert.equal(empty.unassigned, null);
  assert.equal(empty.models.length, 0);
  const today = buildMembersView(data, { preset: 1 });
  assert.equal(today.range.span, "2026-01-08");
  assert.equal(today.v[1], 90);
});

test("members retain roster when metrics unavailable and distinguish failed and pending shards", () => {
  const data = fixture();
  data.teams[0].roster = { members: data.teams[0].roster.members.map(m => ({...m, days: []})), partial: true };
  data.teams[0].sources = { metrics: { status: "unavailable" } };
  data.teams[1] = { id: "second", loading: true, available: null };
  data.teams.push({ id: "third", available: false, roster: null });
  const view = buildMembersView(data);
  assert.equal(view.rows.length, 3);
  assert.deepEqual(view.teams.map(t => t.status), ["日报不可用", "读取中", "读取失败"]);
  assert.equal(view.subtotal, null);
  assert.equal(view.v[1], null);
  assert.equal(buildMembersView(data, { teamId: "second" }).rows.length, 0);
  assert.deepEqual(buildMembersView({ teams: [] }).rows, []);
});

test("members do not infer a zero for an unknown daily counter", () => {
  const data = fixture();
  data.teams[0].roster.unassigned[0][2] = null;
  data.teams[0].roster.members[0].days[0][2] = null;
  const view = buildMembersView(data, { teamId: "first", unit: 2, preset: 1 });
  assert.equal(view.unassigned, null);
  assert.equal(view.subtotal, null);
  assert.equal(view.rows[0].v[1], 0);
});

test("members apply query, role, and ordering only to the directory and export the current result", () => {
  const data = fixture();
  const selected = buildMembersView(data, { role: "Worker", query: "甲组原名", sort: "u1", sign: 1 });
  assert.deepEqual(selected.rows.map(r => r.name), ["成员甲", "无绑定成员"]);
  assert.equal(selected.v[1], 120);
  assert.equal(selected.subtotal, 30);
  const csv = membersCsv(selected);
  assert.equal(csv.split("\r\n").length, 3);
  assert.match(csv, /"成员甲","Worker","已退出","30","10"/);
  assert.doesNotMatch(csv, /Manager|manager-1|worker-1/);
  assert.deepEqual(buildMembersView(data, { sort: "u2", sign: 1 }).rows.map(r => r.v[2]), [0, 10, 18, null]);
  const models = buildMembersView(data, { mode: "models", unit: 2, query: "MOdel" });
  assert.equal(models.subtotal, 43);
  assert.match(membersCsv(models), /"model-a","甲组 \/ 乙组","120","43"/);
});

test("members escape labels, reject invalid thread links, and quote spreadsheet formulas", () => {
  const data = fixture();
  data.teams[0].name = '=@bad"<script>';
  const member = data.teams[0].roster.members[0];
  member.name = ' +cmd("<img>")';
  member.role = '"><img>';
  member.thread = 'bad-id" onclick="attack()';
  const view = buildMembersView(data);
  const html = renderMemberRows(view);
  assert.doesNotMatch(html, /<img|<script|onclick=|style=|bad-id/);
  assert.match(html, /&lt;img&gt;/);
  assert.match(html, /href="codex:\/\/threads\/worker-1"/);
  assert.equal(html.match(/href=/g).length, 2);
  const csv = membersCsv(view);
  assert.match(csv, /"'=@bad""<script>","' \+cmd\(""<img>""\)"/);
});
