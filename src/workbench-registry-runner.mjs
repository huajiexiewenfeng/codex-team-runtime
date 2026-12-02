import { spawn } from 'node:child_process';
import { isAbsolute, resolve } from 'node:path';

const MAX_BYTES = 4 * 1024 * 1024;
const PREFIX = ['-I', '-X', 'utf8', '-m', 'codex_team_context.runtime_link', 'export', '--registry'];

// Keep only the interpreter warm. Every line invokes the installed export CLI
// again, and its result still goes through applyRegistryProjection in Node.
const EXPORT_LOOP = `import contextlib, io, json, runpy, sys
class ExportOutput(io.StringIO):
    def __init__(self):
        super().__init__()
        self.size = 0
    def write(self, text):
        self.size += len(text.encode("utf-8"))
        if self.size > 4 * 1024 * 1024:
            raise ValueError("registry exporter exceeded stdout limit")
        return super().write(text)
for line in sys.stdin:
    ident, path, team = json.loads(line)
    sys.argv = ["codex_team_context.runtime_link", "export", "--registry", path, "--team", team]
    try:
        with ExportOutput() as out, contextlib.redirect_stdout(out):
            try:
                runpy.run_module("codex_team_context.runtime_link", run_name="__main__")
            except SystemExit as err:
                if err.code not in (None, 0):
                    raise ValueError("registry export exited " + str(err.code)) from err
            result = json.loads(out.getvalue())
        reply = {"id": ident, "result": result}
    except Exception as err:
        reply = {"id": ident, "error": str(err)[:512] or type(err).__name__}
    print(json.dumps(reply, ensure_ascii=False, separators=(",", ":"), allow_nan=False), flush=True)
`;

export function createWorkbenchRegistryRunner({
  pythonExecutable = process.env.CODEX_TEAM_CONTEXT_PYTHON, spawnProcess = spawn,
} = {}) {
  let connection;
  let sequence = 0;
  let closed = false;
  let tail = Promise.resolve();

  function stop(conn, error) {
    if (connection !== conn) return;
    connection = undefined;
    const request = conn.active;
    conn.active = undefined;
    if (request) {
      clearTimeout(request.timer);
      request.reject(error);
    }
    conn.child.stdin.destroy();
    conn.child.kill();
  }

  function connect(python) {
    const child = spawnProcess(python, ['-I', '-X', 'utf8', '-u', '-c', EXPORT_LOOP], {
      windowsHide: true, shell: false, stdio: ['pipe', 'pipe', 'pipe'],
    });
    const conn = { child, active: undefined };
    connection = conn;
    const fail = message => stop(conn, new Error(message));
    child.once('error', error => stop(conn, error));
    child.stdin.on('error', error => stop(conn, error));
    child.once('close', code => {
      const detail = conn.active?.stderrTail.toString('utf8').trim();
      fail(`Registry exporter closed (exit ${code ?? 'unknown'})${detail ? ': ' + detail : ''}`);
    });
    child.stderr.on('data', chunk => {
      if (!conn.active || (conn.active.stderrBytes += chunk.length) > conn.active.limit) {
        return fail('Registry exporter produced unexpected or oversized stderr');
      }
      conn.active.stderrTail = Buffer.concat([conn.active.stderrTail, chunk.subarray(-512)]).subarray(-512);
    });
    child.stdout.on('data', chunk => {
      if (connection !== conn) return;
      const req = conn.active;
      if (!req) return fail('Unexpected registry exporter output');
      req.bytes += chunk.length;
      if (req.bytes > req.limit + 128) return fail('Registry exporter exceeded stdout limit');
      req.chunks.push(chunk);
      const newline = chunk.indexOf(10);
      if (newline < 0) return;
      if (newline !== chunk.length - 1) return fail('Unexpected extra registry exporter output');
      try {
        const frame = JSON.parse(Buffer.concat(req.chunks, req.bytes).toString('utf8'));
        if (frame?.id !== req.id) throw new Error('Registry exporter response ID mismatch');
        if (Object.hasOwn(frame, 'error')) throw new Error(String(frame.error));
        if (!frame.result || typeof frame.result !== 'object' || Array.isArray(frame.result)) {
          throw new Error('Malformed registry exporter response');
        }
        const stdout = JSON.stringify(frame.result);
        if (Buffer.byteLength(stdout) > req.limit) throw new Error('Registry exporter exceeded stdout limit');
        clearTimeout(req.timer);
        conn.active = undefined;
        req.resolve({ stdout });
      } catch (error) {
        stop(conn, error);
      }
    });
    return conn;
  }

  async function execFile(python, argv, options = {}) {
    if (typeof python !== 'string' || !isAbsolute(python) || typeof pythonExecutable !== 'string'
        || !isAbsolute(pythonExecutable) || resolve(python) !== resolve(pythonExecutable)
        || !Array.isArray(argv) || argv.length !== 10 || !PREFIX.every((v, i) => argv[i] === v)
        || typeof argv[7] !== 'string' || !isAbsolute(argv[7]) || argv[7].includes('\0')
        || argv[8] !== '--team' || typeof argv[9] !== 'string' || !/^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$/.test(argv[9])
        || options.shell === true) throw new Error('Only the configured registry export is supported');
    const timeout = options.timeout ?? 10000;
    const limit = Math.min(options.maxBuffer ?? MAX_BYTES, MAX_BYTES);
    if (!Number.isSafeInteger(timeout) || timeout < 1 || !Number.isSafeInteger(limit) || limit < 1) {
      throw new Error('Invalid registry exporter limits');
    }
    const run = tail.then(() => {
      if (closed) throw new Error('Workbench registry exporter is closed');
      const startedAt = performance.now();
      const conn = connection ?? connect(python);
      const remaining = timeout - (performance.now() - startedAt);
      if (remaining <= 0) {
        const error = new Error('Registry export timed out during process startup');
        stop(conn, error);
        throw error;
      }
      return new Promise((resolveRequest, reject) => {
        const id = ++sequence;
        const timer = setTimeout(() => stop(conn, new Error('Registry export timed out')), remaining);
        conn.active = { id, limit, chunks: [], bytes: 0, stderrBytes: 0, stderrTail: Buffer.alloc(0),
          timer, resolve: resolveRequest, reject };
        conn.child.stdin.write(JSON.stringify([id, argv[7], argv[9]]) + '\n', 'utf8',
          error => { if (error) stop(conn, error); });
      });
    });
    tail = run.catch(() => {});
    return run;
  }

  return {
    execFile,
    close() {
      closed = true;
      if (connection) stop(connection, new Error('Workbench registry exporter is closed'));
    },
  };
}
