#!/usr/bin/env python3
"""ENNEAD v5.1 A/B VALIDATION (Step C) — constitution-mandated, on REAL tapes.

Five ARMS over the SAME 5x1m tapes (scripts/v43-validation-data, full
length, warmup 350 as in the v4.5 harness), one child process per
(arm, symbol) so each arm imports exactly the code tree its PYTHONPATH
pins — the engine, bots, and AI layer all come from ONE tree per arm:

  A0   baseline    PYTHONPATH -> RELEASES/ennead-v5.0 (frozen v5.0
                   snapshot, via a read-only symlink staging root) +
                   configs/live.json — the exact v5.0 live behavior.
  B0   code delta  PYTHONPATH -> /home/z/my-project (v5.1 working tree)
                   + configs/live.json, params untouched.
  C1p  param       v5.1 + breath tp band [0.62, 1.00] pct
                   (breath.min_tp_pct=0.62, breath.max_tp_pct=1.00).
  C2p  param       v5.1 + breath.shock_mult=4.0.
  C3p  param       v5.1 + both of the above.

B0 is additionally run a second time (arm label B0bis, identical config
content) for the REPLAY-DETERMINISM check (Task C3): the two engine
reports must be identical after normalization of wall-clock fields.

Nothing here touches ennead/configs/live.json (params are applied to
/temp copies only), ennead/live/, or the real runs/live/ ledgers — all
journals go to runs/v51-validation/<arm>/<symbol>/.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE = Path("/home/z/my-project")
WORK = Path("/tmp/v51val")                     # temp configs + A0 staging root
LIVE_JSON = BASE / "ennead" / "configs" / "live.json"   # READ ONLY, never edited
V50_SNAPSHOT = BASE / "ennead" / "RELEASES" / "ennead-v5.0"  # frozen, never touched
DATA_DIR = BASE / "scripts" / "v43-validation-data"      # PRIMARY (charter) window
WIN2_DIR = BASE / "scripts" / "v4-validation-data"       # SUPPLEMENTARY real window
OUT_ROOT = BASE / "runs" / "v51-validation"              # primary journals + artifacts
OUT2_ROOT = BASE / "runs" / "v51-validation-win2"        # supplementary artifacts
RESULTS_JSON = BASE / "scripts" / "v51-validation-results.json"

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
WARMUP = 350                                    # as in the v4.5 harness / live.json

# arm -> (code PYTHONPATH, config overrides over live.json)
ARMS: Dict[str, Dict[str, Any]] = {
    "A0":   {"py_path": "V50_ROOT", "overrides": {}},
    "B0":   {"py_path": "WORKTREE", "overrides": {}},
    "C1p":  {"py_path": "WORKTREE", "overrides": {
        "breath": {"min_tp_pct": 0.62, "max_tp_pct": 1.00}}},
    "C2p":  {"py_path": "WORKTREE", "overrides": {
        "breath": {"shock_mult": 4.0}}},
    "C3p":  {"py_path": "WORKTREE", "overrides": {
        "breath": {"min_tp_pct": 0.62, "max_tp_pct": 1.00, "shock_mult": 4.0}}},
}
DETERMINISM_ARM = "B0bis"   # B0 re-run, same config content, Task C3


# --------------------------------------------------------------------------- #
# preparation
# --------------------------------------------------------------------------- #
def deep_patch(cfg: dict, overrides: dict) -> None:
    for k, v in overrides.items():
        if isinstance(v, dict):
            deep_patch(cfg.setdefault(k, {}), v)
        else:
            cfg[k] = v


def prepare() -> Dict[str, str]:
    """Temp configs per arm + the A0 read-only staging root. Returns
    {arm: config path}. The v5.0 snapshot is used through a SYMLINK —
    the snapshot tree itself is never modified."""
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "cfg").mkdir(exist_ok=True)
    v50_root = WORK / "roots" / "v50"
    v50_root.mkdir(parents=True, exist_ok=True)
    link = v50_root / "ennead"
    if not link.exists():
        link.symlink_to(V50_SNAPSHOT)
        # sanity: the link must resolve INTO the snapshot, never out of it
        assert link.resolve() == V50_SNAPSHOT.resolve(), "A0 staging root broken"

    base_cfg = json.loads(LIVE_JSON.read_text())
    base_cfg["engine"]["warmup_bars"] = WARMUP      # harness convention (already 350)
    paths: Dict[str, str] = {}
    for arm, spec in ARMS.items():
        cfg = json.loads(json.dumps(base_cfg))      # deep copy
        deep_patch(cfg, spec["overrides"])
        p = WORK / "cfg" / f"{arm}.json"
        p.write_text(json.dumps(cfg, indent=1))
        paths[arm] = str(p)
    # determinism re-run: byte-identical config content to B0
    p = WORK / "cfg" / f"{DETERMINISM_ARM}.json"
    p.write_text((WORK / "cfg" / "B0.json").read_text())
    paths[DETERMINISM_ARM] = str(p)
    return paths


def py_path_of(arm: str) -> str:
    spec = ARMS.get(arm)
    if spec is None:                       # B0bis -> B0's tree
        spec = ARMS["B0"]
    if spec["py_path"] == "V50_ROOT":
        return str(WORK / "roots" / "v50")
    return str(BASE)


# --------------------------------------------------------------------------- #
# child mode: one (arm, symbol) replay
# --------------------------------------------------------------------------- #
def do_run(arm: str, symbol: str, cfg_path: str, outdir: Path,
           journal_root: str, data_dir: Path = DATA_DIR) -> int:
    # imports resolve from THIS process's PYTHONPATH (set by the parent)
    from ennead.core.config import Config          # noqa: E402
    from ennead.core.types import Candle            # noqa: E402
    from ennead.engine import EnneadEngine          # noqa: E402
    import ennead as _pkg                           # noqa: E402

    rows = [json.loads(x) for x in
            (data_dir / f"{symbol}_1m.jsonl").read_text().splitlines() if x.strip()]
    candles = [Candle(idx=i, ts=int(r["ts"]), open=float(r["open"]),
                      high=float(r["high"]), low=float(r["low"]),
                      close=float(r["close"]), volume=float(r["volume"]),
                      taker_buy=float(r.get("taker_buy", 0.0)),
                      trades=int(r.get("trades", 0)))
               for i, r in enumerate(rows)]

    config = Config.load(Path(cfg_path))
    # B0bis (the determinism re-run) deliberately shares B0's journal_dir:
    # identical config content (including the digest) — the two engine
    # reports must then be identical after wall-clock normalization only.
    j_arm = "B0" if arm == DETERMINISM_ARM else arm
    config.set("scribe.journal_dir", f"{journal_root}/{j_arm}/{symbol}")
    t0 = time.time()
    eng = EnneadEngine(config, iter(candles), log_tag=f"v51:{arm}:{symbol}")
    report = eng.run()
    dt = time.time() - t0

    summary = extract(report, arm=arm, symbol=symbol,
                      code_file=f"{getattr(_pkg, '__file__', '?')} => "
                                f"{os.path.realpath(getattr(_pkg, '__file__', ''))}",
                      cfg_path=cfg_path, bars=len(candles), secs=round(dt, 2))
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "engine-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1, default=str))
    (outdir / "run.json").write_text(json.dumps(summary, indent=1))
    t = summary
    print(f"  done {arm}/{symbol}: bars={t['bars']} trades={t['trades']} "
          f"net={t['net_pnl']:+.2f} fees={t['fees_total']:.2f} "
          f"det={t['detections']} icBlk={t['blocked_ic_dishonest']} "
          f"costBlk={t['blocked_cost']} zBlk={t['blocked_z']} "
          f"qFloor={t['quality_floor_blocks']} silent={t['engine_silent_alerts']} "
          f"rescales={t['scale_rescales']} [{t['secs']}s]")
    return 0


def extract(report: Dict[str, Any], arm: str, symbol: str, code_file: str,
            cfg_path: str, bars: int, secs: float) -> Dict[str, Any]:
    trades = report.get("trades") or []
    acc = report.get("account") or {}
    bots = report.get("bots") or {}
    fov = dict(bots.get("fovea", {}).get("metrics", {}) or {})
    trg = dict(bots.get("trigger", {}).get("metrics", {}) or {})
    imm = dict(bots.get("immune", {}).get("metrics", {}) or {})
    brt = dict(bots.get("breath", {}).get("metrics", {}) or {})
    ledger = report.get("ledger") or {}
    health = report.get("health") or {}

    wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
    losses = len(trades) - wins
    pnls_r = [float(t.get("pnl_r") or 0.0) for t in trades]

    # equity path over closed trades (exit order); drawdown vs running peak
    ordered = sorted(trades, key=lambda t: (t.get("exit_idx") or 0))
    initial = float(acc.get("initial_equity", 10000.0))
    eq, peak = initial, initial
    maxdd_usd = maxdd_pct = 0.0
    for t in ordered:
        eq += float(t.get("pnl") or 0.0)
        peak = max(peak, eq)
        dd = peak - eq
        if dd > maxdd_usd:
            maxdd_usd = dd
            maxdd_pct = (dd / peak * 100.0) if peak > 0 else 0.0

    reasons: Dict[str, int] = {}
    for t in trades:
        reasons[str(t.get("exit_reason") or "?")] = reasons.get(str(t.get("exit_reason") or "?"), 0) + 1

    return {
        "arm": arm, "symbol": symbol,
        "code_file": code_file, "config": cfg_path,
        "bars": bars, "secs": secs,
        "trades": len(trades), "wins": wins, "losses": losses,
        "win_rate": round(wins / len(trades), 4) if trades else None,
        "net_pnl": round(float(acc.get("session_pnl", 0.0)), 4),
        "fees_total": round(float(acc.get("fees_total", 0.0)), 4),
        "avg_pnl_r": round(sum(pnls_r) / len(pnls_r), 4) if pnls_r else None,
        "equity_end": round(float(acc.get("equity", initial)), 4),
        "initial_equity": initial,
        "max_drawdown_usd": round(maxdd_usd, 4),
        "max_drawdown_pct": round(maxdd_pct, 4),
        "detections": int(fov.get("events_long", 0) + fov.get("events_short", 0)),
        "vrc_candidates": int(fov.get("vrc_candidates", 0)),
        "blocked_z": int(fov.get("vrc_blocked_z", 0)),
        "blocked_ic_dishonest": int(fov.get("vrc_blocked_ic_dishonest", 0)),
        "blocked_cost": int(fov.get("vrc_blocked_cost", 0)),
        "blocked_edge": int(fov.get("vrc_blocked_edge", 0)),
        "blocked_direction": int(fov.get("vrc_blocked_direction", 0)),
        "blocked_total": int(fov.get("vrc_blocked_total", 0)),
        "quality_floor_blocks": int(trg.get("blocked_quality_floor", 0)),
        "fires_blocked_no_ammo": int(trg.get("fires_blocked_no_ammo", 0)),
        "engine_silent_alerts": int(imm.get("engine_silent_alerts", 0)),
        "cod_190": int(ledger.get("cod_190", 0)),
        "cod_191": int(ledger.get("cod_191", 0)),
        "scale_rescales": int(fov.get("vrc_scale_rescales", 0)),
        "scale_learner": fov.get("scale_learner"),
        "scale_eff_bps_end": fov.get("vrc_scale_eff_bps"),
        "shock_exits": int(brt.get("shocks", 0)),
        "tp_hits": int(brt.get("tp_hits", 0)),
        "sl_hits": int(brt.get("sl_hits", 0)),
        "exit_reasons": reasons,
        "halts": len(report.get("halts") or []),
        "patches": len(report.get("patches") or []),
        "health_alerts": dict(health.get("alerts") or {}),
        "journal_lines": int((report.get("journal") or {}).get("journal_lines", 0)),
    }


# --------------------------------------------------------------------------- #
# parent mode: orchestration
# --------------------------------------------------------------------------- #
def run_child(arm: str, symbol: str, cfg_path: str,
             out_root: Path = OUT_ROOT,
             journal_root: str = "runs/v51-validation",
             data_dir: Path = DATA_DIR) -> Dict[str, Any]:
    outdir = out_root / arm / symbol
    if not (outdir / "run.json").exists():
        env = dict(os.environ)
        env["PYTHONPATH"] = py_path_of(arm)
        env.pop("MYPYPATH", None)
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--run",
             arm, symbol, cfg_path, str(outdir), journal_root, str(data_dir)],
            cwd=str(BASE), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        if proc.returncode != 0:
            print(proc.stdout[-4000:])
            raise RuntimeError(f"child failed: {arm}/{symbol} rc={proc.returncode}")
        lines = [l for l in proc.stdout.splitlines() if l.strip()]
        if lines:
            print(lines[-1])          # child's one-line summary
    return json.loads((outdir / "run.json").read_text())


def agg(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(runs)
    trades = sum(r["trades"] for r in runs)
    wins = sum(r["wins"] for r in runs)
    rs = [r["avg_pnl_r"] for r in runs if r["avg_pnl_r"] is not None]
    return {
        "symbols": n,
        "trades": trades,
        "wins": wins,
        "losses": trades - wins,
        "win_rate": round(wins / trades, 4) if trades else None,
        "net_pnl": round(sum(r["net_pnl"] for r in runs), 4),
        "fees_total": round(sum(r["fees_total"] for r in runs), 4),
        "avg_pnl_r": round(sum(rs) / len(rs), 4) if rs else None,
        "worst_drawdown_usd": round(max((r["max_drawdown_usd"] for r in runs), default=0.0), 4),
        "detections": sum(r["detections"] for r in runs),
        "vrc_candidates": sum(r["vrc_candidates"] for r in runs),
        "blocked_z": sum(r["blocked_z"] for r in runs),
        "blocked_ic_dishonest": sum(r["blocked_ic_dishonest"] for r in runs),
        "blocked_cost": sum(r["blocked_cost"] for r in runs),
        "blocked_edge": sum(r["blocked_edge"] for r in runs),
        "quality_floor_blocks": sum(r["quality_floor_blocks"] for r in runs),
        "engine_silent_alerts": sum(r["engine_silent_alerts"] for r in runs),
        "cod_190": sum(r["cod_190"] for r in runs),
        "cod_191": sum(r["cod_191"] for r in runs),
        "scale_rescales": sum(r["scale_rescales"] for r in runs),
        "shock_exits": sum(r["shock_exits"] for r in runs),
        "tp_hits": sum(r["tp_hits"] for r in runs),
        "sl_hits": sum(r["sl_hits"] for r in runs),
        "halts": sum(r["halts"] for r in runs),
        "patches": sum(r["patches"] for r in runs),
        "equity_by_symbol": {r["symbol"]: r["equity_end"] for r in runs},
    }


def delta(b: Dict[str, Any], a: Dict[str, Any]) -> Dict[str, Any]:
    keys = ["trades", "wins", "losses", "net_pnl", "fees_total", "avg_pnl_r",
            "worst_drawdown_usd", "detections", "vrc_candidates", "blocked_z",
            "blocked_ic_dishonest", "blocked_cost", "quality_floor_blocks",
            "engine_silent_alerts", "cod_190", "cod_191", "scale_rescales"]
    out: Dict[str, Any] = {}
    for k in keys:
        bv, av = b.get(k), a.get(k)
        if isinstance(bv, (int, float)) and isinstance(av, (int, float)):
            out[k] = {"A0": av, "B0": bv, "delta": round(bv - av, 4)}
    out["win_rate"] = {"A0": a.get("win_rate"), "B0": b.get("win_rate")}
    return out


# ---- Task C3: replay determinism -------------------------------------------
_DROP_KEYS = {"ts", "started_ts", "ended_ts", "opened_ts", "closed_ts",
              "config_digest", "session_stamp", "path", "journal_path"}


def normalize(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: normalize(v) for k, v in obj.items() if k not in _DROP_KEYS}
    if isinstance(obj, list):
        return [normalize(v) for v in obj]
    if isinstance(obj, str) and ("session-" in obj or "v51-validation" in obj):
        return "<SESSION>"
    return obj


def determinism_check() -> Dict[str, Any]:
    import hashlib
    out: Dict[str, Any] = {"compared": [], "identical": True, "per_symbol": {}}
    for sym in SYMBOLS:
        p1 = OUT_ROOT / "B0" / sym / "engine-report.json"
        p2 = OUT_ROOT / DETERMINISM_ARM / sym / "engine-report.json"
        r1, r2 = json.loads(p1.read_text()), json.loads(p2.read_text())
        n1, n2 = normalize(r1), normalize(r2)
        h1 = hashlib.sha256(json.dumps(n1, sort_keys=True, default=str).encode()).hexdigest()
        h2 = hashlib.sha256(json.dumps(n2, sort_keys=True, default=str).encode()).hexdigest()
        same = h1 == h2
        entry = {"sha256_run1": h1[:16], "sha256_run2": h2[:16], "identical": same}
        if not same:
            out["identical"] = False
            diffs: List[str] = []

            def walk(a: Any, b: Any, prefix: str) -> None:
                if type(a) is not type(b):
                    diffs.append(f"{prefix}: type {type(a).__name__}!={type(b).__name__}")
                    return
                if isinstance(a, dict):
                    for k in sorted(set(a) | set(b)):
                        if k not in a:
                            diffs.append(f"{prefix}.{k}: only-run2")
                        elif k not in b:
                            diffs.append(f"{prefix}.{k}: only-run1")
                        else:
                            walk(a[k], b[k], f"{prefix}.{k}")
                elif isinstance(a, list):
                    if len(a) != len(b):
                        diffs.append(f"{prefix}: len {len(a)}!={len(b)}")
                    for i, (x, y) in enumerate(zip(a, b)):
                        walk(x, y, f"{prefix}[{i}]")
                elif a != b:
                    diffs.append(f"{prefix}: {a!r} != {b!r}")

            walk(n1, n2, "$")
            entry["first_diffs"] = diffs[:12]
        out["compared"].append(sym)
        out["per_symbol"][sym] = entry
    return out


def verdicts(totals: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    b0 = totals["B0"]
    out: Dict[str, Any] = {}
    for arm in ["C1p", "C2p", "C3p"]:
        t = totals[arm]
        beats = t["net_pnl"] > b0["net_pnl"]
        zeroed = (b0["trades"] > 0 and t["trades"] == 0)
        never_traded = (t["trades"] == 0)
        out[arm] = {
            "net_pnl": t["net_pnl"], "b0_net_pnl": b0["net_pnl"],
            "beats_B0_on_net_pnl": beats,
            "trades": t["trades"], "b0_trades": b0["trades"],
            "param_zeroed_cadence": zeroed,
            "arm_ever_traded": not never_traded,
            "honesty": "breath-internal geometry only — no entry gate, "
                        "threshold, cost-gate or IC param touched",
            "blocks_z": t["blocked_z"], "blocks_ic": t["blocked_ic_dishonest"],
            "blocks_cost": t["blocked_cost"], "q_floor": t["quality_floor_blocks"],
        }
    return out


def fmt(v: Any, w: int = 8) -> str:
    if v is None:
        return "—".rjust(w)
    if isinstance(v, float):
        return f"{v:>{w}.2f}"
    return str(v).rjust(w)


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--run":
        # argv: --run ARM SYMBOL CFG OUTDIR JOURNAL_ROOT [DATA_DIR]
        _, _, arm, symbol, cfg_path, outdir, jroot = sys.argv[:7]
        data_dir = Path(sys.argv[7]) if len(sys.argv) > 7 else DATA_DIR
        return do_run(arm, symbol, cfg_path, Path(outdir), jroot, data_dir)

    t_start = time.time()
    print("ENNEAD v5.1 A/B validation — Step C (constitution: A/B on real "
          "tapes before any live.json change)")
    print(f"tapes: {DATA_DIR} (5x 1m, full length) | warmup {WARMUP} | "
          f"live.json: READ-ONLY, params applied to /tmp copies\n")
    cfgs = prepare()

    order = ["A0", "B0", DETERMINISM_ARM, "C1p", "C2p", "C3p"]
    per: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for arm in order:
        print(f"[{arm}] pythonpath={py_path_of(arm)}")
        for sym in SYMBOLS:
            per.setdefault(arm, {})[sym] = run_child(arm, sym, cfgs[arm])

    totals = {arm: agg(list(runs.values())) for arm, runs in per.items()}

    # ---- SUPPLEMENTARY real window (v4 tapes, Dec 10): the charter window is
    # honestly silent under v5.1, so the code delta is re-measured on the only
    # other real 1m tape set in the repo. Param arms are excluded: where B0
    # refuses to trade, breath geometry has no PnL pathway to discriminate.
    print(f"\n[SUPPLEMENTARY window] {WIN2_DIR} (A0/B0 only)")
    per2: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for arm in ["A0", "B0"]:
        for sym in SYMBOLS:
            per2.setdefault(arm, {})[sym] = run_child(
                arm, sym, cfgs[arm], out_root=OUT2_ROOT,
                journal_root="runs/v51-validation-win2", data_dir=WIN2_DIR)
    totals2 = {arm: agg(list(runs.values())) for arm, runs in per2.items()}
    for arm in ["A0", "B0"]:
        t = totals2[arm]
        print(f"  {arm}: trades={t['trades']} net={t['net_pnl']:+.2f} "
              f"fees={t['fees_total']:.2f} det={t['detections']} "
              f"rescales={t['scale_rescales']} icBlk={t['blocked_ic_dishonest']} "
              f"costBlk={t['blocked_cost']} silent={t['engine_silent_alerts']} "
              f"cod190={t['cod_190']} cod191={t['cod_191']}")

    # ---- tables -----------------------------------------------------------
    print("\n" + "=" * 118)
    print("PER-ARM TOTALS (5 symbols each)")
    print("=" * 118)
    hdr = (f"{'arm':6s} {'tr':>4} {'wins':>5} {'WR':>6} {'net$':>10} {'fees$':>8} "
           f"{'avgR':>7} {'maxDD$':>8} {'det':>5} {'zBlk':>5} {'icBlk':>5} "
           f"{'costBlk':>7} {'qFlr':>5} {'silent':>6} {'190':>4} {'191':>4} "
           f"{'rsc':>4} {'shock':>5} {'tp':>4} {'sl':>4}")
    print(hdr)
    for arm in ["A0", "B0", "C1p", "C2p", "C3p"]:
        t = totals[arm]
        print(f"{arm:6s} {t['trades']:>4} {t['wins']:>5} "
              f"{fmt((t['win_rate'] or 0)*100 if t['win_rate'] is not None else None, 5)+'%':>6} "
              f"{t['net_pnl']:>+10.2f} {t['fees_total']:>8.2f} {fmt(t['avg_pnl_r'],7)} "
              f"{t['worst_drawdown_usd']:>8.2f} {t['detections']:>5} {t['blocked_z']:>5} "
              f"{t['blocked_ic_dishonest']:>5} {t['blocked_cost']:>7} "
              f"{t['quality_floor_blocks']:>5} {t['engine_silent_alerts']:>6} "
              f"{t['cod_190']:>4} {t['cod_191']:>4} {t['scale_rescales']:>4} "
              f"{t['shock_exits']:>5} {t['tp_hits']:>4} {t['sl_hits']:>4}")

    print("\nPER-SYMBOL net / equity-end")
    sym_hdr = f"{'symbol':9s}" + "".join(f"{a:>20s}" for a in ["A0", "B0", "C1p", "C2p", "C3p"])
    print(sym_hdr)
    for sym in SYMBOLS:
        row = f"{sym:9s}"
        for a in ["A0", "B0", "C1p", "C2p", "C3p"]:
            r = per[a][sym]
            row += f"{r['net_pnl']:+12.2f}/{r['equity_end']:8.0f}"
        print(row)

    det = determinism_check()
    print("\nTASK C3 — replay determinism (B0 run twice, engine reports "
          "normalized for wall-clock/session-path fields):")
    for sym, e in det["per_symbol"].items():
        tag = "IDENTICAL" if e["identical"] else "DIFFERS"
        line = f"  {sym:9s} {tag}  {e['sha256_run1']} vs {e['sha256_run2']}"
        if not e["identical"]:
            line += f"  first diffs: {e.get('first_diffs')}"
        print(line)

    print("\nTASK C2 verdicts (param arms vs B0):")
    v = verdicts(totals)
    for arm, d in v.items():
        print(f"  {arm}: net {d['net_pnl']:+.2f} vs B0 {d['b0_net_pnl']:+.2f} "
              f"-> beats_B0={d['beats_B0_on_net_pnl']} trades={d['trades']}/{d['b0_trades']} "
              f"zeroed={d['param_zeroed_cadence']} | {d['honesty']}")

    b0a0 = delta(totals["B0"], totals["A0"])
    print("\nB0 - A0 (the v5.1 code delta on the same tapes/config):")
    for k, d in b0a0.items():
        print(f"  {k:26s} A0={d['A0']!s:>10}  B0={d['B0']!s:>10}  "
              f"delta={d.get('delta', d.get('B0'))}")

    zero_arms = [a for a in ["A0", "B0", "C1p", "C2p", "C3p"]
                 if totals[a]["trades"] == 0]
    if zero_arms:
        print(f"\nNOTE: arms with ZERO trades across all 5 symbols: {zero_arms} "
              "(the window may be honestly silent — a finding, not a failure).")

    results = {
        "meta": {
            "step": "C — v5.1 A/B validation",
            "tapes": str(DATA_DIR), "symbols": SYMBOLS, "warmup": WARMUP,
            "live_json": str(LIVE_JSON), "live_json_touched": False,
            "arms": {a: {"pythonpath": py_path_of(a),
                         "overrides": ARMS[a]["overrides"]}
                     for a in ARMS},
            "determinism_arm": DETERMINISM_ARM,
            "code_delta_files": ["ennead/ai/agents.py (new)",
                                  "bots/* v5.1 wiring", "core/events.py",
                                  "engine.py", "tools/*"],
            "wall_secs": round(time.time() - t_start, 1),
        },
        "totals": totals,
        "per_run": per,
        "b0_vs_a0": b0a0,
        "determinism": det,
        "verdicts": v,
        "zero_trade_arms": zero_arms,
        "supplementary_v4_window": {
            "tapes": str(WIN2_DIR),
            "note": "second real 1m window (repo has only these two); param "
                    "arms omitted — B0 is honestly silent there, so breath "
                    "geometry has no PnL pathway to discriminate",
            "totals": totals2, "per_run": per2,
        },
    }
    RESULTS_JSON.write_text(json.dumps(results, indent=1, default=str))
    print(f"\nsaved: {RESULTS_JSON}  ({results['meta']['wall_secs']}s wall)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
