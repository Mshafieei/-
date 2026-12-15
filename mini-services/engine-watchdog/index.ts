/**
 * vrc-engine-watchdog v2 — independent bun mini-service that keeps the
 * 4 paper-trading engines (realdata/paper_live.py) alive continuously.
 *
 * - Liveness is AUTHORITATIVE via /proc/<pid>/cmdline scanning (paper_live.py
 *   + --symbol <sym> + --profile <prof>). No engine state files are trusted
 *   for liveness.
 * - HANG RECOVERY: process alive but {profile}_{symbol}.json untouched for
 *   >5 min → SIGKILL (after re-verifying the holder PID from the lock file)
 *   and respawn in the same tick.
 * - CRASH-LOOP COOLDOWN: ≥3 spawns in any 10-minute window → cooldown
 *   (5 min, doubling per further trigger, capped at 30 min).
 * - HTTP API on 127.0.0.1:3011: GET /healthz, GET /, GET /ensure.
 * - All paths absolute; never depends on cwd.
 *
 * v2 (2026-12-08 RESTORE-PROOFING — the 21:13Z sandbox restore wiped
 * realdata/ AND the venv python3 binary while /home/z/my-project and
 * /tmp both survived):
 *   - PY RESOLUTION: /home/z/.venv/bin/python3 first, fallback
 *     /usr/bin/python3; a missing interpreter is a clean SPAWN_ERROR
 *     (bun's spawn() does NOT throw sync on ENOENT — it surfaces async
 *     as UNCAUGHT while the "spawn" was still recorded, poisoning the
 *     crash-loop detector with phantom spawns).
 *   - HOST SELF-HEAL: if realdata/paper_live.py is missing, redeploy
 *     from engine-host/paper_live.py (git-tracked, restore-proof) or
 *     the /tmp mirror — no waiting for the 3x/day cron.
 *   - STATE SELF-HEAL: if realdata/state/ is missing, restore from the
 *     /tmp mirror or the git-tracked engine-state-mirror/.
 *   - STATE MIRRORING: every tick copies state/*.json|csv|jsonl to
 *     /tmp/vrc-state-mirror/ and the critical .json/.csv to
 *     engine-state-mirror/ (git-committed every 30 min if dirty) so a
 *     future restore loses at most ~30 min of paper state.
 *
 * Runtime artifacts (all inside this folder): watchdog.log, state.json,
 * watchdog.out (redirected stdout by the launcher).
 */

import { spawn, spawnSync } from "node:child_process";
import * as fs from "node:fs";
import * as path from "node:path";

// ------------------------------------------------------------------ constants
const WD_DIR = "/home/z/my-project/mini-services/engine-watchdog";
const LOG_PATH = path.join(WD_DIR, "watchdog.log");
const PERSIST_PATH = path.join(WD_DIR, "state.json");

const PY = "/home/z/.venv/bin/python3";
const PY_FALLBACK = "/usr/bin/python3";
const SCRIPT = "/home/z/my-project/realdata/paper_live.py";
const REALDATA = "/home/z/my-project/realdata";
const STATE_DIR = path.join(REALDATA, "state");
const VRC_PKG = "/home/z/my-project/vrc_scalp";
// v2 restore-proofing locations
const HOST_DURABLE = "/home/z/my-project/engine-host/paper_live.py";
const MIRROR_TMP = "/tmp/vrc-state-mirror";
const MIRROR_TMP_STATE = path.join(MIRROR_TMP, "state");
const MIRROR_GIT = "/home/z/my-project/engine-state-mirror";

const HOST = "127.0.0.1";
const PORT = 3011;

const FIRST_TICK_MS = 5_000; // first ensure pass 5s after boot
const TICK_MS = 60_000; // then every 60s
const HANG_STATE_AGE_S = 300; // alive but no state write for 5 min → hung
const HANG_KILL_WAIT_MS = 3_000; // grace between SIGKILL and respawn
const COLD_START_GRACE_MS = 90_000; // after a spawn, 90s before judging death
const SURVIVAL_CLEAR_MS = 600_000; // alive ≥10 min since spawn → clear history
const CRASH_WINDOW_MS = 600_000; // crash-loop detection window (10 min)
const CRASH_THRESHOLD = 3; // ≥3 spawns in window → crash-loop
const COOLDOWN_BASE_MS = 5 * 60_000; // first cooldown: 5 min
const COOLDOWN_MAX_MS = 30 * 60_000; // cap for doubled cooldowns
const LOG_ROTATE_BYTES = 2 * 1024 * 1024; // rotate past 2MB
const LOG_KEEP_BYTES = 200 * 1024; // keep last ~200KB

interface EngineDef {
  id: string;
  profile: string;
  symbol: string;
  resetHalt: boolean;
}

const ENGINES: EngineDef[] = [
  { id: "honest_BTCUSDT", profile: "honest", symbol: "BTCUSDT", resetHalt: false },
  { id: "honest_SOLUSDT", profile: "honest", symbol: "SOLUSDT", resetHalt: false },
  { id: "honest_DOGEUSDT", profile: "honest", symbol: "DOGEUSDT", resetHalt: false },
  { id: "exectest_BTCUSDT", profile: "exectest", symbol: "BTCUSDT", resetHalt: true },
];

interface EngineRuntime {
  spawnHistory: number[]; // spawn timestamps (ms) within the last 10 min
  lastSpawnAt: number | null; // last spawn timestamp (ms) — survives pruning
  cooldownUntil: number; // ms epoch; 0 = no active cooldown
  cooldownReason: string | null;
  cooldownStreak: number; // doubling factor (reset on 10-min survival)
  alivePid: number | null; // pid this watchdog has been watching alive
  aliveSince: number | null; // ms epoch when the current pid was first seen
}

type PassAction =
  | "alive"
  | "spawned"
  | "cooldown"
  | "hang_killed"
  | "grace" // tick-only: skipped due to 90s cold-start grace (never in /ensure)
  | "spawn_failed"; // execFile threw — nothing was spawned

interface EnginePassResult {
  id: string;
  action: PassAction;
  pid: number | null;
  state_age_s: number | null;
  note?: string;
}

const runtime: Record<string, EngineRuntime> = {};
for (const e of ENGINES) {
  runtime[e.id] = {
    spawnHistory: [],
    lastSpawnAt: null,
    cooldownUntil: 0,
    cooldownReason: null,
    cooldownStreak: 0,
    alivePid: null,
    aliveSince: null,
  };
}

const startedAt = Date.now();
let lastTickAt: number | null = null;

const sleep = (ms: number) => new Promise<void>((res) => setTimeout(res, ms));

// ---------------------------------------------------------------------- log
function log(fields: Record<string, unknown>): void {
  try {
    const line = JSON.stringify({ ts: new Date().toISOString(), ...fields });
    try {
      const st = fs.statSync(LOG_PATH);
      if (st.size > LOG_ROTATE_BYTES) {
        const buf = fs.readFileSync(LOG_PATH);
        const keep = buf.subarray(Math.max(0, buf.length - LOG_KEEP_BYTES));
        const tmp = LOG_PATH + ".rot.tmp";
        fs.writeFileSync(tmp, keep);
        fs.renameSync(tmp, LOG_PATH);
      }
    } catch {
      // missing file (first write) or rotation hiccup — never fatal
    }
    fs.appendFileSync(LOG_PATH, line + "\n");
  } catch {
    // logging must never take the process down
  }
}

// --------------------------------------------------------------- persistence
interface PersistShape {
  spawnHistory: Record<string, number[]>;
  cooldowns: Record<string, { until: number; reason: string | null; streak: number }>;
  lastSpawnAt: Record<string, number | null>;
}

function persist(): void {
  const data: PersistShape = { spawnHistory: {}, cooldowns: {}, lastSpawnAt: {} };
  for (const e of ENGINES) {
    const rt = runtime[e.id];
    data.spawnHistory[e.id] = rt.spawnHistory.slice();
    data.cooldowns[e.id] = { until: rt.cooldownUntil, reason: rt.cooldownReason, streak: rt.cooldownStreak };
    data.lastSpawnAt[e.id] = rt.lastSpawnAt;
  }
  try {
    const tmp = PERSIST_PATH + ".tmp";
    fs.writeFileSync(tmp, JSON.stringify(data));
    fs.renameSync(tmp, PERSIST_PATH); // atomic swap
  } catch (err) {
    log({ ev: "PERSIST_ERROR", error: String(err) });
  }
}

function hydrate(): void {
  try {
    const parsed = JSON.parse(fs.readFileSync(PERSIST_PATH, "utf8")) as Partial<PersistShape>;
    const now = Date.now();
    for (const e of ENGINES) {
      const rt = runtime[e.id];
      const sh = parsed.spawnHistory?.[e.id];
      if (Array.isArray(sh)) {
        rt.spawnHistory = sh.filter((t) => typeof t === "number" && Number.isFinite(t) && t > 0);
      }
      const cd = parsed.cooldowns?.[e.id];
      if (cd && typeof cd === "object") {
        if (typeof cd.until === "number") rt.cooldownUntil = cd.until;
        if (typeof cd.reason === "string") rt.cooldownReason = cd.reason;
        if (typeof cd.streak === "number") rt.cooldownStreak = cd.streak;
      }
      // v4.5 (OPS E1) cooldown hygiene: a restore can resurrect a state.json
      // written hours ago — its crash-loop cooldowns are long expired but
      // were never zeroed, so they rot in the file forever and a future-
      // dated one (set just before a freeze) could block spawns for up to
      // COOLDOWN_MAX_MS right after revival. Expired = gone, now.
      if (rt.cooldownUntil > 0 && rt.cooldownUntil <= now) {
        rt.cooldownUntil = 0;
        rt.cooldownReason = null;
        rt.cooldownStreak = 0;
      }
      const ls = parsed.lastSpawnAt?.[e.id];
      if (typeof ls === "number" && Number.isFinite(ls)) rt.lastSpawnAt = ls;
    }
    log({
      ev: "STATE_HYDRATED",
      engines: ENGINES.map((e) => ({
        id: e.id,
        spawns_in_window: runtime[e.id].spawnHistory.length,
        cooldown_until: runtime[e.id].cooldownUntil > Date.now() ? new Date(runtime[e.id].cooldownUntil).toISOString() : null,
      })),
    });
  } catch {
    log({ ev: "STATE_HYDRATE_FRESH", detail: "no readable state.json — starting clean" });
  }
}

// -------------------------------------------------------------- /proc scanning
function argsMatchEngine(parts: string[], symbol: string, profile: string): boolean {
  let isPaper = false;
  let symOk = false;
  let profOk = false;
  for (let i = 0; i < parts.length; i++) {
    const p = parts[i];
    if (p.endsWith("paper_live.py")) isPaper = true;
    if ((p === "--symbol" && parts[i + 1] === symbol) || p === `--symbol=${symbol}`) symOk = true;
    if ((p === "--profile" && parts[i + 1] === profile) || p === `--profile=${profile}`) profOk = true;
  }
  return isPaper && symOk && profOk;
}

function readCmdline(pid: number): string[] | null {
  try {
    return fs
      .readFileSync(`/proc/${pid}/cmdline`)
      .toString("utf8")
      .split("\0")
      .filter((s) => s.length > 0);
  } catch {
    return null; // ENOENT: process disappeared mid-scan → silently ignore
  }
}

/** One /proc sweep; returns the lowest matching pid per engine (null = dead). */
function scanAllEngines(): Record<string, number | null> {
  const found: Record<string, number | null> = {};
  for (const e of ENGINES) found[e.id] = null;
  let entries: string[];
  try {
    entries = fs.readdirSync("/proc");
  } catch (err) {
    log({ ev: "PROC_SCAN_ERROR", error: String(err) });
    return found;
  }
  for (const name of entries) {
    if (!/^[0-9]+$/.test(name)) continue;
    const pid = Number(name);
    const parts = readCmdline(pid);
    if (!parts || parts.length === 0) continue;
    for (const e of ENGINES) {
      if (argsMatchEngine(parts, e.symbol, e.profile)) {
        if (found[e.id] === null || pid < (found[e.id] as number)) found[e.id] = pid;
      }
    }
  }
  return found;
}

// ----------------------------------------------------------------- state age
/** Seconds since the engine last wrote its state file; Infinity if missing. */
function stateAgeS(profile: string, symbol: string): number {
  try {
    const st = fs.statSync(path.join(STATE_DIR, `${profile}_${symbol}.json`));
    return (Date.now() - st.mtimeMs) / 1000;
  } catch {
    return Number.POSITIVE_INFINITY;
  }
}

// ------------------------------------------------------- v2 self-heal helpers
/** Pick the first existing, executable python interpreter. */
function resolvePy(): string | null {
  for (const p of [PY, PY_FALLBACK]) {
    try {
      fs.accessSync(p, fs.constants.X_OK);
      return p;
    } catch {
      // try next
    }
  }
  return null;
}

// ---------------------------------------------------------- pusher (v3 2026-12-13)
// v3 (sync-outage audit): the state pusher had NO in-sandbox supervisor —
// a pusher-only death (or hang) left the public mirror stale until the next
// EXTERNAL revive (observed multi-hour gaps; mirror live only ~17% of 46.8h).
// This watchdog now owns it exactly like an engine: liveness via /proc
// cmdline, hang via its log mtime (a healthy pusher logs at least once per
// 30s heartbeat / 300s max backoff — hence the 420s hang threshold),
// SIGKILL + respawn on hang. Never throws into the tick loop.
const PUSHER_SCRIPT = "/home/z/my-project/scripts/state-pusher.py";
const PUSHER_LOG = "/home/z/my-project/runs/state-pusher.log";
const PUSHER_HANG_S = 420; // no log line for 7 min while "alive" -> hung

function pusherPid(): number | null {
  try {
    const entries = fs.readdirSync("/proc");
    for (const name of entries) {
      if (!/^[0-9]+$/.test(name)) continue;
      const parts = readCmdline(Number(name));
      if (!parts || parts.length === 0) continue;
      if (parts.some((p) => p.endsWith("state-pusher.py"))) return Number(name);
    }
  } catch {
    /* /proc unreadable — treat as not found */
  }
  return null;
}

function pusherLogAgeS(): number {
  try {
    const st = fs.statSync(PUSHER_LOG);
    return (Date.now() - st.mtimeMs) / 1000;
  } catch {
    return Number.POSITIVE_INFINITY; // no log yet -> not logging
  }
}

/** One supervision pass for the state pusher. Never throws. */
function ensurePusher(): { action: string; pid: number | null } {
  try {
    const pid = pusherPid();
    const logAge = pusherLogAgeS();
    if (pid !== null && Number.isFinite(logAge) && logAge < PUSHER_HANG_S) {
      return { action: "alive", pid };
    }
    if (pid !== null) {
      try {
        process.kill(pid, "SIGKILL"); // hung (not logging) -> replace it
        log({ ev: "PUSHER_HANG_KILLED", pid, log_age_s: Number.isFinite(logAge) ? Math.round(logAge) : null });
      } catch {
        /* already gone — fall through to spawn */
      }
    }
    const py = resolvePy();
    if (py === null) {
      log({ ev: "PUSHER_SPAWN_ERROR", error: "no python interpreter" });
      return { action: "spawn_failed", pid: null };
    }
    let fd: number | null = null;
    try {
      fs.mkdirSync(path.dirname(PUSHER_LOG), { recursive: true });
      fd = fs.openSync(PUSHER_LOG, "a");
    } catch (err) {
      log({ ev: "PUSHER_SPAWN_LOG_OPEN_ERROR", error: String(err) });
    }
    try {
      const child = spawn(py, [PUSHER_SCRIPT], {
        cwd: "/home/z/my-project",
        detached: true,
        env: { ...process.env },
        stdio: fd !== null ? (["ignore", fd, fd] as const) : (["ignore", "ignore", "ignore"] as const),
      });
      child.on("error", (err: Error) => {
        log({ ev: "PUSHER_SPAWN_ASYNC_ERROR", pid: child.pid ?? null, error: String(err) });
      });
      try { child.unref(); } catch { /* already unreffed */ }
      log({ ev: "PUSHER_SPAWNED", pid: child.pid ?? null });
      return { action: "spawned", pid: child.pid ?? null };
    } catch (err) {
      log({ ev: "PUSHER_SPAWN_ERROR", error: String(err) });
      return { action: "spawn_failed", pid: null };
    } finally {
      if (fd !== null) {
        try { fs.closeSync(fd); } catch { /* child inherited its dup */ }
      }
    }
  } catch (err) {
    log({ ev: "PUSHER_ERROR", error: String(err) });
    return { action: "error", pid: null };
  }
}

/**
 * HOST SELF-HEAL: realdata/ is NOT part of the platform restore snapshot
 * (wiped twice: ~07:00Z and 21:13Z on 2026-12-08).  When the engine host
 * is missing, redeploy it from the git-tracked durable copy, else from
 * the /tmp mirror.  Returns true when SCRIPT exists afterwards.
 */
function ensureHost(): boolean {
  try {
    if (fs.existsSync(SCRIPT)) return true;
  } catch {
    // fall through to redeploy
  }
  log({ ev: "HOST_MISSING", script: SCRIPT });
  const sources = [HOST_DURABLE, path.join(MIRROR_TMP, "paper_live.py")];
  for (const src of sources) {
    try {
      if (!fs.existsSync(src)) continue;
      fs.mkdirSync(REALDATA, { recursive: true });
      fs.copyFileSync(src, SCRIPT);
      // a redeployed host may land next to stale bytecode
      purgePycache(REALDATA);
      purgePycache(VRC_PKG);
      log({ ev: "HOST_REDEPLOYED", from: src });
      return true;
    } catch (err) {
      log({ ev: "HOST_REDEPLOY_ERROR", from: src, error: String(err) });
    }
  }
  log({ ev: "HOST_REDEPLOY_UNAVAILABLE", hint: "no engine-host/paper_live.py and no /tmp mirror" });
  return false;
}

/**
 * STATE SELF-HEAL: when realdata/state/ is missing its engine .json files,
 * restore them from the /tmp mirror (newest), else the git-tracked mirror.
 */
function ensureState(): void {
  try {
    // v2.0.0 (AUDIT-4b F7): per-engine sentinel — the old single-file gate
    // (honest_BTCUSDT.json) never restored a partial wipe that spared it.
    const bases = ["honest_BTCUSDT", "honest_SOLUSDT", "honest_DOGEUSDT",
                   "exectest_BTCUSDT"];
    if (bases.every((b) => fs.existsSync(path.join(STATE_DIR, `${b}.json`)))) {
      return;
    }
  } catch {
    // fall through to restore
  }
  const sources = [MIRROR_TMP_STATE, MIRROR_GIT];
  for (const src of sources) {
    try {
      if (!fs.existsSync(src)) continue;
      fs.mkdirSync(STATE_DIR, { recursive: true });
      let n = 0;
      for (const ent of fs.readdirSync(src)) {
        if (!ent.endsWith(".json") && !ent.endsWith(".csv")) continue;
        // review #3: restore only MISSING files — never overwrite a live
        // engine's fresher state (append-only CSVs would lose rows).
        const dest = path.join(STATE_DIR, ent);
        try {
          if (fs.existsSync(dest)) {
            n += 1;
            continue;
          }
          fs.copyFileSync(path.join(src, ent), dest);
          n += 1;
        } catch {
          // one sick file must not abort the rest
        }
      }
      if (n > 0) {
        log({ ev: "STATE_RESTORED", from: src, n_files: n });
        return;
      }
    } catch (err) {
      log({ ev: "STATE_RESTORE_ERROR", from: src, error: String(err) });
    }
  }
}

let lastMirrorAt = 0;
/**
 * STATE MIRRORING (every tick): copy state/*.json|*.csv|*.jsonl to the
 * /tmp mirror (survives restores) and the critical .json/.csv to the
 * git-tracked engine-state-mirror/.  Also mirror the host file itself.
 */
function mirrorState(): void {
  const now = Date.now();
  if (now - lastMirrorAt < 45_000) return;
  lastMirrorAt = now;
  try {
    if (!fs.existsSync(STATE_DIR)) return;
    fs.mkdirSync(MIRROR_TMP_STATE, { recursive: true });
    fs.mkdirSync(MIRROR_GIT, { recursive: true });
    for (const ent of fs.readdirSync(STATE_DIR)) {
      if (ent.endsWith(".lock") || ent.endsWith(".out") || ent.endsWith(".tmp")) continue;
      if (!ent.endsWith(".json") && !ent.endsWith(".csv") && !ent.endsWith(".jsonl")) continue;
      try {
        fs.copyFileSync(path.join(STATE_DIR, ent), path.join(MIRROR_TMP_STATE, ent));
        if (ent.endsWith(".json") || ent.endsWith(".csv")) {
          fs.copyFileSync(path.join(STATE_DIR, ent), path.join(MIRROR_GIT, ent));
        }
      } catch {
        // mid-write race with the engine — next tick retries
      }
    }
    try {
      if (fs.existsSync(SCRIPT)) fs.copyFileSync(SCRIPT, path.join(MIRROR_TMP, "paper_live.py"));
      // review #4: keep the git-tracked durable host in sync too — any
      // future edit of realdata/paper_live.py must survive the next
      // restore-wipe, not silently revert to an old version.
      if (fs.existsSync(SCRIPT)) {
        try {
          fs.mkdirSync(path.dirname(HOST_DURABLE), { recursive: true });
          fs.copyFileSync(SCRIPT, HOST_DURABLE);
        } catch {
          // read-only fs or mid-deploy — non-fatal
        }
      }
    } catch {
      // non-fatal
    }
  } catch {
    // mirroring must never break the loop
  }
}

let lastGitCommitAt = 0;
/**
 * Commit the git-tracked mirrors every 30 min if dirty (best-effort;
 * a busy index.lock from a concurrent agent commit just skips this
 * round).  Committed files survive sandbox restores — the whole point.
 */
function commitMirror(): void {
  const now = Date.now();
  if (now - lastGitCommitAt < 30 * 60_000) return;
  lastGitCommitAt = now;
  try {
    const add = spawnSync("git", ["-C", "/home/z/my-project", "add", "engine-state-mirror", "engine-host"], { timeout: 20_000 });
    if (add.status !== 0) return;
    const c = spawnSync("git", ["-C", "/home/z/my-project", "commit", "-m", "watchdog: engine state mirror (auto)"], { timeout: 20_000 });
    if (c.status === 0) log({ ev: "MIRROR_COMMITTED" });
  } catch (err) {
    log({ ev: "MIRROR_COMMIT_ERROR", error: String(err) });
  }
}

// ------------------------------------------------------------ pycache purge
/** Best-effort recursive removal of every __pycache__ under VRC_PKG. */
function purgePycache(root: string): void {
  try {
    const stack: string[] = [root];
    while (stack.length > 0) {
      const dir = stack.pop() as string;
      let entries: fs.Dirent[];
      try {
        entries = fs.readdirSync(dir, { withFileTypes: true });
      } catch {
        continue;
      }
      for (const ent of entries) {
        const full = path.join(dir, ent.name);
        if (!ent.isDirectory()) continue;
        if (ent.name === "__pycache__") {
          try {
            fs.rmSync(full, { recursive: true, force: true });
          } catch (err) {
            log({ ev: "PYCACHE_PURGE_ERROR", path: full, error: String(err) });
          }
        } else {
          stack.push(full);
        }
      }
    }
  } catch (err) {
    log({ ev: "PYCACHE_WALK_ERROR", root, error: String(err) });
  }
}

// ---------------------------------------------------------------------- spawn
/**
 * Spawn one engine exactly like the platform does. Returns the child pid,
 * or null if nothing was spawned (execFile threw synchronously).
 */
function spawnEngine(engine: EngineDef, rt: EngineRuntime): number | null {
  // v2 PRE-FLIGHT: the interpreter and the host must both exist.  bun's
  // spawn() does NOT throw synchronously on ENOENT — the failure used
  // to surface async as UNCAUGHT while the "spawn" was still recorded
  // in history, poisoning the crash-loop detector with phantom spawns
  // (the 21:13Z restore-wipe produced exactly this: streak 7 of no-ops).
  const py = resolvePy();
  if (py === null) {
    log({ ev: "SPAWN_ERROR", engine: engine.id, error: "no python interpreter (venv and system python3 both missing)" });
    return null;
  }
  if (!ensureHost()) {
    log({ ev: "SPAWN_ERROR", engine: engine.id, error: "engine host missing and self-heal redeploy failed" });
    return null;
  }

  // (i) purge stale bytecode — sandbox restores can re-plant stale .pyc
  purgePycache(VRC_PKG);
  purgePycache(REALDATA);

  // (ii) append-mode stdout/stderr log inside the state dir
  try {
    fs.mkdirSync(STATE_DIR, { recursive: true });
  } catch {
    // exists — fine
  }
  const outPath = path.join(STATE_DIR, `run_${engine.profile}_${engine.symbol}.out`);
  let fd: number | null = null;
  try {
    fd = fs.openSync(outPath, "a");
  } catch (err) {
    log({ ev: "SPAWN_LOG_OPEN_ERROR", engine: engine.id, path: outPath, error: String(err) });
  }

  const args = [
    SCRIPT,
    "--symbol", engine.symbol,
    "--profile", engine.profile,
    "--venue", "bybit",
    "--equity", "10000",
    ...(engine.resetHalt ? ["--reset-halt"] : []),
  ];

  let childPid: number | null = null;
  try {
    // NOTE: spec said execFile, but bun 1.3.x's execFile silently ignores
    // numeric-fd stdio (diagnosed: output swallowed into internal pipes).
    // node:child_process.spawn with the exact same options works — verified
    // by _selftest_spawn.ts. execFile is just spawn + output buffering, which
    // is pointless when stdout/stderr point at file descriptors.
    const child = spawn(py, args, {
      cwd: REALDATA,
      detached: true,
      env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" },
      stdio: fd !== null ? (["ignore", fd, fd] as const) : (["ignore", "ignore", "ignore"] as const),
    });
    // v2: async spawn failures (ENOENT etc.) must land in the log as
    // their own event — NOT as an UNCAUGHT — and nothing was spawned.
    child.on("error", (err: Error) => {
      log({ ev: "SPAWN_ASYNC_ERROR", engine: engine.id, pid: child.pid ?? null, error: String(err) });
    });
    childPid = typeof child.pid === "number" ? child.pid : null;
    try {
      child.unref();
    } catch {
      /* already unreffed */
    }
    log({ ev: "SPAWNED", engine: engine.id, pid: childPid });
    if (childPid === null) {
      // review #2: nothing verifiable was spawned (pid missing) — do not
      // record it; the async error handler already logged the cause.
      return null;
    }
  } catch (err) {
    log({ ev: "SPAWN_ERROR", engine: engine.id, error: String(err) });
    return null; // nothing was spawned — do not record it
  } finally {
    if (fd !== null) {
      try {
        fs.closeSync(fd);
      } catch {
        /* child inherited its own dup */
      }
    }
  }

  // (iv) record spawn + crash-loop detection
  const now = Date.now();
  rt.spawnHistory.push(now);
  rt.lastSpawnAt = now;
  rt.spawnHistory = rt.spawnHistory.filter((t) => now - t <= CRASH_WINDOW_MS);
  if (rt.spawnHistory.length >= CRASH_THRESHOLD) {
    rt.cooldownStreak += 1;
    const dur = Math.min(COOLDOWN_BASE_MS * Math.pow(2, rt.cooldownStreak - 1), COOLDOWN_MAX_MS);
    rt.cooldownUntil = now + dur;
    rt.cooldownReason = `crash_loop: ${rt.spawnHistory.length} spawns within 10m`;
    log({
      ev: "CRASH_LOOP_SUSPECTED",
      engine: engine.id,
      spawns_in_window: rt.spawnHistory.length,
      cooldown_ms: dur,
      streak: rt.cooldownStreak,
    });
  }
  persist();
  return childPid;
}

// ------------------------------------------------------------------ ensure pass
/**
 * One ensure pass over all engines.
 * @param waiveGrace true when triggered via GET /ensure — the 90s cold-start
 *        grace is waived for engines with no process (caller wants them up
 *        NOW). Cooldown rule always applies.
 */
async function doPass(waiveGrace: boolean): Promise<EnginePassResult[]> {
  const results: EnginePassResult[] = [];
  // v2: self-heal BEFORE anything else — a restore may have wiped the
  // host and/or the state dir between ticks.
  ensureState();
  let scanned = scanAllEngines();
  const now = Date.now();

  for (const engine of ENGINES) {
    const rt = runtime[engine.id];
    let action: PassAction = "alive";
    let pid = scanned[engine.id];
    let ageS = stateAgeS(engine.profile, engine.symbol);
    let note: string | undefined;

    // v1.9.7 (R1 finding 1, RESTORE-SAFE HANG): track how long THIS watchdog
    // has continuously seen the current pid alive.  After a sandbox restore
    // the state file is HOURS old (pre-suspension mtime) while the fresh
    // engine is still importing (25-60 s+ cold start) — the old rule
    // ("pid alive && state age > 5 min") SIGKILLed every booting engine on
    // the next 60 s tick, then crash-loop cooldown held the engines DOWN:
    // the exact disaster this stack exists to prevent.  A pid must now be
    // watched alive for COLD_START_GRACE_MS + HANG_STATE_AGE_S ms (>6.5
    // min) before hang recovery may fire; a booting engine reaches fresh
    // state (~90 s worst case) far earlier.
    if (pid !== null && pid !== rt.alivePid) {
      rt.alivePid = pid;
      rt.aliveSince = now;
    } else if (pid === null) {
      rt.alivePid = null;
      rt.aliveSince = null;
    }
    const watchedAliveMs = rt.aliveSince !== null ? now - rt.aliveSince : 0;
    const hangWatchLongEnough =
      watchedAliveMs > COLD_START_GRACE_MS + HANG_STATE_AGE_S * 1000;

    try {
      // (b) HANG RECOVERY: process watched alive >6.5 min, but no state
      // writes for 5 min (v1.9.7 restore-safe — see note above).
      if (pid !== null && ageS > HANG_STATE_AGE_S && hangWatchLongEnough) {
        let killedPid: number | null = null;

        // lock file content IS the holder pid
        let holderPid: number | null = null;
        try {
          const lockRaw = fs
            .readFileSync(path.join(STATE_DIR, `${engine.profile}_${engine.symbol}.lock`), "utf8")
            .trim();
          const parsed = Number.parseInt(lockRaw, 10);
          if (Number.isInteger(parsed) && parsed > 0) holderPid = parsed;
        } catch (err) {
          log({ ev: "HANG_LOCK_READ_ERROR", engine: engine.id, error: String(err) });
        }

        // re-verify the candidate against THIS engine before killing
        const holderParts = holderPid !== null ? readCmdline(holderPid) : null;
        if (holderPid !== null && holderParts && argsMatchEngine(holderParts, engine.symbol, engine.profile)) {
          killedPid = holderPid;
        } else {
          // stale/unreadable lock — fall back to the /proc-scanned pid, but
          // only after re-verifying its cmdline matches THIS engine.
          const scanParts = pid !== null ? readCmdline(pid) : null;
          if (pid !== null && scanParts && argsMatchEngine(scanParts, engine.symbol, engine.profile)) {
            killedPid = pid;
            note = "lock_pid_unverified; killed re-verified scanned pid";
          } else {
            log({ ev: "HANG_KILL_SKIPPED", engine: engine.id, holder_pid: holderPid, scanned_pid: pid, reason: "no verifiable pid" });
          }
        }

        if (killedPid !== null) {
          try {
            process.kill(killedPid, "SIGKILL");
            log({ ev: "HANG_RECOVERED", engine: engine.id, pid: killedPid, state_age_s: Math.round(ageS), note });
            action = "hang_killed";
            pid = null;
            await sleep(HANG_KILL_WAIT_MS);
            // re-scan after the kill: confirm gone / catch any overlap
            scanned = scanAllEngines();
            pid = scanned[engine.id];
            ageS = stateAgeS(engine.profile, engine.symbol);
          } catch (err) {
            log({ ev: "HANG_KILL_ERROR", engine: engine.id, pid: killedPid, error: String(err) });
          }
        }
      }

      if (pid !== null) {
        // (c) alive (and not hung) → nothing to do; but if it survived
        // ≥600s since its last recorded spawn, clear its crash-loop history.
        if (
          rt.lastSpawnAt !== null &&
          now - rt.lastSpawnAt >= SURVIVAL_CLEAR_MS &&
          (rt.spawnHistory.length > 0 || rt.cooldownStreak > 0 || rt.cooldownUntil > 0)
        ) {
          rt.spawnHistory = [];
          rt.cooldownStreak = 0;
          // v4.5 (OPS E1): survival clears an ACTIVE cooldown too — the
          // engine just proved it can run, so any pending crash-loop
          // penalty from a previous life is stale by definition.
          if (rt.cooldownUntil > now) {
            rt.cooldownUntil = 0;
            rt.cooldownReason = null;
          }
          persist();
          log({ ev: "HISTORY_CLEARED", engine: engine.id, survived_s: Math.round((now - (rt.lastSpawnAt as number)) / 1000) });
        }
        action = "alive";
      } else {
        // (d) dead → cooldown / cold-start grace / spawn
        const hangKilled = action === "hang_killed";
        const inCooldown = now < rt.cooldownUntil;
        const graceActive =
          !waiveGrace &&
          !hangKilled && // hang recovery respawns within the same tick
          rt.lastSpawnAt !== null &&
          now - rt.lastSpawnAt < COLD_START_GRACE_MS;

        if (inCooldown) {
          action = "cooldown";
          log({
            ev: "SKIP_COOLDOWN",
            engine: engine.id,
            cooldown_until: new Date(rt.cooldownUntil).toISOString(),
            reason: rt.cooldownReason,
          });
        } else if (graceActive) {
          action = "grace";
          log({
            ev: "SKIP_COLDSTART",
            engine: engine.id,
            spawned_s_ago: Math.round((now - (rt.lastSpawnAt as number)) / 1000),
          });
        } else {
          const childPid = spawnEngine(engine, rt);
          if (childPid !== null) {
            action = hangKilled ? "hang_killed" : "spawned";
            if (hangKilled) note = "respawned after hang kill";
            pid = childPid;
          } else {
            action = "spawn_failed";
          }
        }
      }
    } catch (err) {
      // one sick engine must never kill the loop
      action = "alive";
      log({ ev: "ENGINE_ERROR", engine: engine.id, error: String(err) });
    }

    results.push({
      id: engine.id,
      action,
      pid,
      state_age_s: Number.isFinite(ageS) ? Math.round(ageS * 10) / 10 : null,
      ...(note !== undefined ? { note } : {}),
    });
  }
  return results;
}

/** Serialize passes so a tick and an /ensure call never interleave. */
let passChain: Promise<unknown> = Promise.resolve();
function schedulePass(waiveGrace: boolean): Promise<EnginePassResult[]> {
  const run = passChain.then(() => doPass(waiveGrace));
  passChain = run.catch(() => undefined);
  return run;
}

async function tick(): Promise<void> {
  try {
    const results = await schedulePass(false);
    const pusher = ensurePusher();
    lastTickAt = Date.now();
    mirrorState();
    commitMirror();
    log({ ev: "TICK", engines: results.map((r) => ({ id: r.id, action: r.action, pid: r.pid })), pusher: { action: pusher.action, pid: pusher.pid } });
  } catch (err) {
    log({ ev: "tick_error", error: String(err) });
  }
}

// ------------------------------------------------------------------ HTTP API
function statusJson(): Record<string, unknown> {
  const scanned = scanAllEngines();
  const now = Date.now();
  return {
    ok: true,
    ts: new Date(now).toISOString(),
    uptime_s: Math.round((now - startedAt) / 1000),
    last_tick_at: lastTickAt !== null ? new Date(lastTickAt).toISOString() : null,
    pusher: (() => {
      const pid = pusherPid();
      const ageS = pusherLogAgeS();
      return { alive: pid !== null, pid, log_age_s: Number.isFinite(ageS) ? Math.round(ageS * 10) / 10 : null };
    })(),
    engines: ENGINES.map((e) => {
      const rt = runtime[e.id];
      const pid = scanned[e.id];
      const ageS = stateAgeS(e.profile, e.symbol);
      const cdActive = rt.cooldownUntil > now;
      return {
        id: e.id,
        alive: pid !== null,
        pid,
        state_age_s: Number.isFinite(ageS) ? Math.round(ageS * 10) / 10 : null,
        last_spawn_at: rt.lastSpawnAt !== null ? new Date(rt.lastSpawnAt).toISOString() : null,
        spawns_last_10m: rt.spawnHistory.filter((t) => now - t <= CRASH_WINDOW_MS).length,
        cooldown_until: cdActive ? new Date(rt.cooldownUntil).toISOString() : null,
        cooldown_reason: cdActive ? rt.cooldownReason : null,
      };
    }),
  };
}

async function main(): Promise<void> {
  hydrate();

  // single-instance guard: probe the port first — if ANYTHING answers on
  // 127.0.0.1:3011, another watchdog owns it → exit quietly, never run two.
  try {
    const res = await fetch(`http://${HOST}:${PORT}/healthz`, { signal: AbortSignal.timeout(2000) });
    log({ ev: "EXIT_SINGLE_INSTANCE", detail: `port ${PORT} already serving (status ${res.status})` });
    process.exit(0);
  } catch {
    // connection refused → port free → proceed to bind
  }

  const server = Bun.serve({
    hostname: HOST,
    port: PORT,
    fetch(req: Request): Response | Promise<Response> {
      let route: string;
      try {
        route = new URL(req.url).pathname;
      } catch {
        return Response.json({ ok: false, error: "bad_url" }, { status: 400 });
      }
      if (req.method !== "GET" && req.method !== "HEAD") {
        return Response.json({ ok: false, error: "method_not_allowed" }, { status: 405 });
      }
      switch (route) {
        case "/healthz":
          return new Response("ok", { status: 200, headers: { "content-type": "text/plain; charset=utf-8" } });
        case "/":
          return Response.json(statusJson());
        case "/ensure":
          return (async () => {
            const t0 = Date.now();
            const results = await schedulePass(true); // waive 90s cold-start grace
            lastTickAt = Date.now();
            log({ ev: "ENSURE_API", took_ms: Date.now() - t0, results: results.map((r) => ({ id: r.id, action: r.action })) });
            return Response.json({ ok: true, ts: new Date().toISOString(), took_ms: Date.now() - t0, results });
          })();
        default:
          return Response.json({ ok: false, error: "not_found", hint: "routes: /healthz, /, /ensure" }, { status: 404 });
      }
    },
    error(err: Error): Response {
      log({ ev: "HTTP_ERROR", error: String(err) });
      return Response.json({ ok: false, error: String(err) }, { status: 500 });
    },
  });
  log({ ev: "LISTENING", url: `http://${HOST}:${PORT}`, pid: process.pid, bun: Bun.version });

  setTimeout(() => {
    void tick();
  }, FIRST_TICK_MS);
  setInterval(() => {
    void tick();
  }, TICK_MS);

  log({ ev: "STARTUP", pid: process.pid, engines: ENGINES.map((e) => e.id) });
  void server; // keep reference explicit (Bun.serve keeps itself alive)
}

process.on("uncaughtException", (err) => {
  try {
    log({ ev: "UNCAUGHT", error: String(err) });
  } catch {
    /* ignore */
  }
});
process.on("unhandledRejection", (err) => {
  try {
    log({ ev: "UNHANDLED", error: String(err) });
  } catch {
    /* ignore */
  }
});

main().catch((err) => {
  try {
    log({ ev: "FATAL_STARTUP", error: String(err) });
  } catch {
    /* ignore */
  }
  process.exit(1);
});
