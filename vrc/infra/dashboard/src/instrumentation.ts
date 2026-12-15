/**
 * VRC-SCALP resident watchdog (v1.9.5).
 *
 * Why: the sandbox suspends between guardian cron ticks / user visits, and
 * engine processes die on suspension.  Whoever wakes the machine (cron
 * tick, dashboard visit, dev session) gets engines back via the guardian
 * endpoint — but during long ACTIVE windows nothing re-checked, so an
 * engine that crashed mid-session stayed dead for hours.  This watchdog
 * lives inside the Next.js server process (which the sandbox itself
 * revives), calls /api/engine/guardian every 10 minutes, and the guardian
 * spawns any engine whose state JSON is stale > 90 s.  Fire-and-forget:
 * the engine-side flock on state/{base}.lock makes overlapping guardian
 * calls structurally harmless (a dupe spawn exits without touching
 * shared state).
 */
export async function register() {
  // skip the edge bundling pass only; run for node and for dev (where
  // NEXT_RUNTIME can be undefined at this point)
  if (process.env.NEXT_RUNTIME === "edge") return;

  const g = globalThis as unknown as { __vrcWatchdog?: boolean };
  if (g.__vrcWatchdog) return; // dev HMR must not stack intervals
  g.__vrcWatchdog = true;
  console.log("[vrc-watchdog] instrumentation loaded — guardian every 10 min");

  const tick = async () => {
    try {
      await fetch("http://localhost:3000/api/engine/guardian", {
        cache: "no-store",
      });
    } catch {
      /* server still booting or transient — next tick retries */
    }
  };

  setTimeout(() => void tick(), 30_000); // first check 30 s after boot
  setInterval(() => void tick(), 10 * 60 * 1000); // then every 10 min
}
