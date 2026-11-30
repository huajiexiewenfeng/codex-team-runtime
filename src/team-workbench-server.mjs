import { createServer } from 'node:http';
import { randomBytes, timingSafeEqual } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { loadWorkbenchManifest, readTeamWorkbench } from './team-workbench-data.mjs';

const security = {
  'Cache-Control': 'no-store',
  'Content-Security-Policy':
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer',
  'Cross-Origin-Resource-Policy': 'same-origin',
  'X-Frame-Options': 'DENY',
};
const assets = new Map([
  ['/', ['team-workbench.html', 'text/html; charset=utf-8']],
  ['/team-workbench-client.mjs', ['team-workbench-client.mjs', 'text/javascript; charset=utf-8']],
  ['/team-workbench.css', ['team-workbench.css', 'text/css; charset=utf-8']],
]);
export async function startTeamWorkbench({
  manifestPath,
  port = 4320,
  read,
  now = Date.now,
  readWatchdog,
} = {}) {
  if (typeof manifestPath !== 'string' || !manifestPath.trim())
    throw Error('workbench-serve requires a manifest path');
  if (!Number.isInteger(port) || port < 0 || port > 65535) throw Error('Invalid workbench port');
  const manifest = await loadWorkbenchManifest(manifestPath),
    token = randomBytes(32).toString('hex'),
    credential = Buffer.from('Bearer ' + token);
  let origin, host;
  const server = createServer(async (req, res) => {
    const send = (status, value, type = 'application/json; charset=utf-8', extra = {}) => {
      res.writeHead(status, { ...security, 'Content-Type': type, ...extra });
      res.end(value);
    };
    const fail = (status, error) => send(status, JSON.stringify({ error }));
    if (req.headers.host !== host) return fail(403, 'forbidden_host');
    if (req.headers.origin !== undefined && req.headers.origin !== origin)
      return fail(403, 'foreign_origin');
    if (
      req.headers['sec-fetch-site'] &&
      !['same-origin', 'none'].includes(req.headers['sec-fetch-site'])
    )
      return fail(403, 'foreign_site');
    if (req.method !== 'GET')
      return send(405, JSON.stringify({ error: 'read_only' }), undefined, { Allow: 'GET' });
    if (!req.url?.startsWith('/') || req.url.startsWith('//')) return fail(400, 'invalid_target');
    let url;
    try {
      url = new URL(req.url, origin);
    } catch {
      return fail(400, 'invalid_target');
    }
    if (url.pathname.startsWith('/api/')) {
      const supplied = Buffer.from(req.headers.authorization ?? '');
      if (supplied.length !== credential.length || !timingSafeEqual(supplied, credential))
        return fail(401, 'credential_required');
      if (
        !['/api/workbench', '/api/workbench/watchdog', '/api/workbench/identity'].includes(
          url.pathname,
        )
      )
        return fail(404, 'not_found');
      if (url.pathname === '/api/workbench/identity') {
        if (url.search) return fail(400, 'invalid_query');
        return send(
          200,
          JSON.stringify({ schemaVersion: 1, teamIds: manifest.teams.map((t) => t.teamId) }),
        );
      }
      if (url.pathname === '/api/workbench') {
        if (url.search) return fail(400, 'invalid_query');
        try {
          const value = await readTeamWorkbench(manifest, { read, now });
          return send(200, JSON.stringify(value));
        } catch {
          return fail(503, 'source_unavailable');
        }
      }
      const keys = [...url.searchParams.keys()];
      if (
        keys.some((k) => !['teamId', 'taskId'].includes(k)) ||
        keys.some((k) => url.searchParams.getAll(k).length !== 1) ||
        keys.some((k) => !url.searchParams.get(k)?.trim())
      )
        return fail(400, 'invalid_query');
      const teamId = url.searchParams.get('teamId') ?? undefined,
        taskId = url.searchParams.get('taskId') ?? undefined;
      if (taskId && !teamId) return fail(400, 'invalid_query');
      if (teamId && !manifest.teams.some((t) => t.teamId === teamId))
        return fail(404, 'target_not_found');
      try {
        if (taskId) {
          const view = await readTeamWorkbench(
            { ...manifest, teams: manifest.teams.filter((t) => t.teamId === teamId) },
            { read, now },
          );
          if (!view.teams[0]?.available) return fail(503, 'source_unavailable');
          if (!view.teams[0].tasks.some((t) => t.id === taskId))
            return fail(404, 'target_not_found');
        }
        const reader =
          readWatchdog ?? (await import('./team-workbench-watchdog.mjs')).readWorkbenchWatchdog;
        return send(
          200,
          JSON.stringify(
            await reader({
              teams: manifest.teams,
              controlRoot: manifest.controlRoot,
              teamId,
              taskId,
            }),
          ),
        );
      } catch {
        return fail(503, 'watchdog_unavailable');
      }
    }
    const asset = assets.get(url.pathname);
    if (!asset || url.search) return fail(404, 'not_found');
    try {
      return send(200, await readFile(new URL(asset[0], import.meta.url)), asset[1]);
    } catch {
      return fail(503, 'asset_unavailable');
    }
  });
  await new Promise((ok, bad) => {
    server.once('error', bad);
    server.listen(port, '127.0.0.1', ok);
  });
  host = '127.0.0.1:' + server.address().port;
  origin = 'http://' + host;
  return {
    origin,
    url: origin + '/#token=' + token,
    close: () =>
      new Promise((ok, bad) => {
        server.close((error) => (error ? bad(error) : ok()));
        server.closeIdleConnections?.();
      }),
  };
}
