#!/usr/bin/env python3
"""ENNEAD Full Trade Autopsy — کالبدشکافی تمام معاملات همه‌ی نشست‌ها.

Per the ennead-coroner protocol:
  1. Extract every gate.closed record from every live session journal.
  2. Replicate CoronerBot._classify() (CoD 101..199) using journal context
     (fovea.conflict events for CoD-102, prior same-side losses for CoD-107).
  3. Economic forensics: fees, slippage, R-multiples, cost share of risk.
  4. Poisson surprise per leak class (structural-bug detector).
  5. Aggregates: per symbol / session / CoD / exit_reason / side.
Outputs: runs/autopsy/autopsy_report.json + autopsy_report.md
"""
from __future__ import annotations

import json
import math
import os
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path("/home/z/my-project/runs/live")
OUT_DIR = Path("/home/z/my-project/runs/autopsy")
OUT_DIR.mkdir(parents=True, exist_ok=True)

STALE_BARS_MAX = 8
COD_PRIORITY = (101, 107, 106, 102, 103, 104, 105, 199)
CODE_LABELS = {
    101: "stale_detection", 102: "chop_conflict", 103: "breath_forced",
    104: "shock_death", 105: "silence_timeout", 106: "echo_lag",
    107: "whipsaw_reentry", 199: "idiopathic",
}
CODE_LABELS_FA = {
    101: "تشخیصِ کهنه", 102: "برخوردِ رنج", 103: "نفسِ مصنوعی",
    104: "مرگِ شوکی", 105: "اتمامِ سکوت", 106: "تأخیرِ پژواک",
    107: "بازگشتِ شلاقی", 199: "بی‌علت",
}
DEFAULT_BASELINE = 0.06
EVAL_PERIOD = 4        # echo.eval_period in live config
COOLDOWN_BARS = 8      # coroner.cooldown_bars in live config
POISSON_WINDOW = 100
POISSON_P = 0.01
MIN_SIGNAL = 3


def num(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def poisson_tail(lam: float, k: int) -> float:
    if k <= 0:
        return 1.0
    if lam <= 0.0:
        return 0.0
    log_lam = math.log(lam)
    cdf = 0.0
    for j in range(min(k, 1000)):
        term = math.exp(-lam + j * log_lam - math.lgamma(j + 1))
        cdf += term
        if cdf >= 1.0:
            return 0.0
        if j >= lam and term <= 1e-18 * cdf:
            break
    return max(0.0, min(1.0, 1.0 - cdf))


def load_session(path: Path):
    """Return (closed_records, conflict_idxs, candles_count) for one journal."""
    closed, conflicts, ncandles = [], [], 0
    with open(path / "journal.jsonl") as f:
        for line in f:
            try:
                e = json.loads(line)
            except Exception:
                continue
            topic = e.get("topic")
            p = e.get("payload", {})
            if topic == "candle":
                ncandles += 1
            elif topic == "gate.closed":
                closed.append(p)
            elif topic == "fovea.conflict":
                idx = p.get("idx", -1) if isinstance(p, dict) else -1
                try:
                    conflicts.append(int(idx))
                except (TypeError, ValueError):
                    pass
    return closed, sorted(conflicts), ncandles


def classify(rec, prior_losers, conflict_idxs):
    """Replicates CoronerBot._classify with live-config tunables."""
    codes = []
    detail = rec.get("exit_detail") or {}
    bars_held = detail.get("bars_held", (rec.get("exit_idx", 0) - rec.get("entry_idx", 0)))
    bars_below = detail.get("bars_below", 0)
    reason = rec.get("exit_reason")
    brackets = rec.get("brackets") or {}
    forced = brackets.get("forced", False) in (True, 1, 1.0)
    entry_idx = rec.get("entry_idx", -1)
    exit_idx = rec.get("exit_idx", entry_idx)

    # 101 stale_detection
    if reason == "thesis_decay" and bars_held <= STALE_BARS_MAX:
        codes.append(101)
    # 107 whipsaw_reentry
    lo, hi = entry_idx - COOLDOWN_BARS, entry_idx
    for pr in prior_losers:
        if pr.get("side") == rec.get("side") and lo <= pr.get("exit_idx", -10**9) <= hi:
            codes.append(107)
            break
    # 106 echo_lag
    if reason == "thesis_decay" and bars_below > 2 * EVAL_PERIOD:
        codes.append(106)
    # 102 chop_conflict (binary search over sorted conflict idxs)
    if exit_idx >= entry_idx:
        import bisect
        li = bisect.bisect_left(conflict_idxs, entry_idx)
        if li < len(conflict_idxs) and conflict_idxs[li] <= exit_idx:
            codes.append(102)
    # 103 breath_forced
    if forced:
        codes.append(103)
    # 104 shock_death
    if reason == "shock":
        codes.append(104)
    # 105 silence_timeout
    if reason == "silence_timeout":
        codes.append(105)
    # 199 idiopathic
    if not codes:
        codes.append(199)
    return codes, bars_held


def main():
    trades = []
    sessions_meta = []
    for sym_dir in sorted(ROOT.iterdir()):
        if not sym_dir.is_dir():
            continue
        for sess_dir in sorted(sym_dir.glob("session-*")):
            j = sess_dir / "journal.jsonl"
            if not j.exists():
                continue
            closed, conflicts, ncandles = load_session(sess_dir)
            if not closed and ncandles == 0:
                continue
            prior_losers = []
            sess_trades = []
            for rec in sorted(closed, key=lambda r: r.get("exit_idx", 0)):
                pnl = num(rec.get("pnl"))
                loser = not (pnl > 0)
                codes, bars_held = (classify(rec, prior_losers, conflicts) if loser else ([], 0))
                fees = num(rec.get("fees"))
                slip = num(rec.get("slippage_cost"))
                risk = num(rec.get("risk_amount"), 0.0)
                entry_p = num(rec.get("entry_price"))
                exit_p = num(rec.get("exit_price"))
                qty = num(rec.get("qty"))
                notional = entry_p * qty
                t = {
                    "symbol": sym_dir.name, "session": sess_dir.name,
                    "id": rec.get("id"), "side": rec.get("side"),
                    "pnl": pnl, "pnl_r": num(rec.get("pnl_r")),
                    "fees": fees, "slip": slip, "risk": risk,
                    "notional": notional,
                    "costs": fees + slip,
                    "cost_frac_of_risk": (fees + slip) / risk if risk > 0 else None,
                    "exit_reason": rec.get("exit_reason"),
                    "bars_held": bars_held,
                    "forced": (rec.get("brackets") or {}).get("forced", False) in (True, 1, 1.0),
                    "sl_pct": num((rec.get("brackets") or {}).get("sl_pct")) * 100,
                    "tp_pct": num((rec.get("brackets") or {}).get("tp_pct")) * 100,
                    "winner": not loser, "cod": codes,
                    "cod_primary": codes[0] if codes else None,
                    "thesis": rec.get("thesis_snapshot") or {},
                }
                if t["sl_pct"] and t["sl_pct"] > 50:  # already-percent units guard
                    t["sl_pct"] = t["sl_pct"] / 100
                if t["tp_pct"] and t["tp_pct"] > 50:
                    t["tp_pct"] = t["tp_pct"] / 100
                sess_trades.append(t)
                if loser:
                    prior_losers.append({"side": rec.get("side"), "exit_idx": rec.get("exit_idx")})
            trades.extend(sess_trades)
            sessions_meta.append({
                "symbol": sym_dir.name, "session": sess_dir.name,
                "candles": ncandles, "trades": len(sess_trades),
                "pnl": sum(x["pnl"] for x in sess_trades),
            })

    n = len(trades)
    winners = [t for t in trades if t["winner"]]
    losers = [t for t in trades if not t["winner"]]
    total_pnl = sum(t["pnl"] for t in trades)
    gross_win = sum(t["pnl"] for t in winners)
    gross_loss = sum(t["pnl"] for t in losers)
    total_fees = sum(t["fees"] for t in trades)
    total_slip = sum(t["slip"] for t in trades)

    # ---- aggregates ----
    by_reason = defaultdict(lambda: {"n": 0, "pnl": 0.0, "wins": 0})
    for t in trades:
        b = by_reason[t["exit_reason"]]
        b["n"] += 1
        b["pnl"] += t["pnl"]
        b["wins"] += 1 if t["winner"] else 0

    by_cod = defaultdict(lambda: {"n": 0, "pnl": 0.0, "avg_r": []})
    for t in losers:
        b = by_cod[t["cod_primary"]]
        b["n"] += 1
        b["pnl"] += t["pnl"]
        b["avg_r"].append(t["pnl_r"])

    by_symbol = defaultdict(lambda: {"n": 0, "wins": 0, "pnl": 0.0, "fees": 0.0, "slip": 0.0})
    for t in trades:
        b = by_symbol[t["symbol"]]
        b["n"] += 1
        b["wins"] += 1 if t["winner"] else 0
        b["pnl"] += t["pnl"]
        b["fees"] += t["fees"]
        b["slip"] += t["slip"]

    by_side = defaultdict(lambda: {"n": 0, "wins": 0, "pnl": 0.0})
    for t in trades:
        b = by_side[t["side"]]
        b["n"] += 1
        b["wins"] += 1 if t["winner"] else 0
        b["pnl"] += t["pnl"]

    # ---- cost forensics ----
    cost_frac = [t["cost_frac_of_risk"] for t in trades if t["cost_frac_of_risk"] is not None]
    overrisk = [t for t in losers if t["pnl_r"] <= -1.5]   # loss exceeded 1.5x intended risk
    sl_pcts = [t["sl_pct"] for t in trades if t["sl_pct"]]
    # losses where fees+slip exceeded half of the total loss
    cost_dominated = [t for t in losers if t["costs"] > 0 and t["costs"] >= abs(t["pnl"]) * 0.5]

    # ---- Poisson surprise over the last POISSON_WINDOW losers ----
    window = losers[-POISSON_WINDOW:]
    alerts = []
    for code in COD_PRIORITY:
        observed = sum(1 for t in window if code in t["cod"])
        expected = DEFAULT_BASELINE * len(window)
        p = poisson_tail(expected, observed)
        if p <= POISSON_P and observed >= MIN_SIGNAL:
            alerts.append({"cod": code, "label": CODE_LABELS[code], "fa": CODE_LABELS_FA[code],
                           "observed": observed, "expected": round(expected, 2),
                           "window": len(window), "p": round(p, 8)})

    # ---- session-level ----
    big_sessions = sorted(sessions_meta, key=lambda s: s["trades"], reverse=True)

    report = {
        "generated": "2026-12-11",
        "totals": {
            "trades": n, "winners": len(winners), "losers": len(losers),
            "win_rate": round(len(winners) / n, 4) if n else None,
            "total_pnl": round(total_pnl, 2),
            "gross_win": round(gross_win, 2), "gross_loss": round(gross_loss, 2),
            "profit_factor": round(gross_win / abs(gross_loss), 4) if gross_loss else None,
            "total_fees": round(total_fees, 2), "total_slip": round(total_slip, 2),
            "total_costs": round(total_fees + total_slip, 2),
            "avg_win": round(gross_win / len(winners), 2) if winners else None,
            "avg_loss": round(gross_loss / len(losers), 2) if losers else None,
            "payoff_ratio": round((gross_win / len(winners)) / abs(gross_loss / len(losers)), 4) if winners and losers else None,
        },
        "by_exit_reason": {k: {"n": v["n"], "pnl": round(v["pnl"], 2), "wins": v["wins"]}
                           for k, v in sorted(by_reason.items(), key=lambda kv: kv[1]["n"], reverse=True)},
        "by_cod_primary": {f"cod_{k}": {"label": CODE_LABELS[k], "fa": CODE_LABELS_FA[k], "n": v["n"],
                                        "pnl": round(v["pnl"], 2),
                                        "avg_pnl_r": round(sum(v["avg_r"]) / len(v["avg_r"]), 3)}
                           for k, v in sorted(by_cod.items(), key=lambda kv: COD_PRIORITY.index(kv[0]))},
        "by_symbol": {k: {"n": v["n"], "wins": v["wins"], "pnl": round(v["pnl"], 2),
                          "fees": round(v["fees"], 2), "slip": round(v["slip"], 2)}
                      for k, v in sorted(by_symbol.items())},
        "by_side": {k: {"n": v["n"], "wins": v["wins"], "pnl": round(v["pnl"], 2)}
                    for k, v in by_side.items()},
        "cost_forensics": {
            "avg_cost_frac_of_risk": round(sum(cost_frac) / len(cost_frac), 4) if cost_frac else None,
            "max_cost_frac_of_risk": round(max(cost_frac), 4) if cost_frac else None,
            "overrisk_losers_gt_1p5R": len(overrisk),
            "overrisk_total_pnl": round(sum(t["pnl"] for t in overrisk), 2),
            "cost_dominated_losers": len(cost_dominated),
            "cost_dominated_pnl": round(sum(t["pnl"] for t in cost_dominated), 2),
            "sl_pct_min": round(min(sl_pcts), 4) if sl_pcts else None,
            "sl_pct_median": round(sorted(sl_pcts)[len(sl_pcts) // 2], 4) if sl_pcts else None,
            "sl_pct_max": round(max(sl_pcts), 4) if sl_pcts else None,
        },
        "poisson_alerts": alerts,
        "sessions": big_sessions,
        "losers_detail": [
            {"symbol": t["symbol"], "session": t["session"].replace("session-", ""),
             "id": t["id"], "side": t["side"], "pnl": round(t["pnl"], 2),
             "pnl_r": round(t["pnl_r"], 2), "reason": t["exit_reason"],
             "bars_held": t["bars_held"], "sl_pct": round(t["sl_pct"], 3),
             "forced": t["forced"], "cod": t["cod"]}
            for t in losers
        ][:400],
    }
    with open(OUT_DIR / "autopsy_report.json", "w") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)

    # -------- console summary --------
    t = report["totals"]
    print("=" * 64)
    print("کالبدشکافی کامل معاملات — ENNEAD")
    print("=" * 64)
    print(f"کل معاملات: {t['trades']} | برنده: {t['winners']} | بازنده: {t['losers']} | وین‌ریت: {t['win_rate']*100:.1f}%")
    print(f"PNL کل: ${t['total_pnl']} | سود ناخالص: ${t['gross_win']} | ضرر ناخالص: ${t['gross_loss']}")
    print(f"پروفیت‌فکتور: {t['profit_factor']} | میانگین برد: ${t['avg_win']} | میانگین باخت: ${t['avg_loss']}")
    print(f"کارمزد کل: ${t['total_fees']} | اسلیپیج کل: ${t['total_slip']} | هزینه کل: ${t['total_costs']}")
    print(f"نسبت هزینه/ریسک میانگین: {report['cost_forensics']['avg_cost_frac_of_risk']*100:.1f}% | بیشینه: {report['cost_forensics']['max_cost_frac_of_risk']*100:.1f}%")
    print(f"باخت‌های فراتر از 1.5R: {report['cost_forensics']['overrisk_losers_gt_1p5R']} (مجموع ${report['cost_forensics']['overrisk_total_pnl']})")
    print(f"باخت‌های غالب‌به‌هزینه: {report['cost_forensics']['cost_dominated_losers']} (مجموع ${report['cost_forensics']['cost_dominated_pnl']})")
    print("\n--- خروج بر اساس دلیل ---")
    for k, v in report["by_exit_reason"].items():
        print(f"  {str(k):18s} n={v['n']:3d} pnl=${v['pnl']:9.2f} wins={v['wins']}")
    print("\n--- علت مرگ (CoD اولیه) ---")
    for k, v in report["by_cod_primary"].items():
        print(f"  {k} {v['label']:18s} ({v['fa']}): n={v['n']:3d} pnl=${v['pnl']:9.2f} avgR={v['avg_pnl_r']}")
    print("\n--- نمادها ---")
    for k, v in report["by_symbol"].items():
        wr = v['wins'] / v['n'] * 100 if v['n'] else 0
        print(f"  {k:10s} n={v['n']:3d} wins={v['wins']:3d} ({wr:.0f}%) pnl=${v['pnl']:9.2f} fees=${v['fees']}")
    print("\n--- جهت ---")
    for k, v in report["by_side"].items():
        wr = v['wins'] / v['n'] * 100 if v['n'] else 0
        print(f"  {str(k):8s} n={v['n']:3d} wins={v['wins']:3d} ({wr:.0f}%) pnl=${v['pnl']:9.2f}")
    print("\n--- هشدار پواسون (باگ ساختاری؟) ---")
    if alerts:
        for a in alerts:
            print(f"  CoD-{a['cod']} {a['label']}: observed={a['observed']} expected={a['expected']} p={a['p']}")
    else:
        print("  (هیچ)")
    print("\n--- SL% توزیع ---")
    cf = report["cost_forensics"]
    print(f"  min={cf['sl_pct_min']}% median={cf['sl_pct_median']}% max={cf['sl_pct_max']}%")
    print(f"\nSaved: {OUT_DIR/'autopsy_report.json'}")


if __name__ == "__main__":
    main()
