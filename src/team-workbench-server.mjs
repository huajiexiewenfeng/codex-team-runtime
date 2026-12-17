import { createServer } from 'node:http';
import { randomBytes, timingSafeEqual } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { isAbsolute } from 'node:path';
import { createWorkbenchRegistryRunner } from './workbench-registry-runner.mjs';
import {
  loadWorkbenchManifest,
  readTeamWorkbench,
  WORKBENCH_EXPORT_TIMEOUT_MS,
} from './team-workbench-data.mjs';
import { readState } from './store.mjs';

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
  ['/team-workbench-members.mjs', ['team-workbench-members.mjs', 'text/javascript; charset=utf-8']],
  ['/team-workbench-members.css', ['team-workbench-members.css', 'text/css; charset=utf-8']],
  ['/team-workbench-studio.mjs', ['team-workbench-studio.mjs', 'text/javascript; charset=utf-8']],
]);
export async function startTeamWorkbench({
  manifestPath,
  port = 4320,
  read,
  now = Date.now,
  readWatchdog,
  exportTimeout = WORKBENCH_EXPORT_TIMEOUT_MS,
  metricsRefreshConfigPath,
} = {}) {
  if (typeof manifestPath !== 'string' || !manifestPath.trim())
    throw Error('workbench-serve requires a manifest path');
  if (!Number.isInteger(port) || port < 0 || port > 65535) throw Error('Invalid workbench port');
  if (
    !Number.isInteger(exportTimeout) ||
    exportTimeout < 1 ||
    exportTimeout > WORKBENCH_EXPORT_TIMEOUT_MS
  )
    throw Error('Invalid workbench export timeout');
  const manifest = await loadWorkbenchManifest(manifestPath),
    token = randomBytes(32).toString('hex'),
    credential = Buffer.from('Bearer ' + token);
  metricsRefreshConfigPath ??= manifest.metricsRefreshConfigPath;
  const metricsRuntime = metricsRefreshConfigPath ? await import('./workbench-metrics-refresh.mjs') : null;
  if(metricsRuntime){const config=await metricsRuntime.readRefreshConfig(metricsRefreshConfigPath);if(config.manifestPath.toLowerCase()!==manifest.manifestPath.toLowerCase())throw Error('Metrics refresh manifest mismatch');}
  let origin, host;
  let readQueue = Promise.resolve();
  const pythonExecutable = manifest.pythonExecutable ?? process.env.CODEX_TEAM_CONTEXT_PYTHON;
  const registryRunner =
    !read && typeof pythonExecutable === 'string' && isAbsolute(pythonExecutable)
      ? createWorkbenchRegistryRunner({ pythonExecutable })
      : null;
  const underlyingRead = read ?? ((path, options) =>
    readState(path, registryRunner ? { ...options, execFile: registryRunner.execFile } : options));
  const inFlightReads = new Map();
  const readOne = (path, options) => {
    const key = JSON.stringify([path, options.python ?? null, options.exportTimeout]);
    if (inFlightReads.has(key)) return inFlightReads.get(key);
    const pending = readQueue.then(() => underlyingRead(path, options));
    // The queue retains no state, successful or failed. It serializes only
    // active exports, including the existing exact-task ownership check.
    readQueue = pending.then(
      () => undefined,
      () => undefined,
    );
    const shared = pending.finally(() => inFlightReads.delete(key));
    inFlightReads.set(key, shared);
    return shared;
  };
  const metricsRefresher = metricsRuntime?.createMetricsRefresher(metricsRefreshConfigPath,{now,refresh:(config,options)=>metricsRuntime.refreshWorkbenchMetrics(config,{...options,read:readOne})});
  let inFlightSnapshot = null;
  const current = () => {
    if (!inFlightSnapshot) {
      inFlightSnapshot = readTeamWorkbench(manifest, { read: readOne, now, exportTimeout }).finally(
        () => {
          inFlightSnapshot = null;
        },
      );
    }
    metricsRefresher?.kick();
    return inFlightSnapshot;
  };
  const inFlightViews = new Map();
  const projected = (teamId, projection) => {
    const key = JSON.stringify([teamId, projection]);
    if (!inFlightViews.has(key)) {
      const pending = readTeamWorkbench(
        { ...manifest, teams: manifest.teams.filter((t) => t.teamId === teamId) },
        { read: readOne, now, exportTimeout, projection },
      ).finally(() => inFlightViews.delete(key));
      inFlightViews.set(key, pending);
    }
    // Members use published daily aggregates only, never initiate a log scan.
    if (projection !== 'members') metricsRefresher?.kick();
    return inFlightViews.get(key);
  };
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
        ![
          '/api/workbench',
          '/api/workbench/watchdog',
          '/api/workbench/identity',
          '/api/workbench/overview',
          '/api/workbench/details',
        ].includes(url.pathname)
      )
        return fail(404, 'not_found');
      if (url.pathname === '/api/workbench/identity') {
        if (url.search) return fail(400, 'invalid_query');
        return send(
          200,
          JSON.stringify({ schemaVersion: 1, teamIds: manifest.teams.map((t) => t.teamId) }),
          undefined,
          { 'X-Workbench-Projections': 'per-team-v1' },
        );
      }
      if (['/api/workbench/overview', '/api/workbench/details'].includes(url.pathname)) {
        const overview = url.pathname.endsWith('/overview'),
          allowed = overview ? ['teamId'] : ['teamId', 'view'];
        if (
          [...url.searchParams.keys()].some((k) => !allowed.includes(k)) ||
          allowed.some(
            (k) => url.searchParams.getAll(k).length !== 1 || !url.searchParams.get(k)?.trim(),
          )
        )
          return fail(400, 'invalid_query');
        const teamId = url.searchParams.get('teamId'),
          projection = overview ? 'overview' : url.searchParams.get('view');
        if (
          !['overview', 'tasks', 'metrics', 'timeline', 'members'].includes(projection) ||
          (!overview && projection === 'overview')
        )
          return fail(400, 'invalid_query');
        if (!manifest.teams.some((t) => t.teamId === teamId)) return fail(404, 'target_not_found');
        try {
          return send(200, JSON.stringify(await projected(teamId, projection)));
        } catch {
          return fail(503, 'source_unavailable');
        }
      }
      if (url.pathname === '/api/workbench') {
        if (url.search) return fail(400, 'invalid_query');
        try {
          const value = await current();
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
            { read: readOne, now, exportTimeout },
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
    close: async () => {
      await metricsRefresher?.close();
      return new Promise((ok, bad) => {
        server.close((error) => (error ? bad(error) : ok()));
        registryRunner?.close();
        server.closeIdleConnections?.();
      });
    },
  };
}
