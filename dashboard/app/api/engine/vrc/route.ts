// GET /api/engine/vrc — idempotent keeper for the VRC side of the stack.
//
// Ensures the bun engine-watchdog (127.0.0.1:3011) is up — spawning
// ensure_engines.sh detached when its healthz fails — and otherwise asks
// the watchdog directly for an /ensure pass over the 4 paper engines.
// ensure_engines.sh is itself idempotent and additionally handles
// engine-host/state redeployment after a sandbox restore.
//
// Runs in the nodejs runtime: child_process is safe HERE (route handlers
// are compiled for their declared runtime only), unlike in
// instrumentation.ts which is also compiled for edge.
import { spawn } from 'node:child_process';
import { NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const NO_STORE = { 'Cache-Control': 'no-store' } as const;

async function watchdogHealthy(): Promise<boolean> {
  try {
    const res = await fetch('http://127.0.0.1:3011/healthz', {
      cache: 'no-store',
      signal: AbortSignal.timeout(3_000),
    });
    return (await res.text()).trim() === 'ok';
  } catch {
    return false;
  }
}

export async function GET() {
  let watchdogSpawned = false;
  if (!(await watchdogHealthy())) {
    // Detached, exactly like a manual `bash ensure_engines.sh`: the script
    // starts the watchdog on :3011 AND runs one /ensure pass itself, so no
    // second call is needed on this path.
    const child = spawn('/bin/bash', ['/home/z/my-project/ensure_engines.sh'], {
      detached: true,
      stdio: ['ignore', 'ignore', 'ignore'],
      env: {
        ...process.env,
        PATH: `/usr/local/bin:/usr/bin:/bin:/usr/sbin:${process.env.PATH ?? ''}`,
      },
    });
    child.unref();
    watchdogSpawned = true;
  } else {
    try {
      // just a nudge — the watchdog's own 60s tick does the real keeping;
      // never let this fetch hold a keeper tick for long
      await fetch('http://127.0.0.1:3011/ensure', {
        cache: 'no-store',
        signal: AbortSignal.timeout(30_000),
      });
    } catch {
      /* surfaced by the next keeper tick */
    }
  }
  return NextResponse.json({ ok: true, watchdog_spawned: watchdogSpawned }, { headers: NO_STORE });
}
