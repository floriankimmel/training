import type { APIRoute } from 'astro';
import { execFileSync, spawn } from 'node:child_process';
import { existsSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

import { ATHLETE_ROOT, MIRROR, REPO_ROOT as CWD } from '../../lib/repo';
const PY = join(CWD, 'db/.venv/bin/python');
// .fit export folder from athlete/config.toml (data.fit_dir), resolved by the Python core.
const HEALTHFIT = (() => {
  try {
    return execFileSync(PY, ['-m', 'training', 'config', 'data.fit_dir'], { cwd: CWD, encoding: 'utf-8' }).trim();
  } catch {
    return '';
  }
})();

type Result = { code: number; stdout: string; stderr: string };

function run(cmd: string, args: string[], cwd = CWD): Promise<Result> {
  return new Promise((resolve) => {
    const child = spawn(cmd, args, {
      cwd,
      env: {
        ...process.env,
        PATH: `${process.env.PATH}:/usr/local/bin:/opt/homebrew/bin`,
        // Background job: never prompt (no tty), fail fast instead.
        GIT_TERMINAL_PROMPT: '0',
        GIT_SSH_COMMAND: 'ssh -o BatchMode=yes',
      },
      stdio: ['pipe', 'pipe', 'pipe'],
      timeout: 120000,
    });
    let stdout = '';
    let stderr = '';
    child.stdout.on('data', (c: Buffer) => { stdout += c.toString(); });
    child.stderr.on('data', (c: Buffer) => { stderr += c.toString(); });
    child.on('close', (code) => resolve({ code: code ?? 1, stdout, stderr }));
    child.on('error', (err) => resolve({ code: 1, stdout, stderr: err.message }));
    child.stdin.end();
  });
}

const git = (args: string[]) => run('git', args, ATHLETE_ROOT);  // data commits live in the athlete repo

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

// HealthFit .fit files for the last `days` calendar days (for feedback-triggered imports).
function recentFitFiles(days: number): string[] {
  if (!HEALTHFIT || !existsSync(HEALTHFIT)) return [];
  const wanted = new Set<string>();
  for (let i = 0; i < days; i++) {
    const d = new Date();
    d.setDate(d.getDate() - i);
    wanted.add(d.toISOString().slice(0, 10));
  }
  return readdirSync(HEALTHFIT)
    .filter((f) => f.endsWith('.fit') && wanted.has(f.slice(0, 10)))
    .map((f) => join(HEALTHFIT, f));
}

// One sync at a time per server: every open tab and every page load fires a sync, and two
// concurrent git runs raced each other and lost uncommitted work. Bursts reuse the last result.
let inflight: Promise<Response> | null = null;
let last: { at: number; body: unknown } | null = null;
const MIN_GAP_MS = 20 * 1000;

export const POST: APIRoute = async () => {
  if (last && Date.now() - last.at < MIN_GAP_MS) return json(last.body);
  if (!inflight) {
    inflight = syncRepo().finally(() => { inflight = null; });
  }
  return (await inflight).clone();
};

async function syncRepo(): Promise<Response> {
  const res = await doSync();
  last = { at: Date.now(), body: await res.clone().json() };
  return res;
}

async function doSync(): Promise<Response> {
  const steps: string[] = [];

  // Only sync the main checkout on branch main: pull/push on a feature branch or worktree
  // would push the branch to origin/main.
  if (MIRROR) return json({ ok: true, changed: false, skipped: true, steps: ['skipped: mirror (make deploy)'] });
  const branch = (await git(['rev-parse', '--abbrev-ref', 'HEAD'])).stdout.trim();
  if (branch !== 'main') return json({ ok: true, changed: false, skipped: true, steps: [`skipped: branch ${branch}`] });

  // 0. Old HEAD
  const oldHead = (await git(['rev-parse', 'HEAD'])).stdout.trim();

  // 1. Never stash: uncommitted work stays in the worktree. ff-only pull refuses (no data loss)
  // if incoming commits touch dirty files; rebase only runs on a clean tree.
  const dirty = (await git(['status', '--porcelain'])).stdout.trim().length > 0;

  // 2. Fetch + pull (ff-only, fall back to rebase). SSH auth via agent, no prompt.
  const fetch = await git(['fetch', 'origin']);
  if (fetch.code !== 0) {
    // Not fatal (offline/auth). Report as skipped, not error.
    return json({ ok: true, changed: false, skipped: true, reason: 'fetch failed (offline/auth?)', detail: fetch.stderr.trim() });
  }

  const pull = await git(['pull', '--ff-only']);
  if (pull.code !== 0) {
    if (dirty) {
      return json({ ok: true, changed: false, skipped: true, reason: 'dirty worktree, pull not fast-forward', detail: pull.stderr.trim() });
    }
    // Diverged → try rebase
    const rebase = await git(['rebase', 'origin/main']);
    if (rebase.code !== 0) {
      await git(['rebase', '--abort']);
      return json({ ok: false, changed: false, error: `pull/rebase failed: ${(pull.stderr || rebase.stderr).trim()}` }, 500);
    }
    steps.push('rebased onto origin/main');
  }

  // 3b. Local commits not on origin → push (after rebase, so it fast-forwards).
  const ahead = parseInt((await git(['rev-list', '--count', 'origin/main..HEAD'])).stdout.trim()) || 0;
  let pushed = 0;
  if (ahead > 0) {
    const push = await git(['push', 'origin', 'HEAD:main']);
    if (push.code !== 0) {
      return json({ ok: false, changed: false, error: `push failed: ${push.stderr.trim()}`, steps }, 500);
    }
    pushed = ahead;
    steps.push(`pushed ${ahead} commit(s)`);
  }

  // 4. What changed between old and new HEAD?
  const newHead = (await git(['rev-parse', 'HEAD'])).stdout.trim();
  if (newHead === oldHead) {
    return json({ ok: true, changed: false, pushed, steps });
  }

  const diff = await git(['diff', '--name-only', `${oldHead}..${newHead}`]);
  const files = diff.stdout.split('\n').map((f) => f.trim()).filter(Boolean);
  const metricsChanged = files.some((f) => f.startsWith('metrics/') && f.endsWith('.md'));
  const feedbackChanged = files.some((f) => f.startsWith('feedback/') && f.endsWith('.md'));

  const imported: string[] = [];

  // 5a. Metrics commit → import metrics into DuckDB
  if (metricsChanged) {
    const r = await run(PY, [join(CWD, 'db/import_metrics.py')]);
    imported.push(`metrics: ${r.code === 0 ? 'ok' : 'FAIL ' + r.stderr.trim()}`);
  }

  // 5b. Feedback commit → import recent HealthFit activities into DuckDB
  if (feedbackChanged) {
    const fits = recentFitFiles(14);
    if (fits.length > 0) {
      const r = await run(PY, [join(CWD, 'db/import_all.py'), ...fits, '--no-metrics']);
      imported.push(`activities: ${r.code === 0 ? 'ok' : 'FAIL ' + r.stderr.trim()}`);
    } else {
      imported.push('activities: no recent .fit files');
    }
  }

  return json({
    ok: true,
    changed: true,
    reload: metricsChanged || feedbackChanged || files.some((f) => f.startsWith('trainings/')),
    files,
    imported,
    pushed,
    steps,
  });
}
