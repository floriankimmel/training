// Adapter to the Python domain core (docs/adr/0001-python-domain-core-cli-bridge.md).
// One `python -m training view <screen> --json` call per page load; no domain rules live here.
import { execFileSync } from 'node:child_process';
import { repoPath, REPO_ROOT } from './repo';

function runCore<T>(args: string[], fallback: T): T {
  try {
    const out = execFileSync(repoPath('db', '.venv', 'bin', 'python'), ['-m', 'training', ...args], {
      cwd: REPO_ROOT,
      encoding: 'utf-8',
      maxBuffer: 32 * 1024 * 1024,
    });
    return JSON.parse(out) as T;
  } catch (err) {
    console.error(`[core] python -m training ${args.join(' ')} failed:`, (err as Error).message);
    return fallback;
  }
}

// One JSON payload per screen: `python -m training view <name> --key value` (training/view.py).
// Types for each payload live next to the screen that renders it.
export function coreView<T>(name: string, params: Record<string, string | number | undefined | null> = {}, fallback: T): T {
  const args = ['view', name];
  for (const [k, v] of Object.entries(params)) if (v != null && v !== '') args.push(`--${k}`, String(v));
  return runCore(args, fallback);
}

export interface ShellData { lastActivity: string | null; lastMetricsDay: string | null; dbOk: boolean; today: string; }
export function coreShell(): ShellData {
  return coreView<ShellData>('shell', {}, { lastActivity: null, lastMetricsDay: null, dbOk: false, today: new Date().toISOString().slice(0, 10) });
}
