#!/usr/bin/env python3
"""ENNEAD v5.3.1 A/B validation of RELAXED LIVE GATES (task 4-a).

Three primary arms + one diagnostic, all replayed in-process on the SAME
fetched real 1m tape (/tmp/ab/data, Binance spot, 5000 bars/symbol):

  A0  baseline       live.json VERBATIM (read-only; 13bps round-trip toll)
  A1  taker-relaxed  min_z 1.2, min_edge .08, cost_gate 1.15, focus .18,
                     theta .22/.07, cadence floor/cap .18/.22 target 1.0/h,
                     probe after 30  (toll unchanged 13bps)
  A2  maker-relaxed  A1 + fee 2bps + slippage 0 (4bps round trip)
  A3  DIAGNOSTIC     live gates verbatim + maker toll (isolates toll vs signal)

Everything is written under /tmp/ab. live.json is never touched.
"""
from __future__ import annotations
import json, os, sys, time, traceback
from collections import Counter
from pathlib import Path

os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE))

from ennead.core.config import Config   # noqa: E402
from ennead.core.types import Candle    # noqa: E402
from ennead.engine import EnneadEngine  # noqa: E402

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
DATA = Path("/tmp/ab/data")
OUT = Path("/tmp/ab/results")
CFGDIR = Path("/tmp/ab/cfg")
WARMUP = 350
LIVE_JSON = BASE / "ennead" / "configs" / "live.json"   # READ ONLY

A1_OVR = {
    "fovea": {"vrc": {"min_z": 1.2, "min_edge": 0.08, "cost_gate_mult": 1.15},
              "focus_threshold": 0.18},
    "trigger": {"theta_hi": 0.22, "theta_lo": 0.07},
    "maestro": {"cadence": {"theta_floor": 0.18, "theta_cap": 0.22,
                            "target_trades_per_hour": 1.0}},
    "assayer": {"probe": {"after_bars": 30}},
}
ARMS = {
    "A0": {"label": "baseline (live.json verbatim, 13bps)", "ovr": {}},
    "A1": {"label": "taker-relaxed (gates-, toll 13bps)", "ovr": A1_OVR},
    "A2": {"label": "maker-relaxed (gates-, toll 4bps)",
           "ovr": {**A1_OVR, "account": {"fee_bps": 2, "slippage_bps": 0.0}}},
    "A3": {"label": "DIAGNOSTIC live gates + maker toll 4bps",
           "ovr": {"account": {"fee_bps": 2, "slippage_bps": 0.0}}},
}


def deep_patch(cfg: dict, ovr: dict) -> None:
    for k, v in ovr.items():
        if isinstance(v, dict):
            deep_patch(cfg.setdefault(k, {}), v)
        else:
            cfg[k] = v


def load_candles(sym: str):
    rows = [json.loads(x) for x in (DATA / f"{sym}_1m.jsonl").read_text().splitlines() if x.strip()]
    return [Candle(idx=i, ts=int(r["ts"]), open=float(r["open"]), high=float(r["high"]),
                   low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]),
                   taker_buy=float(r.get("taker_buy", 0.0)),
                   trades=int(r.get("trades", 0))) for i, r in enumerate(rows)]


def journal_stats(jroot: Path) -> dict:
    st = {"proposals": 0, "opened": 0, "rejected": {}, "shadows": 0}
    for jf in sorted(jroot.rglob("journal.jsonl")):
        with open(jf) as fh:
            for line in fh:
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                tp = ev.get("topic")
                pl = ev.get("payload") or {}
                if tp == "trigger.proposal":
                    st["proposals"] += 1
                elif tp == "gate.opened":
                    st["opened"] += 1
                elif tp == "gate.rejected":
                    r = str(pl.get("reason") or "?")
                    st["rejected"][r] = st["rejected"].get(r, 0) + 1
                elif tp == "fovea.shadow":
                    st["shadows"] += 1
    return st


def replay(arm: str, sym: str, candles):
    cfg = json.loads(LIVE_JSON.read_text())
    cfg["engine"]["warmup_bars"] = WARMUP
    deep_patch(cfg, ARMS[arm]["ovr"])
    cp = CFGDIR / f"{arm}-{sym}.json"
    cp.write_text(json.dumps(cfg, indent=1))
    config = Config.load(cp)
    jroot = Path(f"/tmp/ab/journals/{arm}/{sym}")
    config.set("scribe.journal_dir", str(jroot))

    def feed():
        yield from candles

    t0 = time.time()
    eng = EnneadEngine(config, feed(), log_tag=f"ab:{arm}:{sym}")
    report = eng.run()
    secs = round(time.time() - t0, 1)

    trades = report.get("trades") or []
    acc = report.get("account") or {}
    fov = dict((report.get("bots") or {}).get("fovea", {}).get("metrics", {}) or {})
    mz = dict((report.get("bots") or {}).get("maestro", {}).get("metrics", {}) or {})
    wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
    pnls = [float(t.get("pnl") or 0.0) for t in trades]
    rs = [float(t.get("pnl_r") or 0.0) for t in trades]
    # equity curve marked at each trade close (single position at a time)
    cum, peak, maxdd = 0.0, 0.0, 0.0
    curve = []
    for t in trades:
        cum += float(t.get("pnl") or 0.0)
        curve.append({"ts": t.get("ts"), "cum": round(cum, 4),
                      "pnl": round(float(t.get("pnl") or 0.0), 4),
                      "pnl_r": t.get("pnl_r"),
                      "exit_reason": t.get("exit_reason"), "side": t.get("side"),
                      "bars_held": t.get("bars_held")})
        peak = max(peak, cum)
        maxdd = max(maxdd, peak - cum)
    res = {
        "arm": arm, "symbol": sym, "secs": secs, "bars": len(candles),
        "live_bars": len(candles) - WARMUP,
        "trades": len(trades), "wins": wins,
        "win_rate": round(wins / len(trades), 4) if trades else None,
        "net_pnl": round(float(acc.get("session_pnl", 0.0)), 4),
        "fees_total": round(float(acc.get("fees_total", 0.0)), 4),
        "slippage_total": round(float(acc.get("slippage_total", 0.0)), 4),
        "avg_pnl_r": round(sum(rs) / len(rs), 4) if rs else None,
        "sum_r": round(sum(rs), 4) if rs else None,
        "worst_loss": round(min(pnls) if pnls else 0.0, 4),
        "best_win": round(max(pnls) if pnls else 0.0, 4),
        "max_dd": round(maxdd, 4),
        "max_dd_pct_of_10k": round(maxdd / 10000.0 * 100, 4),
        "exit_reasons": dict(Counter((t.get("exit_reason") or "?") for t in trades)),
        "fovea": {k: fov.get(k) for k in
                  ("vrc_candidates", "vrc_blocked_z", "vrc_blocked_edge",
                   "vrc_blocked_cost", "vrc_blocked_ic_dishonest", "vrc_blocked_total",
                   "shadow_published")},
        "maestro": {k: mz.get(k) for k in
                    ("trades", "cadence_adjustments", "cadence_actual_per_h",
                     "cadence_target_per_h", "halted")},
        "journal": journal_stats(jroot),
        "patches": [{"rationale": p.get("rationale")} for p in (report.get("patches") or [])],
        "equity_curve": curve,
        "trade_keys_sample": sorted(trades[0].keys()) if trades else None,
    }
    (OUT / arm).mkdir(parents=True, exist_ok=True)
    (OUT / arm / f"{sym}.json").write_text(json.dumps(res, indent=1, default=str))
    print(f"  [{arm}/{sym}] trades={res['trades']} net={res['net_pnl']:+.2f} "
          f"fees={res['fees_total']:.2f} avgR={res['avg_pnl_r']} dd={res['max_dd']:.2f} "
          f"props={res['journal']['proposals']} opened={res['journal']['opened']} [{secs}s]", flush=True)
    return res


def fleet_dd(all_res: dict) -> dict:
    """Fleet equity curve: sum of trade pnl across symbols ordered by exit ts."""
    out = {}
    for arm in ARMS:
        evs = []
        for sym in SYMBOLS:
            r = all_res.get(arm, {}).get(sym)
            if not r:
                continue
            base_ts = 0
            for i, pt in enumerate(r["equity_curve"]):
                ts = pt.get("ts")
                evs.append((ts if isinstance(ts, (int, float)) and ts else base_ts + i,
                            pt["pnl"]))
        evs.sort(key=lambda x: x[0])
        cum, peak, maxdd = 0.0, 0.0, 0.0
        for _, pnl in evs:
            cum += pnl
            peak = max(peak, cum)
            maxdd = max(maxdd, peak - cum)
        out[arm] = {"fleet_trades": len(evs), "fleet_net": round(cum, 4),
                    "fleet_max_dd": round(maxdd, 4),
                    "fleet_max_dd_pct_of_50k": round(maxdd / 50000.0 * 100, 4)}
    return out


def verdict(all_res: dict, fdd: dict) -> dict:
    def agg(arm):
        rs = [all_res[arm][s] for s in SYMBOLS if all_res.get(arm, {}).get(s)]
        tr = sum(r["trades"] for r in rs)
        wins = sum(r["wins"] for r in rs)
        net = sum(r["net_pnl"] for r in rs)
        fees = sum(r["fees_total"] for r in rs)
        slp = sum(r["slippage_total"] for r in rs)
        rlist = [r["avg_pnl_r"] for r in rs if r["avg_pnl_r"] is not None]
        # pooled avg R (weighted by trades) is the honest per-trade quality
        pooled = []
        for r in rs:
            for pt in r["equity_curve"]:
                if pt.get("pnl_r") is not None:
                    pooled.append(float(pt["pnl_r"]))
        return {
            "trades": tr, "wins": wins,
            "win_rate": round(wins / tr, 4) if tr else None,
            "net_pnl": round(net, 4), "fees": round(fees, 4), "slippage": round(slp, 4),
            "avg_r_pooled": round(sum(pooled) / len(pooled), 4) if pooled else None,
            "avg_r_mean_of_symbols": round(sum(rlist) / len(rlist), 4) if rlist else None,
            "max_dd_symbol_pct": max((r["max_dd_pct_of_10k"] for r in rs), default=0.0),
            "worst_loss": min((r["worst_loss"] for r in rs), default=0.0),
        }
    A = {arm: agg(arm) for arm in ARMS}
    a0, a1, a2 = A["A0"], A["A1"], A["A2"]
    cri = {}
    cri["trades_3x"] = (a1["trades"] >= 3 * max(a0["trades"], 1)) if a0["trades"] else (a1["trades"] >= 3)
    if a0["avg_r_pooled"] is not None and a1["avg_r_pooled"] is not None:
        cri["avgR_within_0.15"] = a1["avg_r_pooled"] >= a0["avg_r_pooled"] - 0.15
    elif a0["trades"] == 0:
        # no baseline trades: baseline avgR undefined -> quality judged on its own
        cri["avgR_within_0.15"] = a1["avg_r_pooled"] is not None and a1["avg_r_pooled"] > -0.15
    else:
        cri["avgR_within_0.15"] = False
    cri["maxDD_lt_5pct"] = a1["max_dd_symbol_pct"] < 5.0
    a1_ok = all(cri.values())
    a2_ok = False
    if not a1_ok:
        cri2 = {
            "trades_3x": (a2["trades"] >= 3 * max(a0["trades"], 1)) if a0["trades"] else (a2["trades"] >= 3),
            "avgR_within_0.15": (a2["avg_r_pooled"] >= (a0["avg_r_pooled"] or 0) - 0.15) if a2["avg_r_pooled"] is not None else False,
            "maxDD_lt_5pct": a2["max_dd_symbol_pct"] < 5.0,
        }
        a2_ok = all(cri2.values())
        cri["A2_criteria"] = cri2
    return {"aggregates": A, "criteria_A1": cri, "A1_acceptable": a1_ok,
            "A2_acceptable": a2_ok, "fleet": fdd}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    meta = json.loads((DATA / "meta.json").read_text())
    print(f"ENNEAD v5.3.1 RELAXED-GATES A/B — tape {meta['window_start_utc']} -> "
          f"{meta['window_end_utc']} UTC, {meta['bars_per_symbol']} bars/symbol "
          f"({meta['hours']}h), warmup {WARMUP}\n", flush=True)
    all_res = {}
    for arm in ARMS:
        print(f"ARM {arm}: {ARMS[arm]['label']}", flush=True)
        all_res[arm] = {}
        for sym in SYMBOLS:
            try:
                candles = load_candles(sym)
                all_res[arm][sym] = replay(arm, sym, candles)
            except Exception:
                print(f"  [{arm}/{sym}] FAILED:\n{traceback.format_exc()}", flush=True)
    fdd = fleet_dd(all_res)
    v = verdict(all_res, fdd)
    doc = {"meta": meta, "arms": {a: ARMS[a]["label"] for a in ARMS},
           "results": all_res, "fleet_dd": fdd, "verdict": v}
    (OUT / "ab_results.json").write_text(json.dumps(doc, indent=1, default=str))

    print("\n" + "=" * 100)
    hdr = f"{'arm':28s} {'trades':>6} {'WR':>6} {'net$':>9} {'fees$':>8} {'slip$':>7} {'avgR':>7} {'maxDD$':>8} {'DD%sym':>7}"
    print(hdr)
    for arm in ARMS:
        A = v["aggregates"][arm]
        wr = f"{A['win_rate']*100:.0f}%" if A["win_rate"] is not None else "-"
        ar = f"{A['avg_r_pooled']:+.3f}" if A["avg_r_pooled"] is not None else "-"
        print(f"{arm+' '+ARMS[arm]['label'][:23]:28s} {A['trades']:>6} {wr:>6} "
              f"{A['net_pnl']:>+9.2f} {A['fees']:>8.2f} {A['slippage']:>7.2f} {ar:>7} "
              f"{A['worst_loss']*-1 if A['worst_loss']<0 else 0:>8.2f} {A['max_dd_symbol_pct']:>7.2f}")
    print("\nper-symbol:")
    for sym in SYMBOLS:
        row = f"  {sym:9s}"
        for arm in ARMS:
            r = all_res[arm].get(sym)
            if not r:
                row += f" | {arm}: FAIL"
            else:
                row += (f" | {arm}: tr={r['trades']} net={r['net_pnl']:+.2f} "
                        f"avgR={r['avg_pnl_r']} dd={r['max_dd']:.2f}")
        print(row)
    print("\nVERDICT:", json.dumps({k: v[k] for k in ("criteria_A1", "A1_acceptable", "A2_acceptable")}, indent=1))
    print("saved:", OUT / "ab_results.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
