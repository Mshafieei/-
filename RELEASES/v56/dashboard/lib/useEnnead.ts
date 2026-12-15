'use client';

// Polls /api/state every 2500 ms (relative URL only).
// - On success: keeps the tree mounted, updates panels in place, blinks the pulse dot.
// - On failure / stale payload: shows the red «قطع» badge and keeps the last good data.
//
// v4.2 (SILENCE-FIX D1) — SELF-HEAL: the backend exposes an idempotent
// /api/engine/ensure that (re)spawns the ENNEAD supervisor, but NOTHING
// ever called it — after every sandbox recycle the engine stayed dead until
// a human curled the route. The poller now calls ensure itself: once ~3s
// after mount if no good poll has landed yet (covers the "engine was never
// started" case) and then on every failed/stale poll, throttled to at most
// one call per 30s so a dead backend is not hammered. The call is
// fire-and-forget with its own catch — ensure failures just surface as the
// normal «قطع» badge.
//
// Hang-proof polling (v2.1 — fixes the frozen «در حال اتصال به موتور…» screen):
//   1. Every fetch carries an AbortController with a hard 5s timeout, so a request
//      that never settles (mobile LTE drop mid-response, proxy stall, …) is aborted,
//      lands in catch and ALWAYS releases the in-flight guard in `finally`.
//   2. Belt-and-braces: the guard itself is timestamped — if a tick somehow stayed
//      "in flight" for more than 9s, the next tick force-recovers instead of
//      skipping forever (the original freeze bug).
//   3. Watchdog (v2.1): if NOT A SINGLE successful poll lands within 20s of mount,
//      the page reloads itself (max once per 60s, guarded by sessionStorage) —
//      guarantees recovery from any client-side state we did not predict.

import { useEffect, useRef, useState } from 'react';
import type { EnneadState } from './types';

/** Dashboard build marker — shown in the header so users can verify the fixed bundle. */
export const DASH_VERSION = 'v5.3';

export interface EnneadPoll {
  data: EnneadState | null;
  stale: boolean;
  lastError: string | null;
  pulseAt: number;
  polls: number;
}

const POLL_MS = 2500;
const FETCH_TIMEOUT_MS = 5000;
const GUARD_STALE_MS = 9000;
const ENSURE_THROTTLE_MS = 30_000;
const ENSURE_MOUNT_DELAY_MS = 3_000;

export function useEnneadState(): EnneadPoll {
  const [data, setData] = useState<EnneadState | null>(null);
  const [stale, setStale] = useState(false);
  const [lastError, setLastError] = useState<string | null>(null);
  const [pulseAt, setPulseAt] = useState(0);
  const [polls, setPolls] = useState(0);
  const inFlight = useRef(false);
  const inFlightSince = useRef(0);
  const firstOkAt = useRef(0);
  const lastEnsureAt = useRef(0);
  const ensureInFlight = useRef(false);

  // ---- self-heal: ask the backend to (re)spawn the engine --------------------
  // Throttled + deduped; never throws into the render path.
  const ensureEngine = () => {
    const now = Date.now();
    if (ensureInFlight.current) return;
    if (now - lastEnsureAt.current < ENSURE_THROTTLE_MS) return;
    lastEnsureAt.current = now;
    ensureInFlight.current = true;
    fetch('/api/engine/ensure', { cache: 'no-store' })
      .catch(() => { /* surfaced by the normal poll error path */ })
      .finally(() => { ensureInFlight.current = false; });
  };

  // Cover the "engine was never started / died between page loads" case:
  // if no good poll lands within ~3s of mount, ask once.
  useEffect(() => {
    const t = setTimeout(() => {
      if (firstOkAt.current === 0) ensureEngine();
    }, ENSURE_MOUNT_DELAY_MS);
    return () => clearTimeout(t);
  }, []);

  // ---- watchdog: self-heal a page that never received its first poll ----
  // v2.2 (AUDIT-4d F3): reloads are CAPPED (max 2 per session) — the old
  // loop reloaded forever every ~60s while the ENNEAD engine was down,
  // resetting tab selection and making the VRC tab unreachable.
  useEffect(() => {
    const mountedAt = Date.now();
    const WD_KEY = 'ennead_wd_reload';
    const iv = setInterval(() => {
      if (firstOkAt.current > 0) {
        clearInterval(iv); // healthy — stop watching
        return;
      }
      if (Date.now() - mountedAt < 20000) return; // grace period
      let count = 0;
      let last = 0;
      try {
        const raw = sessionStorage.getItem(WD_KEY) ?? '';
        [count, last] = raw.split(',').map((x) => Number(x) || 0);
      } catch { /* storage blocked — still safe to reload, capped */ }
      if (Date.now() - last < 60000) return; // loop guard: max 1 reload / 60s
      if (count >= 2) return; // cap: never reload-loop a dead engine forever
      try {
        sessionStorage.setItem(WD_KEY, `${count + 1},${Date.now()}`);
      } catch { /* ignore */ }
      window.location.reload();
    }, 2500);
    return () => clearInterval(iv);
  }, []);

  useEffect(() => {
    let alive = true;

    const tick = async () => {
      const now = Date.now();
      // Skip only if a healthy tick is already running; force-recover after GUARD_STALE_MS.
      if (inFlight.current && now - inFlightSince.current < GUARD_STALE_MS) return;
      inFlight.current = true;
      inFlightSince.current = now;

      const ctrl = new AbortController();
      const killer = setTimeout(() => ctrl.abort(), FETCH_TIMEOUT_MS);

      try {
        const res = await fetch('/api/state', { cache: 'no-store', signal: ctrl.signal });
        const json: unknown = await res.json().catch(() => null);
        if (!alive) return;
        const bad = !res.ok || !json || typeof json !== 'object'
          || Boolean((json as { stale?: unknown }).stale)
          || Boolean((json as { error?: unknown }).error);
        if (bad) {
          setStale(true);
          const err = (json as { error?: unknown } | null);
          setLastError(err?.error ? String(err.error) : `HTTP ${res.status}`);
          ensureEngine(); // v4.2: stale/error poll -> revive the engine
          return;
        }
        setStale(false);
        setLastError(null);
        if (firstOkAt.current === 0) firstOkAt.current = Date.now();
        setData(json as EnneadState);
        setPulseAt(Date.now());
      } catch (e) {
        if (alive) {
          setStale(true);
          setLastError(e instanceof Error ? e.message : String(e));
          ensureEngine(); // v4.2: fetch failure -> revive the engine
        }
      } finally {
        clearTimeout(killer);
        inFlight.current = false;
        if (alive) setPolls((c) => c + 1);
      }
    };

    void tick();
    const iv = setInterval(() => { void tick(); }, POLL_MS);
    return () => {
      alive = false;
      clearInterval(iv);
    };
  }, []);

  return { data, stale, lastError, pulseAt, polls };
}
