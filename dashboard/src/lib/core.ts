// Adapter to the Python domain core (docs/adr/0001-python-domain-core-cli-bridge.md).
// One JSON payload per screen from `training.view`; no domain rules live here.
//
// Speed: a long-lived `python -m training view --serve` worker answers JSON-line requests, so a page
// load skips Python start + duckdb import (~0.2 s per call) and repeat loads hit the worker's payload
// cache (invalidated when athlete files / DB / day change). Requests are answered in order (FIFO).
// The worker exits on engine code changes ({"restart": true}) → respawn + resend. Any worker failure
// falls back to the one-shot CLI call.
import { execFile, spawn, type ChildProcessWithoutNullStreams } from 'node:child_process';
import { createInterface } from 'node:readline';
import { repoPath, REPO_ROOT } from './repo';

const PYTHON = repoPath('db', '.venv', 'bin', 'python');
const TIMEOUT_MS = 60_000;

interface Pending { line: string; resolve: (v: unknown) => void; reject: (e: Error) => void; timer: NodeJS.Timeout }

/** The view itself raised (bad params, bug): the CLI would fail the same way, so no fallback call. */
class ViewError extends Error {}

// on globalThis: dev-server HMR re-evaluates this module and would otherwise orphan the worker
const g = globalThis as { __coreWorker?: ChildProcessWithoutNullStreams | null; __coreQueue?: Pending[] };
let worker: ChildProcessWithoutNullStreams | null = g.__coreWorker ?? null;
let queue: Pending[] = g.__coreQueue ?? [];
const keep = () => { g.__coreWorker = worker; g.__coreQueue = queue; };

function fail(err: Error) {
  const q = queue;
  queue = [];
  worker = null;
  keep();
  for (const p of q) { clearTimeout(p.timer); p.reject(err); }
}

function startWorker(): ChildProcessWithoutNullStreams {
  const w = spawn(PYTHON, ['-m', 'training', 'view', '--serve'], { cwd: REPO_ROOT, stdio: ['pipe', 'pipe', 'pipe'] });
  w.stderr.on('data', (b: Buffer) => process.stderr.write(`[core] ${b}`));
  w.on('error', (e) => { if (worker === w) fail(e); });
  w.on('exit', (code) => { if (worker === w) fail(new Error(`worker exited (${code})`)); });
  createInterface({ input: w.stdout, crlfDelay: Infinity }).on('line', (line) => {
    const p = queue.shift();
    if (!p) return;
    clearTimeout(p.timer);
    let msg: { ok?: boolean; data?: unknown; error?: string; restart?: boolean };
    try { msg = JSON.parse(line); } catch (e) { p.reject(e as Error); return; }
    if (msg.restart) {
      // code changed: worker exits after this line; resend everything still queued to a fresh one
      const rest = [p, ...queue];
      queue = [];
      worker = null;
      keep();
      w.stdin.end();
      for (const r of rest) send(r);
      return;
    }
    if (msg.ok) p.resolve(msg.data); else p.reject(new ViewError(msg.error ?? 'view failed'));
  });
  return w;
}

function send(p: Pending) {
  if (!worker) worker = startWorker();
  queue.push(p);
  keep();
  worker.stdin.write(p.line + '\n');
}

function viaWorker(name: string, params: Record<string, string>): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const p: Pending = {
      line: JSON.stringify({ name, params }), resolve, reject,
      timer: setTimeout(() => { worker?.kill(); }, TIMEOUT_MS),
    };
    send(p);
  });
}

function viaCli(args: string[]): Promise<unknown> {
  return new Promise((resolve, reject) => {
    execFile(PYTHON, ['-m', 'training', ...args], { cwd: REPO_ROOT, encoding: 'utf-8', maxBuffer: 32 * 1024 * 1024 },
      (err, out) => {
        if (err) return reject(err);
        try { resolve(JSON.parse(out)); } catch (e) { reject(e as Error); }
      });
  });
}

// One JSON payload per screen: training/views/<name>.py. Types for each payload live next to the screen.
export async function coreView<T>(name: string, params: Record<string, string | number | undefined | null> = {}, fallback: T): Promise<T> {
  const p: Record<string, string> = {};
  for (const [k, v] of Object.entries(params)) if (v != null && v !== '') p[k] = String(v);
  try {
    return (await viaWorker(name, p)) as T;
  } catch (err) {
    if (err instanceof ViewError) {
      console.error(`[core] view ${name} failed:`, err.message);
      return fallback;
    }
    console.error(`[core] worker view ${name} failed, falling back to CLI:`, (err as Error).message);
  }
  const args = ['view', name];
  for (const [k, v] of Object.entries(p)) args.push(`--${k}`, v);
  try {
    return (await viaCli(args)) as T;
  } catch (err) {
    console.error(`[core] python -m training ${args.join(' ')} failed:`, (err as Error).message);
    return fallback;
  }
}

export interface ShellData { lastActivity: string | null; lastMetricsDay: string | null; dbOk: boolean; today: string; }
export function coreShell(): Promise<ShellData> {
  return coreView<ShellData>('shell', {}, { lastActivity: null, lastMetricsDay: null, dbOk: false, today: new Date().toISOString().slice(0, 10) });
}
