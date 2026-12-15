import { NextResponse } from "next/server";
import { execFile } from "child_process";
import { promises as fs } from "fs";
import path from "path";
import { engineAlive, purgePycache } from "@/lib/engine-alive";

export const dynamic = "force-dynamic";

/**
 * VRC-SCALP GUARDIAN AGENT (v1.8.0) — one call, full self-healing + health.
 *
 * GET/POST /api/engine/guardian:
 *   1. ENSURE   — spawn any engine whose state JSON is stale > 90 s (the
 *      same spawn logic as /api/engine/ensure; the guardian is the
 *      superset).  Every dashboard visit and every cron tick can call this.
 *   2. HEALTH   — per engine: alive, version, equity, position, stand-down
 *      latch, EV oracle state, calibration ratio, and the v1.8.0 gate
 *      activity (counter_drift / flow_against / entry_gap / standdown /
 *      stop_ratcheted / scratch_not_paying counts) read from the tail of
 *      each log.
 *   3. VERDICT  — ok / degraded / critical with the reason string (a
 *      stale engine that failed to respawn, an error storm in the log).
 *
 * The guardian never places orders, never edits code, never clears halts —
 * it can only bring engine processes back and report the truth.
 */

const REALDATA = "/home/z/my-project/realdata"; // v1.9.7 (R1 finding 5): absolute — process.cwd()-derived paths silently no-op if Next starts elsewhere
const PY = "/home/z/.venv/bin/python3";

const ENGINES = [
  { profile: "honest", symbol: "BTCUSDT", venue: "bybit" },
  { profile: "honest", symbol: "SOLUSDT", venue: "bybit" },
  { profile: "honest", symbol: "DOGEUSDT", venue: "bybit" },
  { profile: "exectest", symbol: "BTCUSDT", venue: "bybit", resetHalt: true },
];

// v1.8.0 gate/mechanism events counted in the log tail (last 800 lines)
const TRACKED_EVENTS = [
  "counter_drift",
  "flow_against",
  "entry_gap",
  "standdown",
  "standdown_armed",
  "stop_ratcheted",
  "scratch_not_paying",
  "protected_scratch",
  "error",
  "STALE_FEED",
] as const;

async function stateFresh(p: string): Promise<boolean> {
  try {
    const st = await fs.stat(p);
    return Date.now() - st.mtimeMs < 90_000;
  } catch {
    return false;
  }
}

async function spawnEngine(
  profile: string,
  symbol: string,
  venue: string,
  resetHalt = false,
) {
  // v1.9.6 (PYC fix): never trust transplanted bytecode. The sandbox's
  // snapshot/restore + boot-time topup can re-plant stale-but-mtime-valid
  // __pycache__ .pyc files under vrc_scalp/ — the v1.3.0 maker_fee_bps
  // crash loops ran CORRECT source through ANCIENT cached bytecode. Purge
  // every __pycache__ before spawning (best-effort) and set
  // PYTHONDONTWRITEBYTECODE=1 so engines never write new .pyc files a
  // future sandbox restore could re-plant. The engine-side v1.9.5
  // pyc-canary in paper_live.py remains the belt-and-braces.
  // v1.9.7 (R1 finding 5): purge root is absolute (cwd-independent).
  await purgePycache("/home/z/my-project/vrc_scalp");
  const out = await fs.open(
    path.join(REALDATA, "state", `run_${profile}_${symbol}.out`),
    "a",
  );
  const args = [
    path.join(REALDATA, "paper_live.py"),
    "--symbol",
    symbol,
    "--profile",
    profile,
    "--venue",
    venue,
    "--equity",
    "10000",
  ];
  if (resetHalt) args.push("--reset-halt");
  const child = execFile(
    PY,
    args,
    {
      cwd: REALDATA,
      detached: true,
      stdio: ["ignore", out.fd, out.fd],
      env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" },
    },
    (err) => {
      if (err)
        // v1.9.7 (R1 finding 6): a rejected fs.appendFile here would crash
        // the Next server on ENOSPC/EBADF — swallow it, logging is best-effort.
        void fs
          .appendFile(
            path.join(REALDATA, "state", `run_${profile}_${symbol}.out`),
            `\n[guardian] engine exited: ${err}\n`,
          )
          .catch(() => {});
    },
  );
  child.unref();
  await out.close();
}

async function readJson(p: string) {
  try {
    return JSON.parse(await fs.readFile(p, "utf8"));
  } catch {
    return null;
  }
}

async function logTailCounts(p: string, lines = 800) {
  const counts: Record<string, number> = {};
  for (const ev of TRACKED_EVENTS) counts[ev] = 0;
  try {
    const txt = await fs.readFile(p, "utf8");
    const tail = txt.slice(-400_000); // bounded read of the tail
    let rows = tail.split("\n").filter(Boolean).slice(-lines);
    // v1.8.0: errors count only AFTER the last engine restart ("start"
    // event) — the append-only log keeps yesterday's (already fixed) bug
    // eras in the tail forever; they must not cry "error storm" eternally.
    const lastStart = rows.findLastIndex(
      (l) => l.includes('"ev": "start"') || l.includes('"ev": "resume"'),
    );
    if (lastStart >= 0) rows = rows.slice(lastStart);
    for (const line of rows) {
      for (const ev of TRACKED_EVENTS) {
        if (line.includes(`"ev": "${ev}"`)) counts[ev]++;
      }
    }
  } catch {
    /* no log yet */
  }
  return counts;
}

export async function GET() {
  const t0 = Date.now();
  const engines: Record<string, unknown> = {};
  let spawned = 0;
  let deadAfterSpawn = 0;

  // v1.9.5 (GUARDIAN-RACE fix): the old flow checked state freshness just
  // 1.5 s after spawn, but a cold engine needs ~25-60 s to connect the
  // websocket, collect its 30-quote warmup and write the first state JSON —
  // so EVERY real respawn was mis-reported as "failed to respawn"
  // (false criticals on 2026-12-06/07, twice verified as false alarms by
  // /proc).  Phase 1 spawns ALL stale engines first; phase 2 then polls
  // (2 s cadence) for each one to come up.  v1.9.6 hardens the poll:
  // (a) the old 45 s cap was SHORTER than the documented 25-60 s
  // worst-case cold start (four simultaneous pandas imports under CPU
  // contention, or Bybit 429 backoff with 12 s retry sleeps, can exceed
  // it) — now 90 s; (b) the poll watched only the state file, never the
  // process table, so a slow-but-booting engine could be misjudged dead
  // — an engine now leaves the pending set as soon as EITHER its state
  // JSON goes fresh OR its process shows up in /proc (engineAlive).
  // Only "no process AND no fresh state at the deadline" is a true
  // respawn failure.  engines hold an exclusive flock on
  // state/{base}.lock, so a spawn racing a live-but-slow engine is
  // harmless (the dupe exits).
  const spawnedEngines: { base: string; profile: string; symbol: string }[] =
    [];
  for (const { profile, symbol, venue, resetHalt } of ENGINES) {
    const base = `${profile}_${symbol}`;
    const statePath = path.join(REALDATA, "state", `${base}.json`);
    if (!(await stateFresh(statePath))) {
      try {
        await spawnEngine(profile, symbol, venue, resetHalt);
        spawned++;
        spawnedEngines.push({ base, profile, symbol });
      } catch {
        deadAfterSpawn++;
      }
    }
  }

  if (spawnedEngines.length > 0) {
    const pending = new Set(spawnedEngines);
    const deadline = Date.now() + 90_000;
    while (pending.size > 0 && Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, 2_000));
      for (const eng of [...pending]) {
        const st = path.join(REALDATA, "state", `${eng.base}.json`);
        // up = fresh state JSON OR a live process in /proc
        if (
          (await stateFresh(st)) ||
          (await engineAlive(eng.profile, eng.symbol)).alive
        ) {
          pending.delete(eng);
        }
      }
    }
    deadAfterSpawn += pending.size;
  }

  for (const { profile, symbol } of ENGINES) {
    const base = `${profile}_${symbol}`;
    const statePath = path.join(REALDATA, "state", `${base}.json`);
    const logPath = path.join(REALDATA, "state", `${base}_log.jsonl`);

    const fresh = await stateFresh(statePath);
    // v1.9.6: process-table liveness (engineAlive /proc scan) alongside
    // the existing fields. `alive` keeps its original mtime-based meaning
    // so the verdict thresholds are unchanged.
    const { alive: aliveProc } = await engineAlive(profile, symbol);
    const st = await readJson(statePath);
    const eng = st?.engine ?? {};
    const oracle = eng?.race_oracle ?? { n_ring: 0 };
    const counts = await logTailCounts(logPath);

    engines[base] = {
      alive: fresh,
      alive_proc: aliveProc,
      version: st?.version ?? null,
      equity: st?.paper?.equity ?? null,
      booked_equity: st?.paper?.booked_equity ?? null,
      start_equity: st?.start_equity ?? 10000,
      n_trades: st?.paper?.n_trades ?? 0,
      in_position: !!st?.paper?.position,
      halted: eng?.halted ?? false,
      consecutive_losses: eng?.consecutive_losses ?? 0,
      standdown_until: eng?.standdown_until ?? null,
      vol_lockout_until: eng?.vol_lockout_until ?? null,
      calibration: eng?.calibration ?? null,
      ev_oracle: oracle,
      feed_ok: st?.feed?.ok ?? false,
      v180_gate_events: counts,
    };
  }

  const stale = Object.entries(engines).filter(
    ([, e]) => !(e as Record<string, unknown>).alive,
  );
  const errorStorms = Object.entries(engines).filter(([, e]) => {
    const x = e as Record<string, unknown>;
    return ((x.v180_gate_events as Record<string, number>)?.error ?? 0) > 5;
  });

  // v1.9.7 (R1 finding 2): an error storm is NOT "ok" — fold it into the
  // verdict (storm-only case reports degraded; dead engines stay critical;
  // the reason string still names the storming engines).
  const ok = stale.length === 0 && deadAfterSpawn === 0 &&
    errorStorms.length === 0;
  const verdict = ok ? "ok" : deadAfterSpawn > 0 ? "critical" : "degraded";
  const reason =
    (ok
      ? "all engines alive"
      : `stale engines: ${stale.map(([k]) => k).join(", ")}` +
        (deadAfterSpawn > 0 ? `; failed to respawn: ${deadAfterSpawn}` : "")) +
    (errorStorms.length > 0
      ? `; error storms: ${errorStorms.map(([k]) => k).join(", ")}`
      : "");

  return NextResponse.json({
    ok,
    verdict,
    reason,
    spawned,
    took_ms: Date.now() - t0,
    engines,
  });
}

export async function POST() {
  return GET();
}
