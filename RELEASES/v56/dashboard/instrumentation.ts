// stack-reviver (v4.3 REVIVE-FIX, r2) — one fetch-only timer per server boot.
//
// WHY THIS DESIGN (r2): the first cut statically imported node:child_process
// here. instrumentation.ts is compiled for BOTH the node and the edge
// runtimes; the edge pass choked on that import ("Ecmascript file had an
// error") and took the whole CLIENT bundle down with it — the page served
// its SSR shell and never hydrated: zero fetches, dead buttons, the eternal
// «در حال اتصال به موتور…» card. This file now uses ONLY web APIs; the
// actual process spawning lives in nodejs-runtime route handlers, where
// child_process is safe (same as /api/engine/ensure).
//
// Cadence: first tick 30 s after boot (let the server settle), then every
// 10 min for the lifetime of this process. Fire-and-forget — a failed tick
// just retries on the next one. Both endpoints are idempotent:
//   /api/engine/ensure -> ENNEAD supervisor respawned if dead/stale
//   /api/engine/vrc    -> bun watchdog + the 4 VRC paper engines ensured
export async function register() {
  // skip the edge bundling pass only; run for node and for dev (where
  // NEXT_RUNTIME can be undefined at this point)
  if (process.env.NEXT_RUNTIME === 'edge') return;

  const g = globalThis as unknown as { __stackReviver?: boolean };
  if (g.__stackReviver) return; // dev HMR must not stack revivers
  g.__stackReviver = true;
  console.log('[stack-reviver] armed — ENNEAD + VRC kept alive, first tick in 30s');

  const tick = async () => {
    for (const url of [
      'http://127.0.0.1:3000/api/engine/ensure',
      'http://127.0.0.1:3000/api/engine/vrc',
    ]) {
      try {
        await fetch(url, { cache: 'no-store', signal: AbortSignal.timeout(240_000) });
      } catch {
        /* server still booting or transient — the next tick retries */
      }
    }
  };
  setTimeout(() => void tick(), 30_000); // first check 30 s after boot
  setInterval(() => void tick(), 10 * 60_000); // then every 10 min
}
