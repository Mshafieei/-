// GET /api/engine/ensure — idempotent auto-restart for the ENNEAD engine.
//
// v4.0 (DEBUG-W2 D3): ENNEAD had ZERO auto-restart. A sandbox recycle
// SIGKILLs the supervisor and nothing ever brought it back (root cause of
// the 19h outage on 2026-12-09). This route:
//   1. reads the pid file and verifies /proc/<pid>/cmdline really is a
//      run_live process (a recycled PID must not false-positive);
//   2. if alive  -> { alive: true, started: false };
//   3. if dead   -> spawns `python3 -m ennead.tools.run_live` detached
//      (setsid, unref) exactly like scripts/ennead-live-start.sh, then
//      polls the state file until it is fresh again (max ~40s);
//   4. in-flight dedupe: a second call while one ensure is running just
//      waits for the first one.
//
// The run_live supervisor itself holds an exclusive flock on
// ennead/live/state.lock, so even a race between two spawns cannot start
// two engines.

import { stat } from 'node:fs/promises';
import { existsSync, readFileSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const BASE = '/home/z/my-project';
const PID_PATH = `${BASE}/ennead/live/engine.pid`;
const STATE_PATH = `${BASE}/ennead/live/state.json`;
const PY = '/usr/bin/python3';
const SYMBOLS = 'BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT,DOGEUSDT';
const FRESH_MS = 20_000;

const NO_STORE = { 'Cache-Control': 'no-store' } as const;

let inFlight: Promise<{ alive: boolean; started: boolean; note?: string }> | null = null;

function supervisorAlive(): boolean {
  try {
    if (!existsSync(PID_PATH)) return false;
    const pid = Number.parseInt(readFileSync(PID_PATH, 'utf8').trim(), 10);
    if (!Number.isFinite(pid) || pid <= 1) return false;
    const cmdline = readFileSync(`/proc/${pid}/cmdline`, 'utf8');
    return cmdline.includes('run_live');
  } catch {
    return false;
  }
}

async function stateFresh(): Promise<boolean> {
  try {
    const st = await stat(STATE_PATH);
    return Date.now() - st.mtimeMs <= FRESH_MS;
  } catch {
    return false;
  }
}

async function ensureEngine(): Promise<{ alive: boolean; started: boolean; note?: string }> {
  if (supervisorAlive() && (await stateFresh())) {
    return { alive: true, started: false };
  }
  // Not alive (or stale): (re)spawn the supervisor.
  const child = spawn(
    PY,
    [
      '-X', 'faulthandler',
      '-m', 'ennead.tools.run_live',
      '--symbols', SYMBOLS,
      '--interval', '1m',
      '--warmup', '350',
      '--poll', '12',
      '--state', STATE_PATH,
    ],
    {
      cwd: BASE,
      detached: true,
      stdio: ['ignore', 'ignore', 'ignore'],
      env: { ...process.env, PYTHONUNBUFFERED: '1', PYTHONDONTWRITEBYTECODE: '1' },
    },
  );
  child.unref();
  // Poll until the state file is fresh (warm-up burst writes within ~10s).
  for (let i = 0; i < 20; i++) {
    await new Promise((r) => setTimeout(r, 2000));
    if (supervisorAlive() && (await stateFresh())) {
      return { alive: true, started: true };
    }
  }
  const alive = supervisorAlive();
  return {
    alive,
    started: alive,
    note: alive
      ? 'spawned but state file still not fresh (warming up?)'
      : 'spawn failed — check ennead/live/engine.log',
  };
}

export async function GET() {
  if (!inFlight) {
    inFlight = ensureEngine().finally(() => {
      inFlight = null;
    });
  }
  const result = await inFlight;
  return NextResponse.json(result, { headers: NO_STORE });
}
