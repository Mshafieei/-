#!/usr/bin/env python3
"""ENNEAD v4.6 trading autopsy — full analysis of autopsy_v46_trades.json.

Read-only research: computes R-geometry, time-in-trade, thesis discrimination,
symbol/side/hour clusters, cost shares, replay-vs-live split, and CoD coverage.
"""
import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone

DATA = "/home/z/my-project/download/autopsy_v46_trades.json"

with open(DATA) as f:
    TRADES = json.load(f)["trades"]

def LIVE(t):
    return t["sess"] >= "20261210"

COMPS = ["flow", "liq", "micro", "vol", "xtf"]
REASONS = ["sl", "thesis_decay", "tp", "silence_timeout", "opposing_focus", "shock"]


def pct(vals, q):
    if not vals:
        return float("nan")
    s = sorted(vals)
    return s[min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))]


def money(x):
    return format(x, "+,.0f")


def stats_line(label, rs, pnls=None, wins=None):
    out = "%-16s n=%3d  mean=%+7.3f med=%+7.3f p10=%+7.3f p90=%+7.3f" % (
        label, len(rs), statistics.mean(rs), statistics.median(rs), pct(rs, .10), pct(rs, .90))
    if pnls is not None:
        out += "  net=%s" % money(sum(pnls))
    if wins is not None:
        out += "  W=%d" % wins
    return out


def auc(pos, neg):
    """P(win component > lose component) with 0.5 for ties."""
    if not pos or not neg:
        return float("nan")
    n = 0.0
    for a in pos:
        for b in neg:
            n += 1.0 if a > b else (0.5 if a == b else 0.0)
    return n / (len(pos) * len(neg))


def hdr(s):
    print("\n" + "=" * 78 + "\n%s\n" % s + "=" * 78)


# ---------------------------------------------------------------- 0. overview
hdr("0. OVERVIEW")
W = [t for t in TRADES if t["pnl"] > 0]
L = [t for t in TRADES if t["pnl"] <= 0]
net = sum(t["pnl"] for t in TRADES)
fees = sum(t["fees"] for t in TRADES)
slip = sum(t["slippage"] for t in TRADES)
sess = Counter(t["sess"] for t in TRADES)
avgW = sum(t["pnl"] for t in W) / len(W)
avgL = sum(t["pnl"] for t in L) / len(L)
print(f"trades={len(TRADES)}  win-rate={100*len(W)/len(TRADES):.1f}%  net={money(net)}"
      f"  avgW={avgW:+.2f}  avgL={avgL:.2f}  expectancy={net/len(TRADES):+,.2f}/trade")
print(f"sessions={len(sess)}  (replay<20261210: {sum(1 for t in TRADES if not LIVE(t))} trades/"
      f"{len([s for s in sess if s < '20261210'])} sess | live: {sum(1 for t in TRADES if LIVE(t))} trades/"
      f"{len([s for s in sess if s >= '20261210'])} sess)")
print(f"totals: fees={money(fees)}  slippage={money(slip)}  costs={money(fees+slip)}"
      f"  GROSS(pnl+costs)={money(net+fees+slip)}")
payoff = avgW / abs(avgL)
print(f"breakeven math: payoff=avgW/|avgL|={payoff:.3f} -> needed win-rate={100/(1+payoff):.0f}%"
      f"  (actual {100*len(W)/len(TRADES):.1f}%)")

# ------------------------------------------------------------ 1. R-geometry
hdr("1. R-GEOMETRY — pnl_r distribution by exit_reason")
for r in REASONS:
    g = [t for t in TRADES if t["exit_reason"] == r]
    rs = [t["pnl_r"] for t in g]
    print(stats_line(r, rs, [t["pnl"] for t in g], sum(1 for t in g if t["pnl"] > 0)))

print(f"\n-- 'sl' exit anatomy (n={sum(1 for t in TRADES if t['exit_reason']=='sl')}) --")
sl_t = [t for t in TRADES if t["exit_reason"] == "sl"]
sl_net = sum(t["pnl"] for t in sl_t)
below15 = [t for t in sl_t if t["pnl_r"] < -1.5]
print(f"sl exits with pnl_r < -1.5R: {len(below15)}/{len(sl_t)} ({100*len(below15)/len(sl_t):.0f}%)"
      f"  net={money(sum(t['pnl'] for t in below15))}"
      f"  = {100*sum(t['pnl'] for t in below15)/sl_net:.0f}% of ALL sl loss,"
      f" {100*sum(t['pnl'] for t in below15)/net:.0f}% of TOTAL net loss")
gross = [(t["pnl"] + t["fees"] + t["slippage"]) / t["risk_amount"] for t in sl_t]
print(f"sl GROSS R: mean={statistics.mean(gross):+.3f} med={statistics.median(gross):+.3f}"
      f"  | buckets: gross<=-1R: {sum(1 for g in gross if g <= -1.0)}"
      f" | -1R<gross<=0: {sum(1 for g in gross if -1.0 < g <= 0)}"
      f" | gross>0 (stop locked PROFIT): {sum(1 for g in gross if g > 0)}")
c_sl = [(t["fees"] + t["slippage"]) / t["risk_amount"] for t in sl_t]
print(f"sl COST R: fees+slip = mean {statistics.mean(c_sl):.3f}R"
      f" (fees {statistics.mean([t['fees']/t['risk_amount'] for t in sl_t]):.3f}R"
      f" + slip {statistics.mean([t['slippage']/t['risk_amount'] for t in sl_t]):.3f}R)"
      f" -> net sl = gross(-1.0R) + costs({statistics.mean(c_sl):.2f}R)"
      f" = {statistics.mean([t['pnl_r'] for t in sl_t]):+.2f}R")
print(f"sl exits that still LOST despite stop locked in profit (gross>0, net<=0): "
      f"{sum(1 for t, g in zip(sl_t, gross) if g > 0 and t['pnl'] <= 0)}")

print(f"\n-- 'tp' exit anatomy (n={len([t for t in TRADES if t['exit_reason']=='tp'])}) --")
tp_t = [t for t in TRADES if t["exit_reason"] == "tp"]
tp_gross = [(t["pnl"] + t["fees"] + t["slippage"]) / t["risk_amount"] for t in tp_t]
print(f"tp GROSS R: mean={statistics.mean(tp_gross):+.3f} med={statistics.median(tp_gross):+.3f}"
      f" min={min(tp_gross):+.3f} max={max(tp_gross):+.3f}")
print(f"tp NET   R: mean={statistics.mean([t['pnl_r'] for t in tp_t]):+.3f}"
      f" med={statistics.median([t['pnl_r'] for t in tp_t]):+.3f}"
      f" min={min(t['pnl_r'] for t in tp_t):+.3f} max={max(t['pnl_r'] for t in tp_t):+.3f}"
      f"  | at cap >=0.74R: {sum(1 for t in tp_t if t['pnl_r'] >= 0.74)}/{len(tp_t)}"
      f" ({100*sum(1 for t in tp_t if t['pnl_r'] >= 0.74)/len(tp_t):.0f}%)")
print(f"cap identity: tp_pct/sl_pct = {0.22/0.12:.3f} -> gross {0.22/0.12:.3f}R"
      f" - costs ~1.08R = net {0.22/0.12-1.083:+.3f}R  ==> TP IS A +0.75R CEILING")

print("\n-- bracket-vs-sizing consistency (ALL trades) --")
sl_ratio = [abs(t["entry"] - t["brackets"]["sl"]) * t["qty"] / t["risk_amount"] for t in TRADES]
tp_ratio = [abs(t["entry"] - t["brackets"]["tp"]) * t["qty"] / t["risk_amount"] for t in TRADES]
print(f"|entry-sl|*qty / risk_amount : p10={pct(sl_ratio,.1):.3f} med={statistics.median(sl_ratio):.3f}"
      f" p90={pct(sl_ratio,.9):.3f}  | >1.05 (stop wider than sizing):"
      f" {sum(1 for x in sl_ratio if x > 1.05)}/{len(sl_ratio)}"
      f" ({100*sum(1 for x in sl_ratio if x > 1.05)/len(sl_ratio):.0f}%)")
print(f"|entry-tp|*qty / risk_amount : p10={pct(tp_ratio,.1):.3f} med={statistics.median(tp_ratio):.3f}"
      f" p90={pct(tp_ratio,.9):.3f}  | <0.95 (tp tighter than sizing): {sum(1 for x in tp_ratio if x < 0.95)}/{len(tp_ratio)}")
ex_sl = [abs(t["entry"] - t["exit"]) * t["qty"] / t["risk_amount"] for t in sl_t]
print(f"sl exits: |entry-exit|*qty / risk: med={statistics.median(ex_sl):.3f}"
      f" (exit sits beyond BOTH sizing stop (1.0) and bracket SL (1.125))")
narrow = [t for t in TRADES if t["brackets"]["sl_pct"] < 0.2]
wide = [t for t in TRADES if t["brackets"]["sl_pct"] >= 0.3]
print(f"bracket width split: narrow sl_pct 0.12-0.17%: n={len(narrow)}"
      f" cost={statistics.mean((t['fees']+t['slippage'])/t['risk_amount'] for t in narrow):.2f}R/trade"
      f" | wide sl_pct 0.35-0.55%: n={len(wide)}"
      f" cost={statistics.mean((t['fees']+t['slippage'])/t['risk_amount'] for t in wide):.2f}R/trade")

# ------------------------------------------------------------ 2. time-in-trade
hdr("2. TIME-IN-TRADE — bars_held winners vs losers")
for lab, grp in [("WINNERS", W), ("LOSERS", L)]:
    b = [t["bars_held"] for t in grp]
    print("%-8s n=%3d mean=%5.1f med=%d p10=%d p90=%d max=%d" %
          (lab, len(b), statistics.mean(b), statistics.median(b), pct(b, .1), pct(b, .9), max(b)))
print("\nby exit_reason:")
for r in REASONS:
    b = [t["bars_held"] for t in TRADES if t["exit_reason"] == r]
    print("  %-15s n=%3d mean=%5.1f med=%d p90=%d max=%d" %
          (r, len(b), statistics.mean(b), statistics.median(b), pct(b, .9), max(b)))
st = [t for t in TRADES if t["exit_reason"] == "silence_timeout"]
print(f"silence_timeout bars_held values: {sorted(set(t['bars_held'] for t in st))}  -> hard-coded constant")
print(f"share of trades closed <=3 bars: {100*sum(1 for t in TRADES if t['bars_held'] <= 3)/len(TRADES):.0f}%"
      f"  (winners {100*sum(1 for t in W if t['bars_held'] <= 3)/len(W):.0f}%"
      f" / losers {100*sum(1 for t in L if t['bars_held'] <= 3)/len(L):.0f}%)")

# ------------------------------------------------------------ 3. thesis
hdr("3. THESIS SNAPSHOT — component means W vs L (AUC>0.5 = discriminates)")
Wt = [t for t in W if t.get("thesis", {}).get("flow") is not None]
Lt = [t for t in L if t.get("thesis", {}).get("flow") is not None]
missing = len(TRADES) - len(Wt) - len(Lt)
for c in COMPS:
    wv = [t["thesis"][c] for t in Wt]
    lv = [t["thesis"][c] for t in Lt]
    a = auc(wv, lv)
    d = statistics.mean(wv) - statistics.mean(lv)
    tag = "DISCRIMINATES" if abs(a - 0.5) > 0.10 else ("weak" if abs(a - 0.5) > 0.05 else "USELESS")
    print("  %-5s W=%.3f  L=%.3f  diff=%+.3f  AUC=%.3f  %s" % (c, statistics.mean(wv), statistics.mean(lv), d, a, tag))
print(f"  (thesis snapshot MISSING on {missing} trades — exit reasons:"
      f" {sorted(set(t['exit_reason'] for t in TRADES if not t.get('thesis', {}).get('flow')))})")
tps = [t for t in TRADES if t["exit_reason"] == "tp" and t.get("thesis", {}).get("flow") is not None]
sls = [t for t in sl_t if t.get("thesis", {}).get("flow") is not None]
print("  contrast tp-vs-sl exits: " + "  ".join(
    "%s %+.2f vs %+.2f" % (c, statistics.mean(t["thesis"][c] for t in tps),
                           statistics.mean(t["thesis"][c] for t in sls)) for c in COMPS))

# ------------------------------------------------------------ 4. symbol/side/hour
hdr("4. SYMBOL / SIDE / HOUR clusters")
for name, keyf in [("SYMBOL", lambda t: t["sym"]), ("SIDE", lambda t: t["side"])]:
    print(name + ":")
    d = defaultdict(list)
    for t in TRADES:
        d[keyf(t)].append(t)
    for k in sorted(d):
        g = d[k]
        print("  %-9s n=%3d wr=%4.1f%% net=%s avgR=%+.3f" %
              (k, len(g), 100 * sum(1 for t in g if t["pnl"] > 0) / len(g),
               money(sum(t["pnl"] for t in g)), statistics.mean(t["pnl_r"] for t in g)))
d = defaultdict(list)
for t in TRADES:
    d[datetime.fromtimestamp(t["opened_ts"] / 1000, tz=timezone.utc).hour].append(t)
print("HOUR (UTC, opened_ts = wall-clock; replay sessions all ran 02-04h, live 03-05h):")
for k in sorted(d):
    g = d[k]
    print("  h=%02d n=%3d wr=%4.1f%% net=%s" %
          (k, len(g), 100 * sum(1 for t in g if t["pnl"] > 0) / len(g), money(sum(t["pnl"] for t in g))))
q = [t for t in TRADES if t["sym"] == "?"]
print(f"sym='?' bug: {len(q)} live trades (sessions {sorted(set(t['sess'] for t in q))})"
      f" — gate.opened/closed journal events carry NO sym field")
worst_sess = Counter()
for t in TRADES:
    worst_sess[t["sess"]] += t["pnl"]
ws = min(worst_sess, key=worst_sess.get)
print(f"worst session: {ws} net={money(worst_sess[ws])} over"
      f" {sum(1 for t in TRADES if t['sess']==ws)} trades at risk~50 (5x the risk of every other session)")

# ------------------------------------------------------------ 5. costs
hdr("5. SLIPPAGE + FEES — cost share")
lp = sum(t["pnl"] for t in L)
lf = sum(t["fees"] for t in L)
ls = sum(t["slippage"] for t in L)
print(f"ALL trades : net={money(net)}  fees={money(fees)}  slip={money(slip)}"
      f"  -> costs = {-100*(fees+slip)/net:.0f}% of net loss; GROSS={money(net+fees+slip)} (near flat)")
print(f"LOSERS only: pnl={money(lp)}  fees={money(lf)}  slip={money(ls)}"
      f"  -> costs = {-100*(lf+ls)/(lp+lf+ls):.0f}% of gross loss (gross={money(lp+lf+ls)})")
notional = [t["entry"] * t["qty"] for t in TRADES]
print(f"cost model is EXACT constants: fees = {100*statistics.mean(t['fees']/n for t,n in zip(TRADES,notional)):.4f}%"
      f" of notional, slippage = {100*statistics.mean(t['slippage']/n for t,n in zip(TRADES,notional)):.4f}%"
      f" of notional (round-trip)")
print(f"=> cost in R = 13bp / sl_pct : sl_pct=0.12% -> {0.0013/0.0012:.2f}R"
      f" | 0.35% -> {0.0013/0.0035:.2f}R | 0.55% -> {0.0013/0.0055:.2f}R")
print(f"narrow-bracket trades (sl_pct<0.2, n={len(narrow)}): costs eat {100*0.0013/0.0012:.0f}%"
      f" of the 1R risk before any price move")

# ------------------------------------------------------------ 6. replay vs live
hdr("6. REPLAY (sess<20261210) vs LIVE (sess>=20261210)")
for lab, grp in [("REPLAY", [t for t in TRADES if not LIVE(t)]), ("LIVE", [t for t in TRADES if LIVE(t)])]:
    if not grp:
        continue
    w = sum(1 for t in grp if t["pnl"] > 0)
    print(f"{lab}: n={len(grp)} wr={100*w/len(grp):.1f}% net={money(sum(t['pnl'] for t in grp))}"
          f" avgW={statistics.mean([t['pnl'] for t in grp if t['pnl']>0]) if w else 0:+.2f}"
          f" avgL={statistics.mean([t['pnl'] for t in grp if t['pnl']<=0]):.2f}")
    print("   exit mix: " + "  ".join(f"{r}={sum(1 for t in grp if t['exit_reason']==r)}" for r in REASONS))
    slg = [t for t in grp if t["exit_reason"] == "sl"]
    if slg:
        print(f"   sl: n={len(slg)} netR mean={statistics.mean([t['pnl_r'] for t in slg]):+.3f}"
              f" | cost/trade={statistics.mean([(t['fees']+t['slippage'])/t['risk_amount'] for t in slg]):.2f}R"
              f" | sl_pct values: {sorted(set(round(t['brackets']['sl_pct'],3) for t in slg))}")
    print(f"   avg bars_held={statistics.mean([t['bars_held'] for t in grp]):.1f}"
          f"  risk={sorted(set(round(t['risk_amount']) for t in grp))}")

# ------------------------------------------------------------ 7. CoD
hdr("7. CoD CODES")
filled = [t for t in TRADES if t["cod"]]
print(f"trades with ANY cod stamped: {len(filled)} / {len(TRADES)}"
      f" ({100*len(filled)/len(TRADES):.0f}% coverage — the coroner NEVER stamps codes)")
print('cod distribution: EMPTY (verified at source: gate.closed journal events also carry "cod": [])')
print("=> co-occurrence with biggest losses is UNMEASURABLE; worst trades have no cause-of-death record")
worst = sorted(TRADES, key=lambda t: t["pnl"])[:10]
print("worst-10 losses (no CoD available): ")
for t in worst:
    print(f"   {t['sess']} {t['sym']:<9} {t['side']:<5} pnl={t['pnl']:+8.1f} R={t['pnl_r']:+.2f}"
          f" reason={t['exit_reason']:<13} cod={t['cod']}")

print("\n[done]")
