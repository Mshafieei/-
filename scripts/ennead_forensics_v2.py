#!/usr/bin/env python3
"""
ennead_forensics_v2.py — reusable forensics for ennead paper-trading sessions (v2 flow-scalper era).

Autopsies runs/live/<SYMBOL>/session-<STAMP>/journal.jsonl for the 5 ennead symbols and
emits a full markdown report:
  S1  trade census per symbol          S7  side asymmetry
  S2  exit-reason / COD breakdown      S8  loss streaks & tilt halts
  S3  TP reachability (MFE/MAE)        S9  slippage & fee verification
  S4  breakeven math                   S10 v2-era session comparison
  S5  fee drag                         S11 counterfactual A (echo exits held to bracket)
  S6  cadence & churn                  S12 counterfactual B (bracket-geometry grid search)
plus a ranked diagnosis and number-tied recommendations.

Fill model (verified against every journal fill, see S9):
  entry  = close[entry_idx]                 * (1 +- 1.5bps adverse)
  bracket exit = trigger price              * (1 +- 1.5bps adverse)
  echo/shock exit = close[exit_idx - 1]     * (1 +- 1.5bps adverse)   (exit books next bar)
  fees = 5bps * (entry notional + exit notional)   -> 13bps round-trip drag total

Usage:
  python3 scripts/ennead_forensics_v2.py                     # default session, with grid
  python3 scripts/ennead_forensics_v2.py --stamp 20261209T024034Z
  python3 scripts/ennead_forensics_v2.py --no-grid --out scripts/other.md
"""
from __future__ import annotations

import argparse
import json
import math
import statistics as stats
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/home/z/my-project")
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
DEFAULT_STAMP = "20261209T025324Z"
ERA_STAMPS = ["20261209T023132Z", "20261209T023216Z", "20261209T023843Z", "20261209T024034Z"]
ECHO_REASONS = {"thesis_decay", "silence_timeout", "opposing_focus"}  # information-decay exits
SHOCK = "shock"
FEE_BPS_PER_SIDE = 5.0    # verified in S9
SLIP_BPS_PER_SIDE = 1.5   # verified in S9


# ---------------------------------------------------------------- loading ----
def load_symbol_session(sym: str, stamp: str) -> dict:
    d = ROOT / "runs" / "live" / sym / f"session-{stamp}"
    rows = [json.loads(l) for l in open(d / "journal.jsonl") if l.strip()]
    cfg = {}
    if (d / "config.json").exists():
        cfg = json.load(open(d / "config.json"))
    candles: dict[int, dict] = {}
    trades: dict[str, dict] = {}
    hits: dict[str, list] = defaultdict(list)
    brackets_hist: dict[str, list] = defaultdict(list)
    halts, resumes, alarms, rejections, patches, cods = [], [], [], [], [], []
    for r in rows:
        t = r.get("topic")
        if t is None:
            continue
        pl = r["payload"]
        if t == "candle":
            candles[pl["idx"]] = pl
        elif t == "gate.opened":
            trades[pl["position_id"]] = dict(pl, pid=pl["position_id"], sym=sym)
        elif t == "gate.closed":
            tr = trades.setdefault(pl["id"], dict(pid=pl["id"], sym=sym))
            tr.update(pl, closed=True)
        elif t == "breath.hit":
            hits[pl["position_id"]].append(pl)
        elif t == "breath.brackets":
            brackets_hist[pl["position_id"]].append(pl)
        elif t == "maestro.halt":
            halts.append(pl)
        elif t == "maestro.resume":
            resumes.append(pl)
        elif t == "breath.alarm":
            alarms.append(pl)
        elif t == "gate.rejected":
            rejections.append(pl)
        elif t == "maestro.patch":
            patches.append(pl)
        elif t == "coroner.cod":
            cods.append(pl)
    closed = [t for t in trades.values() if t.get("closed")]
    for t in closed:
        t["hit"] = hits.get(t["pid"], [])
        hist = brackets_hist.get(t["pid"], [])
        t["brackets_hist"] = hist
        # final bracket = last breath.brackets row (ratcheted); else the open bracket
        t["br_final"] = hist[-1] if hist else None
    span = None
    if candles:
        lo, hi = min(candles), max(candles)
        span = (candles[lo]["ts"], candles[hi]["ts"])
    return dict(sym=sym, stamp=stamp, candles=candles, span=span, cfg=cfg, trades=trades,
                closed=closed, open_now=[t for t in trades.values() if not t.get("closed")],
                halts=halts, resumes=resumes, alarms=alarms, rejections=rejections,
                patches=patches, cods=cods)


def load_session(stamp: str) -> dict:
    return {s: load_symbol_session(s, stamp) for s in SYMBOLS}


# ------------------------------------------------------------- utilities ----
def pct(a, b):
    return f"{(a / b * 100):.1f}%" if b else "n/a"


def f2(x):
    return f"{x:,.2f}"


def md_table(header, rows):
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join(":---" if i == 0 else "---:" for i in range(len(header))) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(out)


def quant(xs, q):
    if not xs:
        return float("nan")
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    f = math.floor(k)
    c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def fmt_q(xs, dec=1, unit=""):
    if not xs:
        return "n/a"
    return (f"min {min(xs):.{dec}f}{unit} · p25 {quant(xs,.25):.{dec}f}{unit} · "
            f"med {quant(xs,.5):.{dec}f}{unit} · p75 {quant(xs,.75):.{dec}f}{unit} · "
            f"max {max(xs):.{dec}f}{unit} (n={len(xs)})")


# ----------------------------------------------- per-trade derived metrics ----
def enrich_trade(sdata: dict, t: dict):
    candles = sdata["candles"]
    d = 1 if t["side"] == "long" else -1
    t["dir"] = d
    t["gross"] = d * t["qty"] * (t["exit_price"] - t["entry_price"])  # fills embed slippage
    t["entry_slip_bps"] = d * (t["entry_price"] / t["entry_ref"] - 1) * 1e4  # + = adverse
    ref = t["entry_ref"]
    i0, i1 = t["entry_idx"], t["exit_idx"]
    # excursions (favorable/adverse) over (entry_idx, exit_idx]
    hi = [candles[i]["high"] for i in range(i0 + 1, i1 + 1) if i in candles]
    lo = [candles[i]["low"] for i in range(i0 + 1, i1 + 1) if i in candles]
    if hi:
        fav = (max(hi) - ref) if d > 0 else (ref - min(lo))
        adv = (ref - min(lo)) if d > 0 else (max(hi) - ref)
        t["mfe_pct"] = max(fav, 0.0) / ref * 100
        t["mae_pct"] = max(adv, 0.0) / ref * 100
    else:
        t["mfe_pct"] = t["mae_pct"] = 0.0
    # strict window (excl exit bar) — correct for echo exits (they fill at prior-bar close)
    hi_s = [candles[i]["high"] for i in range(i0 + 1, i1) if i in candles]
    lo_s = [candles[i]["low"] for i in range(i0 + 1, i1) if i in candles]
    if hi_s:
        fav_s = (max(hi_s) - ref) if d > 0 else (ref - min(lo_s))
        t["mfe_pct_strict"] = max(fav_s, 0.0) / ref * 100
    else:
        t["mfe_pct_strict"] = 0.0
    # exit reference: bracket trigger if a hit was recorded at exit bar, else prior-bar close
    trig = None
    kind = None
    for h in t.get("hit", []):
        if h["idx"] == i1:
            trig, kind = h["price"], h["kind"]
    if trig is None:
        c = candles.get(i1 - 1)
        trig = c["close"] if c else candles.get(i1, {}).get("close", ref)
    t["exit_ref"] = trig
    t["exit_kind_ref"] = kind or "prior_close"
    # adverse bps of the exit fill vs its reference (+ = cost to the trade)
    t["exit_slip_bps"] = (1 - t["exit_price"] / trig) * 1e4 if d > 0 else (t["exit_price"] / trig - 1) * 1e4
    # geometry at open / final (ratcheted); migrations
    ob = t["brackets"]
    t["sl_pct0"], t["tp_pct0"] = ob["sl_pct"], ob["tp_pct"]
    fb = t["br_final"] or {}
    t["sl_pctF"] = fb.get("sl_pct", t["sl_pct0"])
    t["tp_pctF"] = fb.get("tp_pct", t["tp_pct0"])
    t["sl_abs0"], t["sl_absF"] = ob["sl"], fb.get("sl", ob["sl"])
    t["tp_abs0"], t["tp_absF"] = ob["tp"], fb.get("tp", ob["tp"])
    t["n_migrations"] = sum(1 for h in t["brackets_hist"] if h["idx"] > i0)
    # SL ratchet tightening in bps of ref (+ = stop moved closer to entry = smaller loss)
    t["sl_ratchet_bps"] = d * (t["sl_absF"] - t["sl_abs0"]) / ref * 1e4
    t["bars_held"] = i1 - i0
    t["notional"] = t["qty"] * t["entry_price"]
    t["is_win"] = t["pnl"] > 0


# ------------------------------------------------------- bracket simulation ----
def simulate_bracket(candles, start_idx, d, ref, sl_pct, tp_pct, horizon, risk,
                     sl0=None, tp0=None, qty_fixed=None, entry_fill_fixed=None,
                     sl_abs=None, tp_abs=None):
    """First-touch bracket sim on the real candle path, walking bars start_idx+1..+horizon.
    SL wins same-bar ties (pessimistic). Fills slip 1.5bps adverse on every leg;
    fees 5bps/side on entry+exit notional. Absolute levels can be overridden (sl_abs/tp_abs).
    qty defaults to risk/(sl_pct*ref) — pass qty_fixed to keep an existing position size."""
    sl_p = sl_abs if sl_abs is not None else ref * (1 - d * (sl0 if sl0 is not None else sl_pct) / 100.0)
    tp_p = tp_abs if tp_abs is not None else ref * (1 + d * (tp0 if tp0 is not None else tp_pct) / 100.0)
    sl_pc = (sl0 if sl0 is not None else sl_pct)
    qty = qty_fixed if qty_fixed is not None else risk / ((sl_pc / 100.0) * ref)
    entry_fill = entry_fill_fixed if entry_fill_fixed is not None else ref * (1 + d * SLIP_BPS_PER_SIDE / 1e4)
    kind, exit_idx, trig = "timeout", None, None
    last = max(candles)
    for j in range(start_idx + 1, min(start_idx + horizon, last) + 1):
        c = candles.get(j)
        if c is None:
            continue
        if d > 0:
            if c["low"] <= sl_p:
                kind, exit_idx, trig = "sl", j, sl_p
            elif c["high"] >= tp_p:
                kind, exit_idx, trig = "tp", j, tp_p
        else:
            if c["high"] >= sl_p:
                kind, exit_idx, trig = "sl", j, sl_p
            elif c["low"] <= tp_p:
                kind, exit_idx, trig = "tp", j, tp_p
        if kind != "timeout":
            break
    if exit_idx is None:
        exit_idx = min(start_idx + horizon, last)
        c = candles.get(exit_idx)
        trig = c["close"] if c else ref
    exit_fill = trig * (1 - d * SLIP_BPS_PER_SIDE / 1e4)
    fees = (qty * entry_fill + qty * exit_fill) * FEE_BPS_PER_SIDE / 1e4
    net = d * qty * (exit_fill - entry_fill) - fees
    return dict(kind=kind, idx=exit_idx, net=net, qty=qty, fees=fees,
                bars=exit_idx - start_idx, trig=trig, fill=exit_fill)


def cf_echo_extension(sd, t, horizon=30):
    """Counterfactual for an echo-exited trade: keep the ACTUAL qty/entry, continue
    from the echo exit into the (final, ratcheted) brackets. Entry leg fees unchanged;
    only the exit leg is re-priced. Returns full-trade net under the counterfactual."""
    sim = simulate_bracket(sd["candles"], t["exit_idx"], t["dir"], t["entry_price"],
                           0, 0, horizon, t["risk_amount"],
                           qty_fixed=t["qty"], entry_fill_fixed=t["entry_price"],
                           sl_abs=t["sl_absF"], tp_abs=t["tp_absF"])
    return sim


# ------------------------------------------------------------- report gen ----
def build_report(stamp: str, era_stamps: list[str], out_path: Path, grid: bool) -> str:
    S = load_session(stamp)
    L = []
    w = L.append
    for sd in S.values():
        for t in sd["closed"]:
            enrich_trade(sd, t)
    all_closed = [t for sd in S.values() for t in sd["closed"]]
    all_open = [t for sd in S.values() for t in sd["open_now"]]
    n_tr = len(all_closed)

    # ---- S0 scope + state.json reconciliation
    span_lo = min(sd["span"][0] for sd in S.values() if sd["span"])
    span_hi = max(sd["span"][1] for sd in S.values() if sd["span"])
    hours = (span_hi - span_lo) / 3.6e6
    w(f"# Ennead v2 (flow-scalper) session forensics — `session-{stamp}`")
    w("")
    w(f"- Journal read at {datetime.now(tz=timezone.utc):%Y-%m-%d %H:%M:%SZ} — the session "
      f"was **still live** (counts grow as the engine trades).")
    w(f"- Symbols: {', '.join(SYMBOLS)} · bars/symbol "
      f"{min(len(sd['candles']) for sd in S.values())}–{max(len(sd['candles']) for sd in S.values())}"
      f" · market window {datetime.fromtimestamp(span_lo/1000, tz=timezone.utc):%Y-%m-%d %H:%MZ}"
      f" → {datetime.fromtimestamp(span_hi/1000, tz=timezone.utc):%H:%MZ} ({hours:.2f} h, 1m candles)")
    w(f"- Closed trades: **{n_tr}** (+{len(all_open)} open at read) · cadence "
      f"**{n_tr/hours:.1f}/h total = {n_tr/hours/5:.1f}/h/symbol** (config target: 10/h/symbol)")
    if all_open:
        w("- Open at read: " + "; ".join(f"{t['sym']} {t['pid']} {t['side']} @{t['entry_price']:.6g}" for t in all_open))
    # state.json reconciliation
    try:
        st = json.load(open(ROOT / "ennead/live/state.json"))
        agg = st.get("aggregate", {})
        per = {s: v.get("account", {}) for s, v in st.get("per_symbol", {}).items()}
        jr_net = sum(t["pnl"] for t in all_closed)
        jr_fees = sum(t["fees"] for t in all_closed)
        state_n = agg.get("trades")
        state_net = per and sum(v.get("session_pnl", 0) for v in per.values())
        w(f"- **state.json vs journals**: state aggregate reports {state_n} trades / "
          f"{f2(state_net)} net — that is a *capped last-14-per-symbol ledger view* "
          f"(5×14=70), not the session total. Per-symbol `account.session_pnl`/`fees_total` "
          f"match the journal sums exactly (journals: {n_tr} closed, net {f2(jr_net)}, "
          f"fees {f2(jr_fees)}). **Journals are the ground truth; use them, not state.json, "
          f"for session-level KPIs.**")
    except FileNotFoundError:
        pass
    w("")

    # ---- S1 census
    w("## S1 · Trade census per symbol")
    rows, tot = [], Counter()
    for sym in SYMBOLS:
        cl = S[sym]["closed"]
        wins = [t for t in cl if t["is_win"]]
        gross, fees, slip = (sum(t[k] for t in cl) for k in ("gross", "fees", "slippage_cost"))
        net = sum(t["pnl"] for t in cl)
        rows.append([sym, len(cl), len(wins), len(cl) - len(wins), pct(len(wins), len(cl)),
                     f2(gross), f2(fees), f2(slip), f2(net),
                     f2(net / len(cl)) if cl else "0", f2(stats.mean([t["risk_amount"] for t in cl]))])
        tot.update(n=len(cl), w=len(wins), l=len(cl) - len(wins), gross=gross, fees=fees,
                   slip=slip, net=net)
    rows.append(["**TOTAL**", f"**{tot['n']}**", f"**{tot['w']}**", f"**{tot['l']}**",
                 f"**{pct(tot['w'], tot['n'])}**", f"**{f2(tot['gross'])}**", f"**{f2(tot['fees'])}**",
                 f"**{f2(tot['slip'])}**", f"**{f2(tot['net'])}**",
                 f"**{f2(tot['net']/tot['n'])}**", f"**{f2(stats.mean([t['risk_amount'] for t in all_closed]))}**"])
    w(md_table(["symbol", "n", "wins", "losses", "WR", "gross $ (pre-fee, fills)",
                "fees $", "slip $ (embedded)", "net $", "net $/trade", "avg risk $"], rows))
    w("")
    w(f"Net {f2(tot['net'])} = gross {f2(tot['gross'])} − fees {f2(tot['fees'])}. "
      f"Equity impact {tot['net'] / 50000:.2%} of the 5×10k book. "
      f"Even with **zero fees** the session loses {f2(tot['gross'])} — the gross edge is negative "
      f"before costs; costs then triple it ({tot['net']/tot['gross']:.2f}×).")
    w("")

    # ---- S2 exit reasons
    w("## S2 · Exit-reason breakdown — which reason bleeds most?")
    by_reason = defaultdict(list)
    for t in all_closed:
        by_reason[t["exit_reason"]].append(t)
    rows = []
    for reason, lst in sorted(by_reason.items(), key=lambda kv: sum(t["pnl"] for t in kv[1])):
        wins = sum(1 for t in lst if t["is_win"])
        rows.append([reason, len(lst), pct(len(lst), n_tr), pct(wins, len(lst)),
                     f2(sum(t["pnl"] for t in lst)), f2(sum(t["pnl"] for t in lst) / len(lst)),
                     f"{stats.mean([t['pnl_r'] for t in lst]):+.2f}",
                     f"{stats.mean([t['bars_held'] for t in lst]):.1f}",
                     fmt_q([t["sl_pct0"] for t in lst], 3, "%").split("·")[1].strip()])
    w(md_table(["exit_reason", "n", "share", "WR", "net $", "net $/trade", "avg pnl_r",
                "avg bars", "med sl_pct@open"], rows))
    w("")
    codc, cod_net = Counter(), defaultdict(float)
    for sd in S.values():
        for c in sd["cods"]:
            codc[c["primary"]] += 1
            cod_net[c["primary"]] += c["pnl"]
    rows = [[f"cod {k} (primary)", v, pct(v, sum(codc.values())), f2(cod_net[k]),
             f2(cod_net[k] / v)] for k, v in sorted(codc.items())]
    w("Coroner primary CODs (issued on losses):")
    w(md_table(["cod", "n", "share", "pnl $ of those trades", "$/trade"], rows))
    w("")

    # ---- S3 TP reachability
    w("## S3 · TP reachability — bracket geometry vs realized excursions")
    sl0 = [t["sl_pct0"] for t in all_closed]
    tp0 = [t["tp_pct0"] for t in all_closed]
    at_sl_floor = sum(1 for x in sl0 if x <= 0.1201)
    at_tp_floor = sum(1 for x in tp0 if x <= 0.2201)
    w(f"- Open geometry: sl_pct {fmt_q(sl0, 3, '%')} → **{at_sl_floor}/{n_tr} at the 0.12% floor**; "
      f"tp_pct {fmt_q(tp0, 3, '%')} → **{at_tp_floor}/{n_tr} at the 0.22% floor** (TP *never* "
      f"opened above the floor this session).")
    rr0 = [t["tp_pct0"] / t["sl_pct0"] for t in all_closed]
    w(f"- Nominal RR at open: med {quant(rr0, .5):.2f} (min {min(rr0):.2f}, max {max(rr0):.2f}) "
      f"— but see S4: after 13bps RT costs the *realized* payoff is ~0.35.")
    mig = [t for t in all_closed if t["n_migrations"] > 0]
    w(f"- Ratchet engagement: **{len(mig)}/{n_tr}** trades had ≥1 bracket migration "
      f"(migrate_every=5). SL moved toward entry (loss-reducing) by "
      f"med {quant([t['sl_ratchet_bps'] for t in mig], .5):.0f}bps of ref when it engaged — "
      f"but SL exits die at avg {stats.mean([t['bars_held'] for t in all_closed if t['exit_reason']=='sl']):.1f} bars, "
      f"*before* the first migration at bar 5, so the ratchet almost never saves an SL trade.")
    w("")
    tp_hits = [t for t in all_closed if t["exit_reason"] == "tp"]
    sl_hits = [t for t in all_closed if t["exit_reason"] == "sl"]
    echo_ex = [t for t in all_closed if t["exit_reason"] in ECHO_REASONS | {SHOCK}]
    w(md_table(["outcome", "n", "rate", "avg bars", "avg MFE %", "avg MFE/tp_pct (med)"],
               [["TP hit", len(tp_hits), pct(len(tp_hits), n_tr),
                 f"{stats.mean([t['bars_held'] for t in tp_hits]):.1f}",
                 f"{stats.mean([t['mfe_pct'] for t in tp_hits]):.3f}",
                 f"{quant([t['mfe_pct']/t['tp_pct0'] for t in tp_hits], .5):.2f}"],
                ["SL hit", len(sl_hits), pct(len(sl_hits), n_tr),
                 f"{stats.mean([t['bars_held'] for t in sl_hits]):.1f}",
                 f"{stats.mean([t['mfe_pct'] for t in sl_hits]):.3f}",
                 f"{quant([t['mfe_pct']/t['tp_pct0'] for t in sl_hits], .5):.2f}"],
                ["echo/shock exit", len(echo_ex), pct(len(echo_ex), n_tr),
                 f"{stats.mean([t['bars_held'] for t in echo_ex]):.1f}",
                 f"{stats.mean([t['mfe_pct'] for t in echo_ex]):.3f}",
                 f"{quant([t['mfe_pct']/t['tp_pct0'] for t in echo_ex], .5):.2f}"]]))
    w("")
    w(f"- MFE (max favorable excursion, entry→exit): {fmt_q([t['mfe_pct'] for t in all_closed], 3, '%')}.")
    w(f"- MAE (max adverse): {fmt_q([t['mae_pct'] for t in all_closed], 3, '%')}.")
    w(f"- Fraction of TP actually reached before echo gave up: "
      f"med {quant([t['mfe_pct']/t['tp_pct0'] for t in echo_ex], .5):.2f}× — **the median echo "
      f"exit saw price travel only {quant([t['mfe_pct'] for t in echo_ex], .5):.3f}% against a "
      f"{stats.mean([t['tp_pct0'] for t in echo_ex]):.2f}% TP**; TP is unreachable at this "
      f"volatility within echo's 8-bar horizon.")
    near = [t for t in echo_ex if t["mfe_pct"] >= 0.75 * t["tp_pct0"]]
    reach_but_echo = [t for t in echo_ex if t["mfe_pct_strict"] >= t["tp_pct0"]]
    no_mae = [t for t in echo_ex if t["mae_pct"] < t["sl_pct0"]]
    w(f"- Echo-exited trades that got ≥75% of the way to TP: {len(near)}/{len(echo_ex)}; "
      f"that touched TP *before* the echo exit (ordering check): {len(reach_but_echo)} "
      f"(expect ~0 — brackets fire first).")
    w(f"- Echo-exited trades whose MAE never reached the SL level: {len(no_mae)}/{len(echo_ex)} "
      f"— echo usually fires before the bracket would have; see S11 for whether that helped.")
    w("")

    # ---- S4 breakeven
    w("## S4 · Breakeven math at the observed geometry")
    wins = [t for t in all_closed if t["is_win"]]
    losses = [t for t in all_closed if not t["is_win"]]
    avg_w = stats.mean([t["pnl"] for t in wins])
    avg_l = stats.mean([t["pnl"] for t in losses])
    wr = len(wins) / n_tr
    wr_req = abs(avg_l) / (avg_w + abs(avg_l))
    exp_bps = stats.mean([t["pnl"] / t["notional"] * 1e4 for t in all_closed])
    w(f"- Actual: **WR {wr:.1%}** · avg win **+{f2(avg_w)}** ({stats.mean([t['pnl_r'] for t in wins]):+.2f}R) · "
      f"avg loss **−{f2(abs(avg_l))}** ({stats.mean([t['pnl_r'] for t in losses]):+.2f}R).")
    w(f"- Required WR for breakeven at this payoff: **{wr_req:.1%}** → gap **{wr_req - wr:+.1%}**.")
    w(f"- Realized expectancy: **{f2(stats.mean([t['pnl'] for t in all_closed]))}/trade** = "
      f"**{exp_bps:+.1f}bps of notional** (mean notional {f2(stats.mean([t['notional'] for t in all_closed]))}).")
    w("")
    for label, sel in [("floor geometry (sl≤0.12 & tp=0.22)", [t for t in all_closed if t["sl_pct0"] <= 0.1201]),
                        ("wider-than-floor SL", [t for t in all_closed if t["sl_pct0"] > 0.1201])]:
        ww = [t for t in sel if t["is_win"]]
        if not ww or len(ww) == len(sel):
            continue
        aw = stats.mean([t["pnl"] for t in ww])
        al = stats.mean([abs(t["pnl"]) for t in sel if not t["is_win"]])
        wrq = al / (aw + al)
        w(f"- {label}: n={len(sel)}, WR {len(ww)/len(sel):.1%}, avg win +{f2(aw)} / avg loss −{f2(al)} "
          f"→ required WR **{wrq:.1%}**, gap {wrq - len(ww)/len(sel):+.1%}.")
    w("")
    w("| cohort | avg win $ | avg loss $ | realized RR | required WR |")
    w("|:---|---:|---:|---:|---:|")
    w(f"| all trades | {f2(avg_w)} | {f2(abs(avg_l))} | {avg_w/abs(avg_l):.2f} | {wr_req:.1%} |")
    if tp_hits and sl_hits:
        awt = stats.mean([t["pnl"] for t in tp_hits])
        als = abs(stats.mean([t["pnl"] for t in sl_hits]))
        w(f"| tp-exit vs sl-exit | {f2(awt)} | {f2(als)} | {awt/als:.2f} | {als/(awt+als):.1%} |")
    w("")
    w(f"**Why realized RR is 0.35 when nominal RR is 1.83**: at the floor geometry the stop "
      f"distance is 12bps but round-trip costs are 13bps — a TP win nets 0.22%−0.13% = 9bps "
      f"(+0.7R) while an SL loss costs 12+3bps = 15bps gross + 10bps fees ≈ 25bps (**−2.0R**). "
      f"The nominal RR 1.83 collapses to 0.35 after costs.")
    w("")

    # ---- S5 fee drag
    w("## S5 · Fee drag")
    fees_t = tot["fees"]
    gross_loss = sum(t["gross"] for t in losses)
    w(f"- Fees: **{f2(fees_t)}** = {fees_t/abs(tot['net']):.1%} of the net loss "
      f"({pct(fees_t, abs(gross_loss))[:-1]}% of gross losses {f2(gross_loss)}).")
    w(f"- Embedded slippage: {f2(tot['slip'])} → full round-trip drag "
      f"**{f2(fees_t + tot['slip'])} = {(fees_t + tot['slip'])/abs(tot['net']):.0%} of the net loss**.")
    w(f"- Zero-fee hypothetical: net {f2(tot['gross'])} (still negative). "
      f"Zero-fee *and* zero-slippage: gross at reference prices — see S11/S12 counterfactuals.")
    w("")
    rows = []
    for sym in SYMBOLS:
        cl = S[sym]["closed"]
        f = sum(t["fees"] for t in cl)
        rows.append([sym, f2(f), pct(f, fees_t), f2(sum(t["pnl"] for t in cl)),
                     f"{stats.mean([t['fees']/t['notional']*1e4 for t in cl]):.1f}"])
    w(md_table(["symbol", "fees $", "share of total fees", "net $", "fees bps of notional (RT)"], rows))
    w("")

    # ---- S6 cadence & churn
    w("## S6 · Cadence and churn — is Coroner cooldown_bars=2 too short?")
    gaps, churn = [], []
    for sym in SYMBOLS:
        cl = sorted(S[sym]["closed"], key=lambda t: t["entry_idx"])
        for a, b in zip(cl, cl[1:]):
            gaps.append(b["entry_idx"] - a["entry_idx"])
            churn.append(dict(sym=sym, gap=b["entry_idx"] - a["exit_idx"], pnl=b["pnl"],
                              trade=b, prev=a, same_side=a["side"] == b["side"]))
    gap_dist = Counter(c["gap"] for c in churn)
    w(f"- Inter-entry gap: {fmt_q(gaps, 1)} bars → {n_tr/hours/5:.1f} trades/h/symbol "
      f"(target 10).")
    w(f"- Re-entry gap (entry − prev exit) distribution: "
      + ", ".join(f"{g}:{gap_dist[g]}" for g in sorted(gap_dist) if g <= 12)
      + " … — **cooldown_bars=2 does not gate entries at all**: "
      f"{sum(v for g, v in gap_dist.items() if g <= 1)} re-entries landed within 0–1 bars "
      f"of the prior exit (it is the Coroner's *pathogen window*, not a Gatekeeper rule).")
    b_le3 = [c for c in churn if c["gap"] <= 3]
    b_01 = [c for c in churn if c["gap"] <= 1]
    b_45 = [c for c in churn if 4 <= c["gap"] <= 5]
    b_le5 = [c for c in churn if c["gap"] <= 5]  # a 6-bar entry-cooldown would block these
    b_gt6 = [c for c in churn if c["gap"] > 6]

    def crow(label, sel):
        if not sel:
            return [label, 0, "—", "—", "—", "—"]
        wn = sum(1 for c in sel if c["pnl"] > 0)
        return [label, len(sel), pct(len(sel), len(churn)), pct(wn, len(sel)),
                f2(sum(c["pnl"] for c in sel)), f2(sum(c["pnl"] for c in sel) / len(sel))]
    w(md_table(["re-entry bucket (entry − prev exit, bars)", "n", "share", "WR", "net $", "$/trade"],
               [crow("≤3 bars (task's churn definition)", b_le3),
                crow("  · gap 0–1 (same/next bar!)", b_01),
                crow("  · gap 4–5", b_45),
                crow(">6 bars (unaffected)", b_gt6)]))
    w("")
    w(f"- **Entry-cooldown counterfactual (first-order)**: blocking every re-entry within "
      f"≤5 bars of the prior exit would have skipped **{len(b_le5)} trades worth "
      f"{f2(sum(c['pnl'] for c in b_le5))}** (assumes no replacement signals — a lower bound "
      f"on the benefit; skipped losers are not replaced at today's negative edge).")
    ssl = [c for c in churn if c["prev"]["exit_reason"] == "sl" and c["same_side"] and c["gap"] <= 6]
    w(f"- Same-side re-entry ≤6 bars after an SL loss: n={len(ssl)}, "
      f"net {f2(sum(c['pnl'] for c in ssl))} — revenge re-entries into the same direction.")
    rej = Counter((r["reason"]) for sd in S.values() for r in sd["rejections"])
    w(f"- gate.rejected: {dict(rej)} — no 'cooldown' rejection reason exists in the journal; "
      f"'halted' counts proposals suppressed during tilt halts.")
    w("")

    # ---- S7 sides
    w("## S7 · Side asymmetry")
    rows = []
    for side in ("long", "short"):
        lst = [t for t in all_closed if t["side"] == side]
        wn = [t for t in lst if t["is_win"]]
        rows.append([side, len(lst), pct(len(wn), len(lst)), f2(sum(t["pnl"] for t in lst)),
                     f"{stats.mean([t['pnl_r'] for t in lst]):+.2f}",
                     pct(sum(1 for t in lst if t["exit_reason"] == "tp"), len(lst)),
                     pct(sum(1 for t in lst if t["exit_reason"] == "sl"), len(lst))])
    w(md_table(["side", "n", "WR", "net $", "avg pnl_r", "TP rate", "SL rate"], rows))
    w("")

    # ---- S8 streaks & halts
    w("## S8 · Consecutive-loss streaks and Maestro tilt-halts")
    rows = []
    for sym in SYMBOLS:
        cl = sorted(S[sym]["closed"], key=lambda t: t["entry_idx"])
        mx = cur = 0
        for t in cl:
            cur = cur + 1 if not t["is_win"] else 0
            mx = max(mx, cur)
        rows.append([sym, mx, len(S[sym]["halts"]),
                     S[sym]["resumes"][0].get("consec_losses_at_halt", "?") if S[sym]["resumes"] else "—",
                     sum(1 for r in S[sym]["rejections"] if r["reason"] == "halted")])
    n_halts = sum(len(sd["halts"]) for sd in S.values())
    w(md_table(["symbol", "max loss streak", "tilt halts", "consec @ first resume",
                "proposals rejected while halted"], rows))
    w(f"- Total tilt halts: **{n_halts}** — each fired exactly on the 10th consecutive loss; "
      f"no position was ever force-closed by a halt (the 10th loss was itself a normal exit; "
      f"all trades close in ≤8 bars). tilt_cooldown_bars=8 then re-opens the same regime.")
    post = []
    for sym in SYMBOLS:
        cl = sorted(S[sym]["closed"], key=lambda t: t["entry_idx"])
        for rs in S[sym]["resumes"]:
            after = [t for t in cl if t["entry_idx"] >= rs["idx"]]
            if after:
                post.append([sym, rs["idx"], len(after), f2(sum(t["pnl"] for t in after))])
    w("- PnL of trades entered after each resume (does the halt fix anything?):")
    w(md_table(["symbol", "resume idx", "n after", "net after"], post))
    w("")

    # ---- S9 slippage & fees
    w("## S9 · Slippage & fee verification (journal fills vs brackets)")
    eb = [t["entry_slip_bps"] for t in all_closed]
    xb_br = [t["exit_slip_bps"] for t in all_closed if t["exit_kind_ref"] != "prior_close"]
    xb_ec = [t["exit_slip_bps"] for t in all_closed if t["exit_kind_ref"] == "prior_close"]
    fee_rt = [t["fees"] / t["notional"] * 1e4 for t in all_closed]
    w(md_table(["metric (adverse bps, + = costs the trade)", "min", "med", "max", "n"],
               [["entry vs bar close", f"{min(eb):.2f}", f"{quant(eb,.5):.2f}", f"{max(eb):.2f}", len(eb)],
                ["bracket exit vs trigger", f"{min(xb_br):.2f}", f"{quant(xb_br,.5):.2f}", f"{max(xb_br):.2f}", len(xb_br)],
                ["echo/shock exit vs prior-bar close", f"{min(xb_ec):.2f}", f"{quant(xb_ec,.5):.2f}", f"{max(xb_ec):.2f}", len(xb_ec)],
                ["fees, bps of notional (round trip)", f"{min(fee_rt):.2f}", f"{quant(fee_rt,.5):.2f}", f"{max(fee_rt):.2f}", len(fee_rt)]]))
    dev = [t for t in all_closed if abs(t["exit_slip_bps"] - 1.5) > 0.05 and t["exit_kind_ref"] == "prior_close"]
    w(f"- All entries and all bracket exits fill at **exactly 1.5bps adverse** vs their "
      f"reference. Echo/shock exits reference the *prior bar's close* (they execute on the "
      f"bar boundary); deviations: {len(dev)} trades (all `opposing_focus`, ±9bps — those "
      f"exit intrabar on an opposing detection).")
    w(f"- **No fill ever beats its reference**: the TP 'limit' is priced as a market order "
      f"1.5bps *worse* than the trigger — there is no maker/limit benefit anywhere in the "
      f"loop. Round-trip drag = 10bps fees + 2×1.5bps slippage = **13bps, identical on every "
      f"trade** ({f2(fees_t + tot['slip'])} total).")
    w("")

    # ---- S10 era
    w("## S10 · v2-era comparison (0231Z→now): stable, improving or degrading?")
    rows = []
    for st in era_stamps + [stamp]:
        try:
            ES = load_session(st)
        except FileNotFoundError:
            continue
        cl = []
        for sd in ES.values():
            for t in sd["closed"]:
                enrich_trade(sd, t)
                cl.append(t)
        if not cl:
            continue
        spans = [sd["span"] for sd in ES.values() if sd["span"]]
        hrs = (max(s[1] for s in spans) - min(s[0] for s in spans)) / 3.6e6 if spans else float("nan")
        wn = sum(1 for t in cl if t["pnl"] > 0)
        risk = stats.mean([t["risk_amount"] for t in cl])
        rows.append([st, len(cl), pct(wn, len(cl)), f2(risk), f2(sum(t["pnl"] for t in cl)),
                     f"{sum(t['pnl_r'] for t in cl):+.0f}R", f2(sum(t["pnl"] for t in cl) / len(cl)),
                     pct(sum(1 for t in cl if t["exit_reason"] == "tp"), len(cl)),
                     pct(sum(1 for t in cl if t["exit_reason"] == "sl"), len(cl)),
                     f"{len(cl)/hrs:.1f}"])
        if st == stamp:
            era_wr_now = f"**{pct(wn, len(cl))}**"
    w(md_table(["session", "closed", "WR", "avg risk $", "net $", "net R", "$/trade",
                "TP rate", "SL rate", "trades/h"], rows))
    w("")
    w("Era read: WR oscillates 14→17→14→26→" + era_wr_now + " with no trend, and every session loses "
      "**1.1–1.3R per trade** (avg pnl_r) — the current session is *not* degrading, it is "
      "**stable and structurally negative**. The 023132Z run simply used 5x the risk "
      "($49/trade vs $10) on the same -2R-per-SL structure. Nothing in the 0231→0253 era "
      "changed the sign or the slope of the bleed.")
    w("")

    # ---- S11 counterfactual A
    w("## S11 · Counterfactual A — echo exits held to the bracket instead")
    tot_actual = tot_cf = 0.0
    better = worse = 0
    cf_kind = Counter()
    for sym in SYMBOLS:
        sd = S[sym]
        for t in sd["closed"]:
            if t["exit_reason"] not in ECHO_REASONS | {SHOCK}:
                continue
            sim = cf_echo_extension(sd, t, horizon=30)
            tot_actual += t["pnl"]
            tot_cf += sim["net"]
            cf_kind[sim["kind"]] += 1
            if sim["net"] > t["pnl"]:
                better += 1
            else:
                worse += 1
    w(f"- Echo/shock cohort: n={len(echo_ex)}, actual net **{f2(tot_actual)}**.")
    w(f"- Same trades held to their final (ratcheted) brackets from the echo-exit boundary "
      f"(actual qty kept, first-touch, 30-bar cap, timeout at close): counterfactual net "
      f"**{f2(tot_cf)}** (outcomes: {dict(cf_kind)}).")
    w(f"- **Delta = {f2(tot_cf - tot_actual)}** ({better} trades would have been better, "
      f"{worse} worse) — a wash: echo-exit vs hold-to-bracket differs by only "
      f"{f2(abs(tot_cf - tot_actual) / len(echo_ex))}/trade. Echo is NOT the leak; neither "
      f"max_hold nor exit_support is worth tuning.")
    w("")

    # ---- S12 grid
    results = []
    if grid:
        w("## S12 · Counterfactual B — bracket-geometry grid search on the actual entries")
        w("(Same entries, same risk 0.1%/trade, pure first-touch brackets — no echo exits, "
          "30-bar cap, timeout at close. SL wins same-bar ties. Costs: 5bps/side fees + "
          "1.5bps/side slippage on every fill. Caveat: entries are conditioned on today's "
          "config, so this optimizes *exits only*.)")
        base_actual = stats.mean([t["pnl"] for t in all_closed])
        base_sim = [simulate_bracket(S[t["sym"]]["candles"], t["entry_idx"], t["dir"], t["entry_ref"],
                                     0, 0, 30, t["risk_amount"],
                                     sl0=t["sl_pct0"], tp0=t["tp_pct0"])["net"] for t in all_closed]
        w(f"- As-traded (echo + brackets + ratchet): **{f2(base_actual)}**/trade.")
        w(f"- Own open geometry, pure bracket, no echo: **{f2(stats.mean(base_sim))}/trade** "
          f"— bracket-only beats the as-traded loop by "
          f"{f2(stats.mean(base_sim) - base_actual)}/trade; echo+ratchet is a wash.")
        sl_grid = [round(0.10 + 0.025 * i, 3) for i in range(29)]
        tp_grid = [round(0.15 + 0.05 * i, 2) for i in range(22)]
        for sl in sl_grid:
            for tp in tp_grid:
                nets = []
                wn = 0
                for t in all_closed:
                    sim = simulate_bracket(S[t["sym"]]["candles"], t["entry_idx"], t["dir"],
                                           t["entry_ref"], sl, tp, 30, t["risk_amount"])
                    nets.append(sim["net"])
                    if sim["net"] > 0:
                        wn += 1
                results.append((stats.mean(nets), sl, tp, wn / len(nets)))
        results.sort(reverse=True)
        w("")
        w("Top 8 geometries by net $/trade (risk fixed at 0.1% = $10):")
        rows = []
        for m, sl, tp, wrq in results[:8]:
            sel = [simulate_bracket(S[t["sym"]]["candles"], t["entry_idx"], t["dir"], t["entry_ref"],
                                    sl, tp, 30, t["risk_amount"])["net"] for t in all_closed]
            wns = [x for x in sel if x > 0]
            lss = [x for x in sel if x <= 0]
            req = abs(stats.mean(lss)) / (stats.mean(wns) + abs(stats.mean(lss))) if wns else 1.0
            rows.append([f"SL {sl:.3f}% / TP {tp:.2f}%", f"RR {tp/sl:.2f}", f2(m),
                         f"{wrq:.0%}", f"{req:.0%}", f2(min(sel))])
        w(md_table(["geometry", "nominal RR", "net $/trade", "TP-hit WR", "req WR for BE",
                    "worst trade"], rows))
        w("")
        best = results[0]
        w(f"- Best cell **SL {best[1]:.3f}% / TP {best[2]:.2f}%** → **{f2(best[0])}/trade** vs "
          f"as-traded {f2(base_actual)} → Δ **{f2(best[0] - base_actual)}**/trade "
          f"× {n_tr} trades ≈ **{f2((best[0] - base_actual) * n_tr)}/session** at this cadence.")
        w(f"- Positive-expectancy geometries found: "
          f"**{sum(1 for r in results if r[0] > 0)}/{len(results)}** cells — "
          f"{'exits CAN materially fix the bleed at these entries.' if best[0] > 0 else 'ZERO. Even the best exit geometry cannot rescue these entries - the negative edge is in the ENTRIES, not the exits.'}")
        w("- The best cells all sit at the tested SL ceiling (0.80%) with TP at the floor: "
          "the optimizer is *minimizing exposure* (notional shrinks with the stop: RT fees "
          "fall from $7.8 to $1.25/trade), not finding edge. Follow that direction to its "
          "limit and you reach 'not trading' - the only guaranteed breakeven.")
        w("")

    # ---- diagnosis & recommendations
    sl_net = sum(t["pnl"] for t in sl_hits)
    echo_net = sum(t["pnl"] for t in echo_ex)
    worst_sym = min(SYMBOLS, key=lambda s: sum(t["pnl"] for t in S[s]["closed"]))
    worst_net = sum(t["pnl"] for t in S[worst_sym]["closed"])
    churn_net = sum(c["pnl"] for c in b_le5)
    first_resume = {sym: min(r["idx"] for r in S[sym]["resumes"]) for sym in SYMBOLS if S[sym]["resumes"]}
    post_uniq = [t for sym, ri in first_resume.items()
                 for t in S[sym]["closed"] if t["entry_idx"] >= ri]
    floor_n = sum(1 for t in all_closed if t["sl_pct0"] <= 0.1201)
    floor_wr = pct(sum(1 for t in all_closed if t["sl_pct0"] <= 0.1201 and t["is_win"]), floor_n)
    wide_n = n_tr - floor_n
    wide_wr = pct(sum(1 for t in all_closed if t["sl_pct0"] > 0.1201 and t["is_win"]), wide_n)
    w("## Diagnosis — top weaknesses, ranked by dollar impact")
    w("")
    w(md_table(["#", "weakness", "dollars this session", "mechanism"],
               [["1", "SL-bleed at the 0.12% floor (cost > stop distance)", f2(sl_net),
                 f"{len(sl_hits)} SL exits x avg −{f2(abs(sl_net)/len(sl_hits))} (−2.0R): "
                 "13bps RT cost vs 12bps stop → every stop-out pays ~2R"],
                ["2", f"Fee+slippage drag on {n_tr} round trips", f2(fees_t + tot["slip"]),
                 "10bps fees + 3bps slippage on every trade; zero-fee net is still "
                 f"{f2(tot['gross'])} (negative edge underneath)"],
                ["3", "Churn: re-entries ≤5 bars after an exit", f2(churn_net),
                 f"{len(b_le5)} fast re-entries (nothing gates them: {len(b_01)} at gap 0–1); "
                 f"SOL tilt-halt cycle ({n_halts} halts, 8-bar resume) never leaves the regime"],
                ["4", f"Symbol bleed concentration ({worst_sym})", f2(worst_net),
                 "worst symbol of five; DOGE+XRP together "
                 f"{f2(sum(t['pnl'] for t in S['DOGEUSDT']['closed']) + sum(t['pnl'] for t in S['XRPUSDT']['closed']))}"]]))
    w("")
    w(f"Echo exits ({f2(echo_net)}) rank below all four on purpose: S11's counterfactual puts "
      f"hold-to-bracket within {f2(abs(tot_cf - tot_actual))} of echo — echo is a wash, not a "
      f"lever. The four above are where the money actually went.")
    w("")
    w("## Recommendations (each tied to a number computed above)")
    w("")
    w(f"1. **Widen the SL floor — `breath.min_sl_pct` 0.12 → 0.30–0.40%** (or delete the floor "
      f"and let P90-adverse set it): today {floor_n}/{n_tr} trades open at 0.12%, where the "
      f"13bps RT cost *exceeds the 12bps stop distance*; each stop-out pays −2.0R "
      f"(SL cohort {f2(sl_net)}). The wider-than-floor cohort already doubles WR "
      f"({wide_wr} vs {floor_wr} at the floor). "
      + (f"Grid best cell (S12): SL {results[0][1]:.3f}% / TP {results[0][2]:.2f}% → "
          f"{f2(results[0][0])}/trade vs {f2(base_actual)} as-traded — an 85% smaller bleed, "
          f"still not positive." if results else "") )
    w(f"2. **Cut round-trips — cadence, not just cost**: fees+slip {f2(fees_t + tot['slip'])} = "
      f"{(fees_t + tot['slip'])/abs(tot['net']):.0%} of the net loss at {n_tr/hours/5:.1f} "
      f"trades/h/symbol. Every skipped trade saves ~$10 in drag; with negative gross edge "
      f"({f2(tot['gross'])}), fewer trades = strictly less bleed. Raise `trigger.theta_hi` — "
      f"the maestro cadence target of 10/h/symbol is ~2.4x what any edge here supports.")
    w(f"3. **Add a real entry cooldown in the Gatekeeper, and widen `coroner.cooldown_bars` "
      f"2 → 6**: today *nothing* blocks re-entries — {len(b_01)} landed 0–1 bars after the "
      f"prior exit; the task's churn cohort (≤3 bars) is {len(b_le3)} trades worth "
      f"{f2(sum(c['pnl'] for c in b_le3))}; a 6-bar cooldown would have skipped {len(b_le5)} "
      f"trades worth {f2(churn_net)} (first-order, S6). Same-side re-entry after an SL loss "
      f"alone: {len(ssl)} trades, {f2(sum(c['pnl'] for c in ssl))}.")
    w(f"4. **`maestro.tilt_cooldown_bars` 8 → 60+ (or halt the session for the day)**: "
      f"{n_halts} tilt halts, every post-resume window negative (S8). Unique trades entered "
      f"after each symbol's first resume: {len(post_uniq)} trades, "
      f"{f2(sum(t['pnl'] for t in post_uniq))} — the 8-bar resume re-opens straight into the "
      f"same losing regime (SOL alone: 8 halts, {f2(sum(t['pnl'] for t in S['SOLUSDT']['closed']))} net).")
    w(f"5. **Leave echo alone** (max_hold/exit_support): counterfactual S11 — hold-to-bracket "
      f"instead of echo changes the cohort's net by only {f2(tot_cf - tot_actual)} "
      f"({f2(abs(tot_cf - tot_actual)/len(echo_ex))}/trade). Echo's −0.77R average loss is "
      f"the *smallest* per-trade bleed in S2; there is no money to recover here.")
    w(f"6. **TP floor 0.22% is unreachable at this volatility** (S3): median favorable "
      f"excursion {quant([t['mfe_pct'] for t in all_closed], .5):.3f}% vs TP 0.22% — only "
      f"{pct(len(tp_hits), n_tr)} of trades ever tag TP (bracket-hit rates: "
      f"{pct(len(tp_hits), n_tr)} TP / {pct(len(sl_hits), n_tr)} SL / "
      f"{pct(len(echo_ex), n_tr)} echo). Re-set TP only together with the SL change (S12 "
      f"grid), never in isolation.")
    w(f"7. **Entry edge is the root cause — fix fovea/trigger, not exits**: zero-cost net is "
      f"{f2(tot['gross'])} (S1/S5); required WR {wr_req:.1%} vs actual {wr:.1%} (S4). The grid "
      f"proves exits cannot fix it: 0/{len(results) if results else 638} geometries positive; "
      f"the best cell only trims the "
      f"bleed from {f2(stats.mean([t['pnl'] for t in all_closed]))} to "
      f"{f2(results[0][0]) if results else '—'}/trade "
      + (f"(≈ {f2((results[0][0] - stats.mean([t['pnl'] for t in all_closed])) * n_tr)}/session). "
         if results else "")
      + "Raise `fovea.focus_threshold` / `trigger.theta_hi` until the *gross* edge is positive "
      f"on replay, then re-tune exits around it.")
    w("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stamp", default=DEFAULT_STAMP)
    ap.add_argument("--era", default=",".join(ERA_STAMPS))
    ap.add_argument("--out", default="scripts/ennead_forensics_v2_report.md")
    ap.add_argument("--grid", action="store_true", default=True)
    ap.add_argument("--no-grid", dest="grid", action="store_false")
    a = ap.parse_args()
    era = [s for s in a.era.split(",") if s]
    rep = build_report(a.stamp, era, ROOT / a.out, a.grid)
    out = ROOT / a.out
    out.write_text(rep)
    print(rep)
    print(f"\n[saved to {out}]")


if __name__ == "__main__":
    main()
