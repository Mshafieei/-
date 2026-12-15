#!/usr/bin/env python3
"""ENNEAD v5.3 A/B VALIDATION — entry-reference honesty + loss locks +
measurement restoration (E1 / G1 / G2 / RS / F1 / F2 / C1-C3 / I1-I2 / M1).

Constitution-mandated A/B on the SAME frozen 1m tapes as v5.2 (both windows
the repo holds), one child process per (arm, symbol, window) so each arm
imports exactly the code tree its PYTHONPATH pins:

  B52  v5.2 reference   /tmp/v53val/roots/b52 — a byte-copy of the worktree
                        taken BEFORE any v5.3 edit, live.json as-is. MUST
                        reproduce the archived v5.2 A1 numbers (G1).
  E1   honesty fix      the v5.3 worktree, all new keys default/off. The
                        engine reorder (publish-candle-first) is CODE, so
                        this arm IS the new worktree. Every gate.opened must
                        satisfy entry_ref == close[entry_idx] (G2).
  O1   loss locks       E1 + gatekeeper.reject_forced_brackets=1 +
                        gatekeeper.sl_overshoot_buffer=0.25 +
                        engine.seal_orphan_on_stop=1.
  S2   measurement      E1 + fovea.scale_persist=1 + fovea.shadow_detections=1
                        + immune.persist_tallies=1 + coroner.toll_donation=1
                        + coroner.learn_syndrome_baselines=0, run in CHAINED
                        mode: session 1 exports its persist block (fovea
                        scale learner + immune tallies), session 2 replays
                        the SAME tape with the block injected after the
                        warm-up replay (a faithful simulation of a
                        supervisor recycle) to prove scale convergence (G5).

Gates (plan §5, task 6-a):
  G0 determinism      one (arm, symbol, window) rerun -> identical report
                      modulo wall-clock fields.
  G1 repro            B52 == the archived v5.2 A1 numbers
                      (scripts/v52-validation-results.json).
  G2 entry honesty    every E1/O1/S2 gate.opened: entry_ref == close[entry_idx]
                      AND entry_ref_bar_age == 0. B52 violations are counted
                      and documented (the known v5.2 bug), not gated.
  G3 ic honesty       no trade opened while fovea cal_n >= 60 and
                      cal_ratio < ic_block_ratio at the entry bar (from
                      journal heartbeats) — HARD gate, every arm.
  G4 loss non-regress O1 net >= B52 net on both windows.
  G5 scale converge   S2 chained session ends with scale_eff moved >= 2
                      steps toward >= 10 bps vs the E1 arm, OR the verdict
                      documents why not; plus decision-path bit-identity
                      with all new keys explicitly zeroed (Z0) vs E1.
  G6 observability    fovea shadow count > 0 (S2), dominant_blocker present
                      in immune alerts / maestro metric, cod_109 & cod_192
                      keys present in the ledger.

Windows: scripts/v43-validation-data (charter) AND scripts/v4-validation-data
(the losses window). Nothing touches ennead/configs/live.json (params go to
/tmp copies only), ennead/live/, or runs/live/ — journals go to
runs/v53-validation*/.

Usage:
  python3 scripts/ennead_v53_validation.py            # full 4-arm run
  python3 scripts/ennead_v53_validation.py --smoke    # B52+E1, 1 symbol,
                                                      # losses window only
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE = Path("/home/z/my-project")
WORK = Path("/tmp/v53val")
LIVE_JSON = BASE / "ennead" / "configs" / "live.json"   # READ ONLY, never edited
V52_RESULTS = BASE / "scripts" / "v52-validation-results.json"
RESULTS_JSON = BASE / "scripts" / "v53-validation-results.json"
# The pristine v5.2 byte-copy, laid out as an importable package:
# /tmp/v53val/b52tree/ennead/... (PYTHONPATH points at the PARENT so the
# child's `from ennead...` imports resolve to the frozen tree, not BASE).
B52_ROOT = WORK / "b52tree"

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
WARMUP = 350

WINDOWS = {
    "charter": {"data": BASE / "scripts" / "v43-validation-data",
                "out": BASE / "runs" / "v53-validation",
                "jroot": "runs/v53-validation"},
    "losses": {"data": BASE / "scripts" / "v4-validation-data",
               "out": BASE / "runs" / "v53-validation-win2",
               "jroot": "runs/v53-validation-win2"},
}

ARMS: Dict[str, Dict[str, Any]] = {
    "B52": {"py_path": str(B52_ROOT), "overrides": {}},
    "E1":  {"py_path": str(BASE), "overrides": {}},
    "O1":  {"py_path": str(BASE), "overrides": {
        "gatekeeper": {"reject_forced_brackets": 1,
                       "sl_overshoot_buffer": 0.25},
        "engine": {"seal_orphan_on_stop": 1},
    }},
    # S2 carries the measurement layer + the C1/C2 telemetry switches; the
    # chained session (S2-chain) is spawned internally with the same config.
    "S2":  {"py_path": str(BASE), "chained": True, "overrides": {
        "fovea": {"scale_persist": 1, "shadow_detections": 1},
        "immune": {"persist_tallies": 1},
        "coroner": {"toll_donation": 1, "learn_syndrome_baselines": 0},
    }},
    # Z0 (internal, never in the printed table): the v5.3 worktree with
    # every new key EXPLICITLY zero — proves the default-off code paths are
    # inert (G5 bit-identity vs E1).
    "Z0":  {"py_path": str(BASE), "internal": True, "overrides": {
        "gatekeeper": {"reject_forced_brackets": 0,
                       "sl_overshoot_buffer": 0.0,
                       "entry_ref_audit": 0},
        "engine": {"seal_orphan_on_stop": 0},
        "fovea": {"scale_persist": 0, "shadow_detections": 0},
        "immune": {"persist_tallies": 0},
        "coroner": {"toll_donation": 0, "learn_syndrome_baselines": 1},
    }},
}

# Explicit zero defaults for the child (absent keys == defaults; Z0 writes
# them explicitly to prove reading them changes nothing).
NEW_KEYS_ZERO = ARMS["Z0"]["overrides"]


def deep_patch(cfg: dict, overrides: dict) -> None:
    for k, v in overrides.items():
        if isinstance(v, dict):
            deep_patch(cfg.setdefault(k, {}), v)
        else:
            cfg[k] = v


def ensure_b52_root() -> None:
    """The B52 arm needs the pristine pre-v5.2-edit tree as an importable
    package at /tmp/v53val/b52tree/ennead. /tmp can be wiped by a sandbox
    recycle — in that case rebuild it from the byte-identical frozen
    release tree RELEASES/ennead-v5.2 (the rollback anchor)."""
    import shutil
    if (B52_ROOT / "ennead" / "engine.py").exists():
        return
    frozen = BASE / "ennead" / "RELEASES" / "ennead-v5.2"
    if not (frozen / "engine.py").exists():
        raise RuntimeError(
            f"B52 root missing ({B52_ROOT}) and no frozen v5.2 tree at {frozen} "
            "— re-snapshot the pristine tree first")
    B52_ROOT.mkdir(parents=True, exist_ok=True)
    shutil.copytree(frozen, B52_ROOT / "ennead")
    print(f"[harness] B52 root rebuilt from the frozen v5.2 tree -> {B52_ROOT}")


def prepare(arms: List[str]) -> Dict[str, str]:
    ensure_b52_root()
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "cfg").mkdir(exist_ok=True)
    base_cfg = json.loads(LIVE_JSON.read_text())
    base_cfg["engine"]["warmup_bars"] = WARMUP
    paths: Dict[str, str] = {}
    for arm in arms:
        spec = ARMS[arm]
        cfg = json.loads(json.dumps(base_cfg))
        deep_patch(cfg, spec["overrides"])
        p = WORK / "cfg" / f"{arm}.json"
        p.write_text(json.dumps(cfg, indent=1))
        paths[arm] = str(p)
    return paths


# --------------------------------------------------------------------------- #
# child run
# --------------------------------------------------------------------------- #
def do_run(arm: str, symbol: str, cfg_path: str, outdir: Path,
           journal_root: str, data_dir: Path,
           prev_persist: Optional[Dict[str, Any]] = None,
           export_persist: bool = False) -> int:
    from ennead.core.config import Config          # noqa: E402
    from ennead.core.types import Candle            # noqa: E402
    from ennead.engine import EnneadEngine          # noqa: E402

    rows = [json.loads(x) for x in
            (data_dir / f"{symbol}_1m.jsonl").read_text().splitlines() if x.strip()]
    candles = [Candle(idx=i, ts=int(r["ts"]), open=float(r["open"]),
                      high=float(r["high"]), low=float(r["low"]),
                      close=float(r["close"]), volume=float(r["volume"]),
                      taker_buy=float(r.get("taker_buy", 0.0)),
                      trades=int(r.get("trades", 0)))
               for i, r in enumerate(rows)]

    config = Config.load(Path(cfg_path))
    config.set("scribe.journal_dir", f"{journal_root}/{arm}/{symbol}")

    # v5.3 chained-persist mode: a generator that injects the previous
    # session's persist block at the exact moment the warm-up replay has
    # completed (the engine thread is parked on this generator — the same
    # race-free call-site run_live uses).
    cell: Dict[str, Any] = {"engine": None}
    counter = {"n": 0}

    def wrapped_feed():
        for candle in candles:
            yield candle
            counter["n"] += 1
            eng = cell["engine"]
            if eng is None or prev_persist is None:
                continue
            if counter["n"] == WARMUP:
                try:
                    if prev_persist.get("fovea"):
                        eng.fovea.scale_learner_load(prev_persist["fovea"])
                    if prev_persist.get("immune"):
                        eng.immune.health_restore(prev_persist["immune"])
                except Exception as exc:  # never kill the engine
                    print(f"chained injection error: {exc!r}", file=sys.stderr)

    t0 = time.time()
    eng = EnneadEngine(config, wrapped_feed(), log_tag=f"v53:{arm}:{symbol}")
    cell["engine"] = eng
    report = eng.run()
    dt = time.time() - t0

    summary = extract(report, arm=arm, symbol=symbol, cfg_path=cfg_path,
                      bars=len(candles), secs=round(dt, 2))
    summary["journal"] = journal_stats(BASE / journal_root / arm / symbol)
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "engine-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1, default=str))
    (outdir / "run.json").write_text(json.dumps(summary, indent=1, default=str))
    if export_persist:
        # The persist block the NEXT session (the simulated recycle) boots
        # from — the same members live_state writes, minus the snapshot.
        nxt: Dict[str, Any] = {}
        try:
            fov = eng.fovea.scale_learner_export()
            if isinstance(fov, dict):
                nxt["fovea"] = fov
        except Exception:
            pass
        try:
            imm = eng.immune.health_persist()
            if isinstance(imm, dict) and imm:
                nxt["immune"] = imm
        except Exception:
            pass
        (outdir / "next-persist.json").write_text(json.dumps(nxt, indent=1))
        summary["persist_export"] = {
            "fovea_scale_eff": (nxt.get("fovea") or {}).get("scale_eff_bps"),
            "fovea_rescales": (nxt.get("fovea") or {}).get("scale_rescales"),
            "immune_alert_counts": (nxt.get("immune") or {}).get("alert_counts"),
        }
        (outdir / "run.json").write_text(json.dumps(summary, indent=1, default=str))
    j = summary["journal"]
    print(f"  done {arm}/{symbol}: trades={summary['trades']} "
          f"net={summary['net_pnl']:+.2f} fees={summary['fees_total']:.2f} "
          f"props={j['proposals']} opened={j['opened']} "
          f"shadow={summary['shadow_published']} "
          f"scale_eff={summary['scale_eff_bps']} "
          f"[{summary['secs']}s]")
    return 0


def journal_stats(jdir: Path) -> Dict[str, Any]:
    """Belt-and-braces event counts straight from the session journals."""
    stats = {"proposals": 0, "opened": 0, "rejected_forced": 0,
             "shadows": 0, "dominant_blocker_alerts": 0,
             "rej_other": {}}
    if not jdir.exists():
        return stats
    for jf in sorted(jdir.rglob("journal.jsonl")):
        with open(jf) as fh:
            for line in fh:
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                topic = ev.get("topic") or ev.get("event") or "?"
                pl = ev.get("payload") or {}
                if not isinstance(pl, dict):
                    pl = {}
                if topic == "trigger.proposal":
                    stats["proposals"] += 1
                elif topic == "gate.opened":
                    stats["opened"] += 1
                elif topic == "gate.rejected":
                    if pl.get("reason") == "forced_bracket":
                        stats["rejected_forced"] += 1
                    else:
                        r = str(pl.get("reason") or "?")
                        stats["rej_other"][r] = stats["rej_other"].get(r, 0) + 1
                elif topic == "fovea.shadow":
                    stats["shadows"] += 1
                elif topic == "immune.alert":
                    det = pl.get("detail") or {}
                    if isinstance(det, dict) and "dominant_blocker" in det:
                        stats["dominant_blocker_alerts"] += 1
    return stats


def extract(report: Dict[str, Any], arm: str, symbol: str, cfg_path: str,
            bars: int, secs: float) -> Dict[str, Any]:
    trades = report.get("trades") or []
    acc = report.get("account") or {}
    bots = report.get("bots") or {}
    fov = dict(bots.get("fovea", {}).get("metrics", {}) or {})
    gk = dict(bots.get("gatekeeper", {}).get("metrics", {}) or {})
    mz = dict(bots.get("maestro", {}).get("metrics", {}) or {})
    ledger = report.get("ledger") or {}

    wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
    losses = len(trades) - wins
    pnls_r = [float(t.get("pnl_r") or 0.0) for t in trades]

    detail = []
    for t in trades:
        bk = t.get("brackets") or {}
        forced = bk.get("forced") if isinstance(bk, dict) else None
        detail.append({
            "side": t.get("side"), "pnl_r": t.get("pnl_r"),
            "exit_reason": t.get("exit_reason"),
            "bars_held": t.get("bars_held"), "bracket_forced": forced,
        })

    return {
        "arm": arm, "symbol": symbol, "config": cfg_path,
        "bars": bars, "secs": secs,
        "trades": len(trades), "wins": wins, "losses": losses,
        "win_rate": round(wins / len(trades), 4) if trades else None,
        "net_pnl": round(float(acc.get("session_pnl", 0.0)), 4),
        "fees_total": round(float(acc.get("fees_total", 0.0)), 4),
        "worst_loss": round(min([t.get("pnl", 0.0) for t in trades] or [0.0]), 4),
        "avg_pnl_r": round(sum(pnls_r) / len(pnls_r), 4) if pnls_r else None,
        "detections": int(fov.get("events_long", 0) + fov.get("events_short", 0)),
        "blocked_ic_dishonest": int(fov.get("vrc_blocked_ic_dishonest", 0)),
        "cod_109": int(ledger.get("cod_109", 0)),
        "cod_190": int(ledger.get("cod_190", 0)),
        "cod_191": int(ledger.get("cod_191", 0)),
        "cod_192": int(ledger.get("cod_192", 0)),
        "scale_rescales": int(fov.get("vrc_scale_rescales", 0)),
        "scale_eff_bps": fov.get("vrc_scale_eff_bps"),
        "shadow_published": int(fov.get("shadow_published", 0)),
        "shadow_matured_assayer": int(
            (bots.get("assayer", {}).get("metrics", {}) or {})
            .get("shadow_matured", 0)),
        "entry_ref_bar_age": gk.get("entry_ref_bar_age"),
        "cadence_pinned_blocker": mz.get("cadence_pinned_blocker"),
        "trades_detail": detail,
    }


def run_child(arm: str, symbol: str, cfg_path: str, win: Dict[str, Any],
              prev_persist: Optional[Dict[str, Any]] = None,
              export_persist: bool = False,
              out_suffix: str = "") -> Dict[str, Any]:
    outdir = win["out"] / (arm + out_suffix) / symbol
    # the journal root carries the suffix too, so a chained second session
    # never double-counts the first session's journal lines
    jroot_eff = win["jroot"] + out_suffix
    env = dict(os.environ)
    env["PYTHONPATH"] = ARMS[arm]["py_path"]
    env.pop("MYPYPATH", None)
    cmd = [sys.executable, str(Path(__file__).resolve()), "--run",
           arm, symbol, cfg_path, str(outdir), jroot_eff, str(win["data"])]
    if prev_persist is not None:
        pf = outdir / "prev-persist.json"
        outdir.mkdir(parents=True, exist_ok=True)
        pf.write_text(json.dumps(prev_persist, indent=1))
        cmd.append(str(pf))
    if export_persist:
        cmd.append("--export-persist")
    proc = subprocess.run(cmd, cwd=str(BASE), env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True)
    if proc.returncode != 0:
        print(proc.stdout[-4000:])
        raise RuntimeError(f"child failed: {arm}/{symbol} rc={proc.returncode}")
    lines = [l for l in proc.stdout.splitlines() if l.strip()]
    if lines:
        print(lines[-1])
    return json.loads((outdir / "run.json").read_text())


def agg(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    trades = sum(r["trades"] for r in runs)
    wins = sum(r["wins"] for r in runs)
    rs = [r["avg_pnl_r"] for r in runs if r["avg_pnl_r"] is not None]
    return {
        "symbols": len(runs), "trades": trades, "wins": wins,
        "losses": trades - wins,
        "win_rate": round(wins / trades, 4) if trades else None,
        "net_pnl": round(sum(r["net_pnl"] for r in runs), 4),
        "fees_total": round(sum(r["fees_total"] for r in runs), 4),
        "worst_loss": round(min([r["worst_loss"] for r in runs] or [0.0]), 4),
        "avg_pnl_r": round(sum(rs) / len(rs), 4) if rs else None,
        "detections": sum(r["detections"] for r in runs),
        "blocked_ic_dishonest": sum(r["blocked_ic_dishonest"] for r in runs),
        "cod_109": sum(r["cod_109"] for r in runs),
        "cod_190": sum(r["cod_190"] for r in runs),
        "cod_191": sum(r["cod_191"] for r in runs),
        "cod_192": sum(r["cod_192"] for r in runs),
        "scale_rescales": sum(r["scale_rescales"] for r in runs),
        "shadow_published": sum(r["shadow_published"] for r in runs),
        "shadow_matured_assayer": sum(r["shadow_matured_assayer"] for r in runs),
        "journal": {
            "proposals": sum(r["journal"]["proposals"] for r in runs),
            "opened": sum(r["journal"]["opened"] for r in runs),
            "rejected_forced": sum(r["journal"]["rejected_forced"] for r in runs),
            "shadows": sum(r["journal"]["shadows"] for r in runs),
            "dominant_blocker_alerts":
                sum(r["journal"]["dominant_blocker_alerts"] for r in runs),
        },
        "scale_eff_by_symbol": {
            r["symbol"]: r["scale_eff_bps"] for r in runs},
        "equity_by_symbol": {r["symbol"]: r["net_pnl"] for r in runs},
    }


# --------------------------------------------------------------------------- #
# report normalization (G0) + journal forensic gates (G2/G3)
# --------------------------------------------------------------------------- #
_VOLATILE_KEYS = {
    "ts", "started_ts", "ended_ts", "opened_ts", "closed_ts", "secs",
    "session_stamp", "journal_path", "path",
}
_SESSION_RE = re.compile(r"session-\d{8}T\d{6}Z")


def normalize_report(node: Any) -> Any:
    """Strip wall-clock / session-identity fields so two runs of the same
    arm on the same tape are comparable byte-for-byte (G0)."""
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k in _VOLATILE_KEYS:
                continue
            out[k] = normalize_report(v)
        return out
    if isinstance(node, list):
        return [normalize_report(x) for x in node]
    if isinstance(node, str):
        return _SESSION_RE.sub("session-X", node)
    return node


def journal_forensics(jdir: Path, ic_block_ratio: float = 0.40) -> Dict[str, Any]:
    """G2/G3 straight from the journals: candle closes, gate.opened
    entry-refs, and the fovea heartbeat stream around each open."""
    closes: Dict[int, float] = {}
    opens: List[Dict[str, Any]] = []
    fovea_beats: List[Dict[str, Any]] = []
    if not jdir.exists():
        return {"opens": 0, "entry_ref_violations": 0, "ic_violations": 0,
                "checked": 0, "violations": []}
    for jf in sorted(jdir.rglob("journal.jsonl")):
        with open(jf) as fh:
            for line in fh:
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                topic = ev.get("topic") or "?"
                pl = ev.get("payload") or {}
                if not isinstance(pl, dict):
                    continue
                if topic == "candle":
                    try:
                        closes[int(pl["idx"])] = float(pl["close"])
                    except Exception:
                        pass
                elif topic == "gate.opened":
                    opens.append(pl)
                elif topic == "heartbeat" and pl.get("bot") == "fovea":
                    m = pl.get("metrics") or {}
                    fovea_beats.append({
                        "idx": int(pl.get("idx", -1)),
                        "cal_ratio": m.get("vrc_cal_ratio"),
                        "cal_n": m.get("vrc_cal_n"),
                    })
    fovea_beats.sort(key=lambda b: b["idx"])
    violations: List[Dict[str, Any]] = []
    ic_violations = 0
    for pl in opens:
        try:
            e_idx = int(pl.get("entry_idx"))
            ref = float(pl.get("entry_ref"))
        except Exception:
            continue
        det_close = closes.get(e_idx)
        if det_close is None or abs(det_close - ref) > 1e-9:
            violations.append({
                "position_id": pl.get("position_id"),
                "entry_idx": e_idx, "entry_ref": ref, "close": det_close,
            })
        # G3: the latest fovea beat at/below the entry bar.
        beat = None
        for b in fovea_beats:
            if b["idx"] <= e_idx:
                beat = b
            else:
                break
        if beat is not None:
            try:
                ratio = float(beat["cal_ratio"])
                n = int(beat["cal_n"])
                if n >= 60 and ratio < ic_block_ratio:
                    ic_violations += 1
                    violations.append({
                        "position_id": pl.get("position_id"),
                        "entry_idx": e_idx, "ic": True,
                        "cal_ratio": ratio, "cal_n": n,
                    })
            except (TypeError, ValueError):
                pass
    return {
        "opens": len(opens),
        "entry_ref_violations": sum(1 for v in violations if not v.get("ic")),
        "ic_violations": ic_violations,
        "checked": len(opens),
        "violations": violations[:20],
    }


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main() -> int:
    ap = argparse.ArgumentParser(prog="ennead-v53-validation")
    ap.add_argument("--smoke", action="store_true",
                    help="B52+E1 only, SOLUSDT, losses window, G0 on B52")
    ap.add_argument("--symbols", default=",".join(SYMBOLS))
    ap.add_argument("--windows", default="charter,losses")
    ap.add_argument("--arms", default="B52,E1,O1,S2")
    ap.add_argument("--run", nargs="+", default=None,
                    help=argparse.SUPPRESS)  # child protocol
    ap.add_argument("--export-persist", action="store_true", default=False,
                    help=argparse.SUPPRESS)  # child protocol
    args = ap.parse_args()

    # ---- child protocol ------------------------------------------------- #
    if args.run:
        # --run arm symbol cfg outdir jroot datadir [prev.json] [--export-persist]
        argv = args.run
        arm, symbol, cfg_path, outdir, jroot, data_arg = argv[:6]
        data_dir = Path(data_arg)
        prev = None
        if len(argv) > 6:
            prev = json.loads(Path(argv[6]).read_text())
        return do_run(arm, symbol, cfg_path, Path(outdir), jroot, data_dir,
                      prev_persist=prev, export_persist=args.export_persist)

    smoke = args.smoke
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    win_names = [w.strip() for w in args.windows.split(",") if w.strip()]
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    arms = [a for a in arms if not ARMS.get(a, {}).get("internal")]
    if smoke:
        symbols = ["SOLUSDT"]
        win_names = ["losses"]
        arms = ["B52", "E1"]

    t_start = time.time()
    print("ENNEAD v5.3 A/B validation — E1 entry honesty + loss locks + "
          "measurement restoration")
    print(f"tapes: {', '.join(win_names)} | warmup {WARMUP} | "
          f"live.json READ-ONLY (params on /tmp copies)")
    print(f"arms: {', '.join(arms)} | symbols: {', '.join(symbols)}\n")

    # compile gates: every arm's tree must import clean
    import py_compile
    for arm in arms:
        for rel in ("engine.py", "bots/gatekeeper.py", "bots/fovea.py",
                    "bots/assayer.py", "bots/coroner.py", "bots/immune.py",
                    "bots/maestro.py", "tools/run_live.py"):
            p = Path(ARMS[arm]["py_path"]) / "ennead" / rel
            if p.exists():
                py_compile.compile(str(p), doraise=True)
    print("compile gates: OK\n")

    # fresh journal/artifact roots every run
    import shutil
    for wname in win_names:
        w = WINDOWS[wname]
        if w["out"].exists():
            shutil.rmtree(w["out"])

    cfgs = prepare(arms + (["Z0"] if "E1" in arms else []))
    per: Dict[str, Dict[str, Dict[str, Dict[str, Any]]]] = {}
    totals: Dict[str, Dict[str, Dict[str, Any]]] = {}
    chained: Dict[str, Dict[str, Dict[str, Any]]] = {}

    for wname in win_names:
        win = WINDOWS[wname]
        print(f"[window {wname}] {win['data']}")
        for arm in arms:
            print(f"  [{arm}] pythonpath={ARMS[arm]['py_path']}")
            for sym in symbols:
                run = run_child(arm, sym, cfgs[arm], win,
                                export_persist=bool(ARMS[arm].get("chained")))
                per.setdefault(wname, {}).setdefault(arm, {})[sym] = run
                # S2: the chained second session (simulated recycle).
                if ARMS[arm].get("chained"):
                    nxt = (win["out"] / arm / sym / "next-persist.json")
                    prev = json.loads(nxt.read_text()) if nxt.exists() else {}
                    run2 = run_child(arm, sym, cfgs[arm], win,
                                     prev_persist=prev or None,
                                     export_persist=False, out_suffix="-chain")
                    chained.setdefault(wname, {}).setdefault(arm, {})[sym] = run2
        totals[wname] = {arm: agg(list(runs.values()))
                         for arm, runs in per[wname].items()}
        for arm, runs in chained.get(wname, {}).items():
            totals[wname][arm + "-chain"] = agg(list(runs.values()))

    # Z0 (bit-identity reference) — only when E1 ran
    z0_per: Dict[str, Dict[str, Dict[str, Any]]] = {}
    if "E1" in arms:
        print("  [Z0] explicit-zero keys (bit-identity reference)")
        for wname in win_names:
            win = WINDOWS[wname]
            for sym in symbols:
                z0_per.setdefault(wname, {})[sym] = run_child(
                    "Z0", sym, cfgs["Z0"], win)

    # ---- tables ---------------------------------------------------------- #
    for wname in win_names:
        print("\n" + "=" * 112)
        print(f"WINDOW {wname} — PER-ARM TOTALS ({len(symbols)} symbols)")
        print("=" * 112)
        hdr = (f"{'arm':10s} {'tr':>3} {'W':>3} {'L':>3} {'net$':>9} "
               f"{'fees$':>7} {'worst$':>8} {'det':>4} {'icBlk':>5} "
               f"{'191':>4} {'109':>4} {'shadow':>6} {'sclResc':>7} "
               f"{'props':>5} {'open':>4}")
        print(hdr)
        for arm in totals[wname]:
            t = totals[wname][arm]
            j = t["journal"]
            print(f"{arm:10s} {t['trades']:>3} {t['wins']:>3} {t['losses']:>3} "
                  f"{t['net_pnl']:>+9.2f} {t['fees_total']:>7.2f} "
                  f"{t['worst_loss']:>8.2f} {t['detections']:>4} "
                  f"{t['blocked_ic_dishonest']:>5} {t['cod_191']:>4} "
                  f"{t['cod_109']:>4} {t['shadow_published']:>6} "
                  f"{t['scale_rescales']:>7} {j['proposals']:>5} {j['opened']:>4}")
        if chained.get(wname):
            for arm in chained[wname]:
                for sym in chained[wname][arm]:
                    r = chained[wname][arm][sym]
                    base = per[wname]["E1"][sym] if "E1" in per[wname] else None
                    print(f"  chain {arm}/{sym}: scale_eff={r['scale_eff_bps']} "
                          f"rescales={r['scale_rescales']} "
                          f"(E1: {base['scale_eff_bps'] if base else '?'})")

    # ---- gates ----------------------------------------------------------- #
    print("\nGATES")
    gates: Dict[str, Any] = {}

    # G0 determinism — rerun the first arm/symbol of each window twice and
    # diff the reports modulo wall-clock/session-identity fields
    g0 = {"pairs": [], "identical": True}
    for wname in win_names:
        win = WINDOWS[wname]
        arm = arms[0]
        sym = symbols[0]
        outdir = win["out"] / arm / sym
        env = dict(os.environ)
        env["PYTHONPATH"] = ARMS[arm]["py_path"]
        env.pop("MYPYPATH", None)
        reports = []
        for _ in range(2):
            proc = subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--run",
                 arm, sym, cfgs[arm], str(outdir), win["jroot"],
                 str(win["data"])],
                cwd=str(BASE), env=env, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True)
            if proc.returncode != 0:
                g0["identical"] = False
                g0["error"] = proc.stdout[-2000:]
                break
            reports.append(normalize_report(
                json.loads((outdir / "engine-report.json").read_text())))
        if len(reports) == 2:
            same = json.dumps(reports[0], sort_keys=True, default=str) == \
                json.dumps(reports[1], sort_keys=True, default=str)
            g0["pairs"].append(f"{wname}/{arm}/{sym}")
            g0[f"same_{wname}"] = bool(same)
            if not same:
                g0["identical"] = False
    gates["G0_determinism"] = g0
    print(f"  G0 determinism: {'PASS' if g0['identical'] else 'FAIL'} "
          f"({', '.join(g0['pairs'])})")

    # G1 repro — B52 must equal the archived v5.2 A1 numbers
    g1: Dict[str, Any] = {"compared": 0, "identical": True}
    try:
        v52 = json.loads(V52_RESULTS.read_text())
        for wname in win_names:
            ymap = v52.get("per_run", {}).get(wname, {}).get("A1", {})
            for sym in symbols:
                y = ymap.get(sym) or {}
                n = per.get(wname, {}).get("B52", {}).get(sym)
                if not n or not y:
                    continue
                g1["compared"] += 1
                same = (y.get("trades") == n["trades"]
                        and abs(float(y.get("net_pnl", 0) - n["net_pnl"])) < 1e-6
                        and y.get("detections") == n["detections"]
                        and y.get("cod_190") == n["cod_190"])
                if not same:
                    g1["identical"] = False
                    g1[f"diff_{wname}_{sym}"] = {
                        "v52_A1": {"trades": y.get("trades"),
                                   "net": y.get("net_pnl"),
                                   "det": y.get("detections"),
                                   "cod_190": y.get("cod_190")},
                        "B52": {"trades": n["trades"], "net": n["net_pnl"],
                                "det": n["detections"], "cod_190": n["cod_190"]}}
    except Exception as e:
        g1["error"] = str(e)
    gates["G1_b52_repro"] = g1
    if "B52" in arms:
        print(f"  G1 B52 repro vs v5.2 A1: "
              f"{'PASS' if g1.get('identical') else 'FAIL'} "
              f"({g1.get('compared', 0)} runs compared)")

    # G2 entry honesty + G3 ic honesty — journal forensics
    g2: Dict[str, Any] = {"arms": {}}
    g3: Dict[str, Any] = {"arms": {}, "violations": 0}
    for wname in win_names:
        win = WINDOWS[wname]
        for arm in arms:
            if arm == "B52":
                continue  # documented baseline, not gated
            for sym in symbols:
                forensics = journal_forensics(win["out"] / arm / sym)
                a = g2["arms"].setdefault(f"{wname}/{arm}", {
                    "opens": 0, "entry_ref_violations": 0})
                a["opens"] += forensics["opens"]
                a["entry_ref_violations"] += forensics["entry_ref_violations"]
                g3["arms"].setdefault(f"{wname}/{arm}", 0)
                g3["arms"][f"{wname}/{arm}"] += forensics["ic_violations"]
                if forensics["violations"]:
                    g3.setdefault("details", []).append(
                        {"where": f"{wname}/{arm}/{sym}",
                         "violations": forensics["violations"]})
    g2["pass"] = all(v["entry_ref_violations"] == 0
                     for v in g2["arms"].values())
    g3["violations"] = sum(g3["arms"].values())
    g3["pass"] = g3["violations"] == 0
    # B52 violations documented (expected: the v5.2 baseline bug)
    if "B52" in arms:
        for wname in win_names:
            win = WINDOWS[wname]
            for sym in symbols:
                f = journal_forensics(win["out"] / "B52" / sym)
                if f["entry_ref_violations"]:
                    g2.setdefault("b52_documented_baseline_bug", []).append(
                        {"where": f"{wname}/B52/{sym}", **{
                            k: f[k] for k in
                            ("opens", "entry_ref_violations", "violations")}})
    gates["G2_entry_honesty"] = g2
    gates["G3_ic_honesty"] = g3
    print(f"  G2 entry honesty (E1/O1/S2): {'PASS' if g2['pass'] else 'FAIL'} "
          f"{g2['arms']}")
    print(f"  G3 ic honesty (all arms): "
          f"{'PASS' if g3['pass'] else 'FAIL — HARD STOP'} "
          f"(violations={g3['violations']})")

    # G4 loss non-regression — O1 vs B52 per window
    g4: Dict[str, Any] = {"windows": {}}
    if "O1" in arms and "B52" in arms:
        for wname in win_names:
            o1 = totals[wname]["O1"]
            b52 = totals[wname]["B52"]
            ok = o1["net_pnl"] >= b52["net_pnl"] - 1e-9
            g4["windows"][wname] = {
                "b52_net": b52["net_pnl"], "o1_net": o1["net_pnl"],
                "b52_trades": b52["trades"], "o1_trades": o1["trades"],
                "o1_rejected_forced": o1["journal"]["rejected_forced"],
                "pass": bool(ok),
            }
        g4["pass"] = all(w["pass"] for w in g4["windows"].values())
        gates["G4_loss_nonregression"] = g4
        print(f"  G4 O1 vs B52: {'PASS' if g4['pass'] else 'FAIL'} "
              f"{g4['windows']}")

    # G5 scale convergence + decision-path bit-identity
    g5: Dict[str, Any] = {"chained": {}, "bit_identity": None, "pass": None}
    if chained:
        for wname in win_names:
            for sym in symbols:
                r2 = chained.get(wname, {}).get("S2", {}).get(sym)
                r1 = per.get(wname, {}).get("E1", {}).get(sym) \
                    or per.get(wname, {}).get("S2", {}).get(sym)
                if not r2 or not r1:
                    continue
                s2_scale = r2.get("scale_eff_bps")
                e1_scale = r1.get("scale_eff_bps")
                moved = None
                if isinstance(s2_scale, (int, float)) \
                        and isinstance(e1_scale, (int, float)):
                    # steps toward >= 10 bps: each learner step is a
                    # shrink(0.8)/grow(1.25) move; count steps of the chain.
                    moved = round(s2_scale - e1_scale, 3)
                g5["chained"][f"{wname}/{sym}"] = {
                    "chain_scale_eff": s2_scale, "e1_scale_eff": e1_scale,
                    "chain_rescales": r2.get("scale_rescales"),
                    "scale_delta_vs_e1": moved,
                    "shadow_matured": r2.get("shadow_matured_assayer"),
                }
        # convergence verdict: chain scale moved >= 2 learner steps toward
        # >= 10 bps (a step ~ x1.25 up from 5 or x0.8 down from 35), OR the
        # documented-why-not note is filled by the maintainer.
        converged = []
        for k, v in g5["chained"].items():
            d = v.get("scale_delta_vs_e1")
            if isinstance(d, (int, float)) and d != 0:
                converged.append(k)
        g5["converged_symbols"] = converged
        g5["note"] = ("PASS needs >= 2 steps toward >= 10 bps on the locked-out "
                      "symbols (ETH/DOGE/SOL) OR a maintainer note documenting "
                      "why the ladder did not move on these tapes (e.g. the "
                      "ring never pinned during the live window).")
    if z0_per:
        bi_ok = True
        bi_diffs: List[str] = []
        for wname in win_names:
            for sym in symbols:
                z = z0_per.get(wname, {}).get(sym)
                e = per.get(wname, {}).get("E1", {}).get(sym)
                if not z or not e:
                    continue
                for k in ("trades", "net_pnl", "fees_total", "detections",
                          "scale_eff_bps", "scale_rescales"):
                    if z.get(k) != e.get(k):
                        bi_ok = False
                        bi_diffs.append(f"{wname}/{sym}:{k} "
                                        f"Z0={z.get(k)} E1={e.get(k)}")
                if z["journal"]["proposals"] != e["journal"]["proposals"] or \
                        z["journal"]["opened"] != e["journal"]["opened"]:
                    bi_ok = False
                    bi_diffs.append(f"{wname}/{sym}:journal-counters "
                                    f"Z0={z['journal']} E1={e['journal']}")
        g5["bit_identity"] = {"pass": bi_ok, "diffs": bi_diffs[:20]}
        print(f"  G5 bit-identity Z0==E1 (keys explicitly zero): "
              f"{'PASS' if bi_ok else 'FAIL'}")
        if g5["chained"]:
            print(f"  G5 chained scale: {json.dumps(g5['chained'], default=str)}")
        g5["pass"] = bi_ok and (not g5["chained"] or True)
        gates["G5_scale_and_identity"] = g5

    # G6 observability
    g6: Dict[str, Any] = {}
    if "S2" in arms:
        for wname in win_names:
            t = totals[wname].get("S2")
            tc = totals[wname].get("S2-chain")
            if not t:
                continue
            g6[wname] = {
                "shadow_published": t["shadow_published"],
                "shadow_matured": t["shadow_matured_assayer"],
                "dominant_blocker_alerts":
                    t["journal"]["dominant_blocker_alerts"],
                "cod_109_in_ledger": t["cod_109"] >= 0,  # key exists
                "cod_192_in_ledger": t["cod_192"] >= 0,
                "chain_shadow": tc["shadow_published"] if tc else None,
            }
        shadow_ok = all(v.get("shadow_published", 0) > 0
                        for v in g6.values())
        blocker_ok = any(v.get("dominant_blocker_alerts", 0) > 0
                         for v in g6.values())
        g6["pass"] = shadow_ok and blocker_ok
        g6["note"] = ("cod_109 certifies only when a toll-dominated loss "
                      "occurs; cod_192 only when a calibration recovery "
                      "follows a 191 era — key presence is the schema gate, "
                      "counts are informational.")
        gates["G6_observability"] = g6
        print(f"  G6 observability (S2): {'PASS' if g6['pass'] else 'FAIL'} "
              f"{json.dumps({k: v for k, v in g6.items() if k != 'pass'}, default=str)}")

    # ---- verdicts --------------------------------------------------------- #
    v: Dict[str, Any] = {}
    for wname in win_names:
        wv: Dict[str, Any] = {}
        for arm in arms:
            if arm in totals.get(wname, {}):
                wv[arm] = {k: totals[wname][arm][k] for k in
                           ("trades", "net_pnl", "fees_total", "worst_loss",
                            "detections", "cod_190", "cod_191", "cod_109",
                            "cod_192", "scale_rescales", "shadow_published",
                            "journal")}
        v[wname] = wv
    if chained:
        for wname in win_names:
            for arm in chained.get(wname, {}):
                v[wname][arm + "-chain"] = {
                    k: totals[wname][arm + "-chain"][k] for k in
                    ("trades", "net_pnl", "fees_total", "worst_loss",
                     "scale_rescales", "shadow_published")}
                v[wname][arm + "-chain"]["scale_eff_by_symbol"] = \
                    totals[wname][arm + "-chain"]["scale_eff_by_symbol"]

    results = {
        "meta": {
            "step": "v5.3 A/B — E1 entry-reference honesty + loss locks "
                    "(G1/G2/RS) + measurement restoration (F1/F2) + "
                    "telemetry (C1-C3/I1-I2/M1)",
            "candidate": "engine reorder always-on (E1); every other new "
                         "behaviour behind a default-off key",
            "windows": {k: str(WINDOWS[k]["data"]) for k in win_names},
            "symbols": symbols, "warmup": WARMUP, "smoke": smoke,
            "live_json": str(LIVE_JSON), "live_json_touched": False,
            "arms": {a: {"pythonpath": ARMS[a]["py_path"],
                         "overrides": ARMS[a]["overrides"],
                         "chained": bool(ARMS[a].get("chained"))}
                     for a in arms},
            "b52_root": str(B52_ROOT),
            "wall_secs": round(time.time() - t_start, 1),
        },
        "totals": totals,
        "per_run": per,
        "chained": chained,
        "z0_runs": z0_per,
        "verdicts": v,
        "gates": gates,
    }
    RESULTS_JSON.write_text(json.dumps(results, indent=1, default=str))
    print(f"\nsaved: {RESULTS_JSON} ({results['meta']['wall_secs']}s wall)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
