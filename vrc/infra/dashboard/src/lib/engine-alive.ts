import { readdir, readFile, rm } from "fs/promises";
import path from "path";

/**
 * VRC-SCALP engine ops helpers shared by /api/engine/ensure and
 * /api/engine/guardian.
 */

/**
 * True if a live paper_live.py process exists for profile+symbol.
 * Scans /proc/<pid>/cmdline (NUL-separated argv) for the engine signature
 * `paper_live.py ... --symbol <symbol> ... --profile <profile>` and
 * returns the matched pid when found.
 */
export async function engineAlive(
  profile: string,
  symbol: string,
): Promise<{ alive: boolean; pid?: number }> {
  try {
    const pids = await readdir("/proc");
    for (const pid of pids) {
      if (!/^\d+$/.test(pid)) continue;
      try {
        const raw = await readFile(`/proc/${pid}/cmdline`, "utf8");
        const cmd = raw.replace(/\0/g, " ");
        if (
          cmd.includes("paper_live.py") &&
          cmd.includes(`--symbol ${symbol}`) &&
          cmd.includes(`--profile ${profile}`)
        ) {
          return { alive: true, pid: Number(pid) };
        }
      } catch {
        // process died between readdir and read — not alive
      }
    }
  } catch {
    // /proc unreadable — report not alive
  }
  return { alive: false };
}

/**
 * Best-effort recursive purge of every __pycache__ directory under `root`.
 *
 * The sandbox's snapshot/restore can re-plant stale-but-mtime-valid .pyc
 * bytecode (root cause of the v1.3.0 `maker_fee_bps` crash loops: engines
 * ran CORRECT source through ANCIENT cached bytecode). Spawn paths purge
 * the caches before execFile and pass PYTHONDONTWRITEBYTECODE=1 so no new
 * .pyc files are written for a future restore to re-plant. Failures are
 * swallowed on purpose — the spawn must proceed; the engine-side v1.9.5
 * pyc-canary in paper_live.py remains the belt-and-braces.
 */
export async function purgePycache(root: string): Promise<void> {
  const walk = async (dir: string): Promise<void> => {
    const entries = await readdir(dir, { withFileTypes: true }).catch(
      () => null,
    );
    if (!entries) return; // unreadable — best-effort
    for (const e of entries) {
      if (!e.isDirectory()) continue;
      const p = path.join(dir, e.name);
      if (e.name === "__pycache__") {
        try {
          await rm(p, { recursive: true, force: true });
        } catch {
          /* best-effort */
        }
      } else {
        await walk(p);
      }
    }
  };
  await walk(root);
}
