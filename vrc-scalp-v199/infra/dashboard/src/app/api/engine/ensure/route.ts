import { NextResponse } from "next/server";
import { execFile } from "child_process";
import { promises as fs } from "fs";
import path from "path";
import { engineAlive, purgePycache } from "@/lib/engine-alive";

export const dynamic = "force-dynamic";

const REALDATA = path.join(process.cwd(), "realdata");
const PY = "/home/z/.venv/bin/python3";   // absolute: the dev server's PATH
                                           // may not include the venv

// VRC-SCALP v1.5.0 engine set: honest production gates on 3 symbols
// (validated live-tradeable vol classes) + the exectest diagnostic.
// Every engine is an independent $10,000 paper account.
// v1.5.0 (autopsy R-1): exectest spawns with --reset-halt so a persisted
// daily-loss halt can never zombie the diagnostic — it must KEEP TRADING
// through losing streaks (halts are off in its risk config too).
const ENGINES = [
  { profile: "honest", symbol: "BTCUSDT", venue: "bybit" },
  { profile: "honest", symbol: "SOLUSDT", venue: "bybit" },
  { profile: "honest", symbol: "DOGEUSDT", venue: "bybit" },
  { profile: "exectest", symbol: "BTCUSDT", venue: "bybit", resetHalt: true },
];

// v1.8.1 (DUP-1 fix): module-level in-flight spawn guard. Two concurrent
// ensure calls (cron keep-alive + user dashboard) both saw a stale state
// mtime at 02:59 and each spawned the FULL engine set -> 8 processes
// fighting over the same state files (FileNotFoundError on os.replace).
// An in-flight promise per engine key makes double-spawn inside this
// server process impossible; the engine-side flock (paper_live.py v1.8.1
// DUP-1) is the belt-and-braces cross-process guarantee.
const spawning = new Map<string, Promise<void>>();

async function stateFresh(p: string): Promise<boolean> {
  try {
    const st = await fs.stat(p);
    return Date.now() - st.mtimeMs < 90_000;
  } catch {
    return false;
  }
}

async function spawnEngine(profile: string, symbol: string, venue: string, resetHalt = false) {
  // v1.9.6 (PYC fix): never trust transplanted bytecode. The sandbox's
  // snapshot/restore + boot-time topup can re-plant stale-but-mtime-valid
  // __pycache__ .pyc files under vrc_scalp/ — the v1.3.0 maker_fee_bps
  // crash loops ran CORRECT source through ANCIENT cached bytecode. Purge
  // every __pycache__ before spawning (best-effort) and set
  // PYTHONDONTWRITEBYTECODE=1 so engines never write new .pyc files a
  // future sandbox restore could re-plant. The engine-side v1.9.5
  // pyc-canary in paper_live.py remains the belt-and-braces.
  await purgePycache(path.join(process.cwd(), "vrc_scalp"));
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
        void fs.appendFile(
          path.join(REALDATA, "state", `run_${profile}_${symbol}.out`),
          `\n[ensure] engine exited: ${err}\n`,
        );
    },
  );
  child.unref();
  await out.close();
}

export async function GET() {
  const results: Record<string, unknown> = {};
  let spawned = 0;
  for (const { profile, symbol, venue, resetHalt } of ENGINES) {
    const key = `${profile}_${symbol}`;
    const statePath = path.join(REALDATA, "state", `${key}.json`);
    // liveness is decided by the PROCESS TABLE, not the state mtime —
    // a live-but-busy engine must never be double-spawned.
    const { alive } = await engineAlive(profile, symbol);
    const fresh = await stateFresh(statePath);
    if (alive) {
      results[key] = fresh ? "running" : "running-state-stale";
      continue;
    }
    results[key] = fresh ? "dead-restarting" : "restarted";
    // in-flight dedup: if a spawn for this key is already running, wait
    let p = spawning.get(key);
    if (!p) {
      p = spawnEngine(profile, symbol, venue, resetHalt).then(() => undefined);
      spawning.set(key, p);
      try {
        await p;
        spawned++;
      } catch (e) {
        results[key] = `spawn-error: ${e}`;
      } finally {
        spawning.delete(key);
      }
    } else {
      await p.catch(() => undefined);
      results[key] = "spawn-in-progress";
    }
  }
  return NextResponse.json({ ok: true, spawned, engines: results });
}

export async function POST() {
  return GET();
}
