#!/usr/bin/env python3
"""ENNEAD v5.2 A/B VALIDATION — the honesty-of-breath veto (BV1) candidate.

Constitution-mandated A/B on the SAME real 1m tapes (both windows the repo
holds), one child process per (arm, symbol, window) so each arm imports
exactly the code tree its PYTHONPATH pins:

  A1   v5.1 baseline   /home/z/my-project worktree (byte-identical to
                       RELEASES/ennead-v5.1 except breath.py's dormant veto)
                       + live.json — the exact live behaviour (veto OFF).
  V1   candidate       v5.1 + breath.honesty_veto=1. Forced provisionals are
                       NOT published; Gatekeeper rejects missing_brackets.
  C50  reference       frozen-v5.0 splice root (byte-copy of RELEASES/
                       ennead-v5.0 + the same dormant veto splice), veto OFF.
                       MUST reproduce yesterday's A0 numbers (splice check).
  CV0  discriminating  the v5.0 splice root with honesty_veto=1 — the only
                       arm pair that actually trades on these tapes; measures
                       exactly what the veto removes and what it keeps.

Windows: scripts/v43-validation-data (charter) AND scripts/v4-validation-data
(the window where the real 7-trade / 6-loss all-forced ledger happened).

Nothing touches ennead/configs/live.json (params go to /tmp copies only),
ennead/live/, or runs/live/ — journals go to runs/v52-validation*/.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

BASE = Path("/home/z/my-project")
WORK = Path("/tmp/v52val")
LIVE_JSON = BASE / "ennead" / "configs" / "live.json"   # READ ONLY, never edited
V51_RESULTS = BASE / "scripts" / "v51-validation-results.json"
RESULTS_JSON = BASE / "scripts" / "v52-validation-results.json"
V50V_ROOT = WORK / "roots" / "v50v"

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
WARMUP = 350

WINDOWS = {
    "charter": {"data": BASE / "scripts" / "v43-validation-data",
                "out": BASE / "runs" / "v52-validation",
                "jroot": "runs/v52-validation"},
    "losses": {"data": BASE / "scripts" / "v4-validation-data",
               "out": BASE / "runs" / "v52-validation-win2",
               "jroot": "runs/v52-validation-win2"},
}

ARMS: Dict[str, Dict[str, Any]] = {
    "A1":  {"py_path": str(BASE),        "overrides": {}},
    "V1":  {"py_path": str(BASE),        "overrides": {"breath": {"honesty_veto": 1}}},
    "C50": {"py_path": str(V50V_ROOT),   "overrides": {}},
    "CV0": {"py_path": str(V50V_ROOT),   "overrides": {"breath": {"honesty_veto": 1}}},
}


def deep_patch(cfg: dict, overrides: dict) -> None:
    for k, v in overrides.items():
        if isinstance(v, dict):
            deep_patch(cfg.setdefault(k, {}), v)
        else:
            cfg[k] = v


def prepare() -> Dict[str, str]:
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "cfg").mkdir(exist_ok=True)
    base_cfg = json.loads(LIVE_JSON.read_text())
    base_cfg["engine"]["warmup_bars"] = WARMUP
    paths: Dict[str, str] = {}
    for arm, spec in ARMS.items():
        cfg = json.loads(json.dumps(base_cfg))
        deep_patch(cfg, spec["overrides"])
        p = WORK / "cfg" / f"{arm}.json"
        p.write_text(json.dumps(cfg, indent=1))
        paths[arm] = str(p)
    # fresh journal/artifact roots every run
    for w in WINDOWS.values():
        if w["out"].exists():
            import shutil
            shutil.rmtree(w["out"])
    return paths


# --------------------------------------------------------------------------- #
def do_run(arm: str, symbol: str, cfg_path: str, outdir: Path,
           journal_root: str, data_dir: Path) -> int:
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
    t0 = time.time()
    eng = EnneadEngine(config, iter(candles), log_tag=f"v52:{arm}:{symbol}")
    report = eng.run()
    dt = time.time() - t0

    summary = extract(report, arm=arm, symbol=symbol, cfg_path=cfg_path,
                      bars=len(candles), secs=round(dt, 2))
    summary["journal"] = journal_stats(BASE / journal_root / arm / symbol)
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "engine-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1, default=str))
    (outdir / "run.json").write_text(json.dumps(summary, indent=1, default=str))
    j = summary["journal"]
    print(f"  done {arm}/{symbol}: trades={summary['trades']} "
          f"net={summary['net_pnl']:+.2f} fees={summary['fees_total']:.2f} "
          f"props={j['proposals']} pub={j['pub']} pubForced={j['pub_forced']} "
          f"vetoes={summary['breath_vetoes']} rejMiss={j['rej_missing_brackets']} "
          f"[{summary['secs']}s]")
    return 0


def journal_stats(jdir: Path) -> Dict[str, Any]:
    """Belt-and-braces event counts straight from the session journals."""
    stats = {"proposals": 0, "pub": 0, "pub_forced": 0, "opened": 0,
             "rej_missing_brackets": 0, "rej_other": {}}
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
                pl = ev.get("payload") or ev.get("data") or {}
                if not isinstance(pl, dict):
                    pl = {}
                if topic == "trigger.proposal":
                    stats["proposals"] += 1
                elif topic == "breath.brackets":
                    stats["pub"] += 1
                    if pl.get("forced"):
                        stats["pub_forced"] += 1
                elif topic == "gate.opened":
                    stats["opened"] += 1
                elif topic == "gate.rejected":
                    if pl.get("reason") == "missing_brackets":
                        stats["rej_missing_brackets"] += 1
                    else:
                        r = str(pl.get("reason") or "?")
                        stats["rej_other"][r] = stats["rej_other"].get(r, 0) + 1
    return stats


def extract(report: Dict[str, Any], arm: str, symbol: str, cfg_path: str,
            bars: int, secs: float) -> Dict[str, Any]:
    trades = report.get("trades") or []
    acc = report.get("account") or {}
    bots = report.get("bots") or {}
    fov = dict(bots.get("fovea", {}).get("metrics", {}) or {})
    brt = dict(bots.get("breath", {}).get("metrics", {}) or {})
    gk = dict(bots.get("gatekeeper", {}).get("metrics", {}) or {})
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
        "avg_pnl_r": round(sum(pnls_r) / len(pnls_r), 4) if pnls_r else None,
        "detections": int(fov.get("events_long", 0) + fov.get("events_short", 0)),
        "blocked_ic_dishonest": int(fov.get("vrc_blocked_ic_dishonest", 0)),
        "cod_190": int(ledger.get("cod_190", 0)),
        "cod_191": int(ledger.get("cod_191", 0)),
        "scale_rescales": int(fov.get("vrc_scale_rescales", 0)),
        # ---- the v5.2 lens ------------------------------------------------
        "forced_brackets": int(brt.get("forced_brackets", 0)),
        "breath_vetoes": int(brt.get("breath_vetoes", 0)),
        "rejected_missing_brackets": int(gk.get("rejected_missing_brackets", 0)),
        "rejected_cost_dominant": int(gk.get("rejected_cost_dominant_bracket", 0)),
        "tp_hits": int(brt.get("tp_hits", 0)),
        "sl_hits": int(brt.get("sl_hits", 0)),
        "trades_detail": detail,
    }


def run_child(arm: str, symbol: str, cfg_path: str, win: Dict[str, Any]) -> Dict[str, Any]:
    outdir = win["out"] / arm / symbol
    env = dict(os.environ)
    env["PYTHONPATH"] = ARMS[arm]["py_path"]
    env.pop("MYPYPATH", None)
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--run",
         arm, symbol, cfg_path, str(outdir), win["jroot"], str(win["data"])],
        cwd=str(BASE), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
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
        "avg_pnl_r": round(sum(rs) / len(rs), 4) if rs else None,
        "detections": sum(r["detections"] for r in runs),
        "blocked_ic_dishonest": sum(r["blocked_ic_dishonest"] for r in runs),
        "cod_190": sum(r["cod_190"] for r in runs),
        "cod_191": sum(r["cod_191"] for r in runs),
        "scale_rescales": sum(r["scale_rescales"] for r in runs),
        "forced_brackets": sum(r["forced_brackets"] for r in runs),
        "breath_vetoes": sum(r["breath_vetoes"] for r in runs),
        "rejected_missing_brackets": sum(r["rejected_missing_brackets"] for r in runs),
        "rejected_cost_dominant": sum(r["rejected_cost_dominant"] for r in runs),
        "tp_hits": sum(r["tp_hits"] for r in runs),
        "sl_hits": sum(r["sl_hits"] for r in runs),
        "journal": {
            "proposals": sum(r["journal"]["proposals"] for r in runs),
            "pub": sum(r["journal"]["pub"] for r in runs),
            "pub_forced": sum(r["journal"]["pub_forced"] for r in runs),
            "rej_missing_brackets": sum(r["journal"]["rej_missing_brackets"] for r in runs),
        },
        "equity_by_symbol": {r["symbol"]: r["net_pnl"] for r in runs},
    }


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--run":
        _, _, arm, symbol, cfg_path, outdir, jroot = sys.argv[:7]
        data_dir = Path(sys.argv[7])
        win = {"data": data_dir, "out": Path(outdir).parent.parent, "jroot": jroot}
        return do_run(arm, symbol, cfg_path, Path(outdir), jroot, data_dir)

    t_start = time.time()
    print("ENNEAD v5.2 A/B validation — honesty-of-breath veto (BV1)")
    print(f"tapes: charter(v43) + losses(v4) | warmup {WARMUP} | "
          f"live.json READ-ONLY (params on /tmp copies)\n")

    # compile gates: both veto-bearing trees must import clean
    import py_compile
    for p in [BASE / "ennead" / "bots" / "breath.py",
              V50V_ROOT / "ennead" / "bots" / "breath.py"]:
        py_compile.compile(str(p), doraise=True)
    print("compile gates: OK (worktree + v50v splice)\n")

    cfgs = prepare()
    per: Dict[str, Dict[str, Dict[str, Dict[str, Any]]]] = {}
    totals: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for wname, win in WINDOWS.items():
        print(f"[window {wname}] {win['data']}")
        for arm in ARMS:
            print(f"  [{arm}] pythonpath={ARMS[arm]['py_path']}")
            for sym in SYMBOLS:
                per.setdefault(wname, {}).setdefault(arm, {})[sym] = \
                    run_child(arm, sym, cfgs[arm], win)
        totals[wname] = {arm: agg(list(runs.values()))
                         for arm, runs in per[wname].items()}

    # ---- tables ----------------------------------------------------------- #
    for wname in WINDOWS:
        print("\n" + "=" * 104)
        print(f"WINDOW {wname} — PER-ARM TOTALS (5 symbols)")
        print("=" * 104)
        hdr = (f"{'arm':5s} {'tr':>3} {'W':>3} {'L':>3} {'net$':>9} {'fees$':>7} "
               f"{'avgR':>7} {'det':>4} {'icBlk':>5} {'191':>4} {'forced':>6} "
               f"{'vetoes':>6} {'rejMiss':>7} {'props':>5} {'pub':>4} {'pubForc':>7} "
               f"{'tp':>3} {'sl':>3}")
        print(hdr)
        for arm in ARMS:
            t = totals[wname][arm]
            j = t["journal"]
            print(f"{arm:5s} {t['trades']:>3} {t['wins']:>3} {t['losses']:>3} "
                  f"{t['net_pnl']:>+9.2f} {t['fees_total']:>7.2f} "
                  f"{(str(t['avg_pnl_r']) if t['avg_pnl_r'] is not None else '—'):>7} "
                  f"{t['detections']:>4} {t['blocked_ic_dishonest']:>5} {t['cod_191']:>4} "
                  f"{t['forced_brackets']:>6} {t['breath_vetoes']:>6} "
                  f"{t['rejected_missing_brackets']:>7} {j['proposals']:>5} "
                  f"{j['pub']:>4} {j['pub_forced']:>7} {t['tp_hits']:>3} {t['sl_hits']:>3}")

    # ---- verdicts ---------------------------------------------------------- #
    print("\nVERDICTS")
    v: Dict[str, Any] = {}
    for wname in WINDOWS:
        a1, v1 = totals[wname]["A1"], totals[wname]["V1"]
        c50, cv0 = totals[wname]["C50"], totals[wname]["CV0"]
        v[wname] = {
            "safety_V1_vs_A1": {
                "trades_equal": v1["trades"] == a1["trades"],
                "net_equal": v1["net_pnl"] == a1["net_pnl"],
                "proposals_equal": v1["journal"]["proposals"] == a1["journal"]["proposals"],
                "a1": {k: a1[k] for k in ("trades", "net_pnl", "forced_brackets",
                                          "breath_vetoes", "journal")},
                "v1": {k: v1[k] for k in ("trades", "net_pnl", "forced_brackets",
                                          "breath_vetoes", "journal")},
            },
            "efficacy_CV0_vs_C50": {
                "c50_trades": c50["trades"], "cv0_trades": cv0["trades"],
                "c50_net": c50["net_pnl"], "cv0_net": cv0["net_pnl"],
                "net_delta": round(cv0["net_pnl"] - c50["net_pnl"], 4),
                "c50_forced_trades_removed":
                    c50["trades"] - cv0["trades"],
                "kept_trades_net": round(
                    cv0["net_pnl"], 4),
            },
        }
        print(f"  [{wname}] safety V1==A1: trades {v1['trades']}=={a1['trades']} "
              f"net {v1['net_pnl']}=={a1['net_pnl']} "
              f"proposals {v1['journal']['proposals']}=={a1['journal']['proposals']}")
        print(f"  [{wname}] efficacy CV0 vs C50: trades {c50['trades']}->{cv0['trades']} "
              f"net {c50['net_pnl']:+.2f}->{cv0['net_pnl']:+.2f} "
              f"(delta {cv0['net_pnl'] - c50['net_pnl']:+.2f}) "
              f"vetoes={cv0['breath_vetoes']}")

    # ---- splice integrity: C50 must reproduce yesterday's v5.0 A0 --------- #
    splice = {"compared": [], "identical": True}
    try:
        v51 = json.loads(V51_RESULTS.read_text())
        ymaps = {"charter": v51.get("per_run", {}).get("A0", {}),
                 "losses": (v51.get("supplementary_v4_window", {})
                            .get("per_run", {}) or {}).get("A0", {})}
        for wname, ymap in ymaps.items():
            for sym in SYMBOLS:
                y = ymap.get(sym) or {}
                n = per[wname]["C50"][sym]
                same = (y.get("trades") == n["trades"]
                        and abs(float(y.get("net_pnl", 0) - n["net_pnl"])) < 1e-6)
                splice["compared"].append(f"{wname}/{sym}")
                if not same:
                    splice["identical"] = False
                    splice[f"diff_{wname}_{sym}"] = {
                        "yesterday_A0": {"trades": y.get("trades"),
                                         "net": y.get("net_pnl")},
                        "today_C50": {"trades": n["trades"], "net": n["net_pnl"]}}
        print(f"\nSPLICE INTEGRITY (C50 vs yesterday's frozen-v5.0 A0): "
              f"{'IDENTICAL' if splice['identical'] else 'DIFFERS'} "
              f"({len(splice['compared'])} runs compared)")
        if not splice["identical"]:
            for k, d in splice.items():
                if k.startswith("diff_"):
                    print(f"  {k}: {d}")
    except Exception as e:
        splice["error"] = str(e)
        print(f"splice integrity check skipped: {e}")

    results = {
        "meta": {
            "step": "v5.2 A/B — honesty-of-breath veto (BV1)",
            "candidate": "breath.honesty_veto (default 0; 1 = forced provisionals "
                         "not published -> gatekeeper rejects missing_brackets)",
            "windows": {k: str(w["data"]) for k, w in WINDOWS.items()},
            "symbols": SYMBOLS, "warmup": WARMUP,
            "live_json": str(LIVE_JSON), "live_json_touched": False,
            "arms": {a: {"pythonpath": ARMS[a]["py_path"],
                         "overrides": ARMS[a]["overrides"]} for a in ARMS},
            "splice_root": str(V50V_ROOT),
            "wall_secs": round(time.time() - t_start, 1),
        },
        "totals": totals,
        "per_run": per,
        "verdicts": v,
        "splice_integrity": splice,
    }
    RESULTS_JSON.write_text(json.dumps(results, indent=1, default=str))
    print(f"\nsaved: {RESULTS_JSON} ({results['meta']['wall_secs']}s wall)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
