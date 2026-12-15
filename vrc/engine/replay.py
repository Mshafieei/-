#!/usr/bin/env python3
"""REAL-data replay harness for VRC-SCALP v1.2.0 (Binance USDT-M perp).

Runs the engine's exact backtest code path (build_decision_frame + Backtester)
on REAL recorded venue data (bookTicker + aggTrades from data.binance.vision).

Venue-true cost model (Binance USDT-M futures VIP0):
  taker 5.0 bps/side, slippage 1.0 bps, latency 120 ms, tick 0.1

Outputs into realdata/out/<tag>/:
  metrics.json     headline metrics
  trades.csv       completed trades
  decisions.csv    decision audit
  diagnostics.json data-quality + gate-activity diagnostics
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "vrc_scalp"))

from vrc_scalp.backtest import Backtester  # noqa: E402
from vrc_scalp.config import EdgeConfig, RiskConfig  # noqa: E402
from vrc_scalp.pipeline import build_decision_frame  # noqa: E402
from vrc_scalp.strategy import VRScalper  # noqa: E402

VENUE = dict(taker_fee_bps=5.0, maker_fee_bps=2.0, slippage_bps=1.0,
             latency_ms=120.0, fill_ratio=0.85, fill_depth_mult=8.0)


def run_day(day: str, density: str = "q250", fee_bps: float = 5.0,
            equity_usd: float = 10_000.0, hours: float | None = None,
            edge_over: dict | None = None, tag: str | None = None):
    q = pd.read_pickle(os.path.join(HERE, "cache", f"{density}_{day}.pkl"))
    tr = pd.read_pickle(os.path.join(HERE, "cache", f"tr_{day}.pkl"))
    if hours is not None:
        t_end = q["ts"].iloc[0] + pd.Timedelta(hours=hours)
        q = q[q["ts"] < t_end].reset_index(drop=True)
        tr = tr[tr["ts"] < t_end].reset_index(drop=True)

    ec_kw = dict(VENUE)
    ec_kw["taker_fee_bps"] = fee_bps
    if edge_over:
        for k, v in edge_over.items():
            ec_kw[k] = v
    ec = EdgeConfig(**ec_kw)
    rc = RiskConfig(equity_usd=equity_usd)

    frame = build_decision_frame(q, tr, None, ec, tick=0.1)
    strat = VRScalper(ec, rc)
    res = Backtester(strat).run(frame)

    tag = tag or f"{day}_{density}_fee{fee_bps:g}"
    out = os.path.join(HERE, "out", tag)
    os.makedirs(out, exist_ok=True)
    res.trades.to_csv(os.path.join(out, "trades.csv"), index=False)
    res.decisions.to_csv(os.path.join(out, "decisions.csv"), index=False)

    # ---- diagnostics: how often did each gate bind, data quality ----
    dv = frame.get("data_valid")
    diag = {
        "day": day, "density": density, "fee_bps": fee_bps,
        "bars": int(len(frame)),
        "q_rows": int(len(q)), "tr_rows": int(len(tr)),
        "q_per_sec": round(len(q) / max(1e-9, (q.ts.iloc[-1] - q.ts.iloc[0]).total_seconds()), 2),
        "tr_per_sec": round(len(tr) / max(1e-9, (tr.ts.iloc[-1] - tr.ts.iloc[0]).total_seconds()), 2),
        "data_valid_rate": round(float(dv.mean()), 4) if dv is not None else None,
        "invalid_reason_counts": frame["invalid_reason"].value_counts().to_dict()
        if "invalid_reason" in frame else {},
        "spread_bps": {
            "mean": round(float(frame.spread_bps.mean()), 3),
            "p95": round(float(frame.spread_bps.quantile(0.95)), 3),
            "max": round(float(frame.spread_bps.max()), 3),
        } if "spread_bps" in frame else {},
        "depth_usd": {
            "mean": round(float(frame.depth_usd.mean()), 0),
            "p05": round(float(frame.depth_usd.quantile(0.05)), 0),
        } if "depth_usd" in frame else {},
        "quote_age_ms_p95": round(float(frame.quote_age_ms.quantile(0.95)), 1)
        if "quote_age_ms" in frame else {},
    }
    # gate activity: how many bars passed each entry sub-gate
    gs = {}
    if "raw_score" in frame:
        gs["score>=min_edge"] = int((frame.raw_score.abs() >= ec.min_edge).sum())
    if "score_z" in frame:
        gs["z>=min_edge_z"] = int((frame.score_z.abs() >= ec.min_edge_z).sum())
    if "e_move_bps" in frame:
        gs["e_move>=cost_gate"] = int(
            (frame.e_move_bps >= 2 * ec.taker_fee_bps + 2 * ec.slippage_bps).sum())
    if "p_stop" in frame:
        gs["p_stop<=0.5"] = int((frame.p_stop <= 0.5).sum())
    if "p_win" in frame:
        base = (frame.p_win_driftless + ec.min_race_edge_prob)
        gs["race>=floor+margin"] = int((frame.p_win >= np.maximum(0.40, base)).sum())
    diag["gate_pass_counts"] = gs
    # state distribution
    if "state" in frame:
        diag["state_counts"] = frame["state"].value_counts().to_dict()
    # trade exit reasons
    if not res.trades.empty:
        diag["exit_reasons"] = res.trades["reason"].value_counts().to_dict()

    with open(os.path.join(out, "metrics.json"), "w") as f:
        json.dump({"metrics": res.metrics, "diagnostics": diag}, f, indent=1, default=str)

    return res, frame, diag


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", required=True, help="e.g. 2024-04-01 or 2023-06-05")
    ap.add_argument("--density", default="q250", choices=["q250", "qfull"])
    ap.add_argument("--fee", type=float, default=5.0)
    ap.add_argument("--hours", type=float, default=None)
    ap.add_argument("--set", action="append", default=[],
                    help="EdgeConfig override key=value")
    args = ap.parse_args()
    over = {}
    import ast
    for kv in args.set:
        k, v = kv.split("=", 1)
        try:                       # v1.8.0: proper literal parsing — the old
            over[k] = ast.literal_eval(v)   # parser kept "-50"/"False" as the
        except (ValueError, SyntaxError):  # STRING "-50"/"False" (truthy!)
            over[k] = v
    res, frame, diag = run_day(args.day, args.density, args.fee,
                               hours=args.hours, edge_over=over)
    print(json.dumps(res.metrics, indent=1, default=str))
    print(json.dumps(diag, indent=1, default=str))


if __name__ == "__main__":
    main()
