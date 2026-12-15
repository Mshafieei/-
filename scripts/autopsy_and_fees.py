#!/usr/bin/env python3
"""Full 7-trade autopsy (streaming, fast) + A/B ladder summary + VRC fee grounding.
Run: python3 /home/z/my-project/scripts/autopsy_and_fees.py
Designed after the 120s timeout of the naive full scan: only lines containing
gate events are json-parsed; no giant event lists are stored."""
import json, glob, os
from collections import Counter
from datetime import datetime, timezone

MY = "/home/z/my-project"
CUTOFF = 1796774400  # Dec 9 2026 00:00 UTC

def ts2str(ms):
    if not ms:
        return "?"
    if ms > 1e12:
        ms = ms / 1000.0
    return datetime.fromtimestamp(ms, tz=timezone.utc).strftime("%m-%d %H:%M")

# ---------- PART A: full autopsy (real engine trades only) ----------
files = []
for f in glob.glob(f"{MY}/runs/live/*/session-*/journal.jsonl"):
    if "_quarantine" in f:
        continue
    if os.path.getmtime(f) >= CUTOFF:
        files.append(f)
files.sort(key=lambda f: os.path.getmtime(f))

trades, positions = [], {}
gate_counts = Counter()
file_stats = []

for f in files:
    sym = f.split("/runs/live/")[1].split("/")[0]
    sess = f.split("/")[-2]
    n = 0
    hits = 0
    for line in open(f, errors="replace"):
        n += 1
        if ('"topic": "gate.' not in line) and ('"topic":"gate.' not in line):
            continue
        try:
            e = json.loads(line)
        except Exception:
            continue
        topic = e.get("topic", "?")
        p = e.get("payload", {}) or {}
        gate_counts[topic] += 1
        hits += 1
        if topic == "gate.opened":
            positions[sym] = {"open_ts": e.get("ts", 0), "open": p, "sess": sess}
        elif topic == "gate.closed":
            po = positions.pop(sym, {})
            trades.append({"symbol": sym, "session": sess, "close": p,
                           "open": po.get("open"), "open_ts": po.get("open_ts")})
    file_stats.append((f, n, hits))

trades.sort(key=lambda t: ((t["close"] or {}).get("ts", 0)) or 0)

print("=== A) REAL ENGINE TRADES (cutoff Dec 9 00:00 UTC) ===")
wins = losses = 0
tot_pnl = tot_fee = 0.0
for i, t in enumerate(trades, 1):
    c, o = t["close"] or {}, t.get("open") or {}
    pnl = c.get("pnl", c.get("realized_pnl", 0)) or 0
    fee = c.get("fees", c.get("fee", 0)) or 0
    slip = c.get("slippage_cost", 0) or 0
    reason = c.get("exit_reason", "?")
    side = c.get("side", o.get("side", "?"))
    br = (c.get("brackets") or o.get("brackets") or {})
    slp = br.get("sl_pct")
    forced = br.get("forced")
    bars = (c.get("exit_detail") or {}).get("bars_held")
    dur = ""
    if t.get("open_ts") and c.get("ts"):
        dur = f"{(c['ts'] - t['open_ts']) / 1000:.0f}s"
    w = "WIN " if pnl > 0 else "LOSS"
    wins += 1 if pnl > 0 else 0
    losses += 1 if pnl <= 0 else 0
    tot_pnl += pnl
    tot_fee += fee
    print(f"#{i} [{w}] {t['symbol']} {side} | pnl={pnl:+.2f} fee={fee:.2f} slip={slip:.2f} | exit={reason} bars={bars} dur={dur}")
    print(f"    sl_pct={slp} forced={forced} | entry_idx={(o.get('entry_idx') or c.get('entry_idx'))} risk={(o.get('risk_amount') or c.get('risk_amount'))}")
    print(f"    opened={ts2str(t.get('open_ts'))} closed={ts2str(c.get('ts'))} session={t['session']}")
    cod = c.get("cod") or []
    if cod:
        print(f"    cod={cod}")
print(f"\nTOTAL: {len(trades)} trades | {wins}W/{losses}L | pnl={tot_pnl:+.2f} fees={tot_fee:.2f}")
print("gate topic counts:", dict(gate_counts))
print("biggest scanned journals (lines):")
for f, n, hits in sorted(file_stats, key=lambda x: -x[1])[:5]:
    print(f"  {n:>9} lines ({hits} gate events) {f.split('/runs/live/')[1]}")

json.dump(trades, open(f"{MY}/runs/autopsy/v45_trades_full.json", "w"), default=str, indent=1)
print("saved -> runs/autopsy/v45_trades_full.json")

# ---------- PART B: A/B ladder ----------
print("\n=== B) A/B LADDER (ab-gates-20261214, 5000 bars/symbol, 83h tape) ===")
def arm_summary(path, name):
    try:
        d = json.load(open(path))
    except Exception as ex:
        print(name, "parse fail:", ex)
        return
    for arm, syms in d.items():
        tt = sum((s.get("trades") or 0) for s in syms.values())
        pp = sum(((s.get("journal") or {}).get("proposals") or 0) for s in syms.values())
        mb = sum((((s.get("journal") or {}).get("rejected") or {}).get("missing_brackets") or 0) for s in syms.values())
        npnl = sum((s.get("net_pnl") or 0) for s in syms.values())
        ffees = sum((s.get("fees_total") or 0) for s in syms.values())
        print(f"{arm:>4}: trades={tt:>2} proposals={pp:>3} missing_brackets={mb:>3} net_pnl={npnl:+.2f} fees={ffees:.2f}")

arm_summary(f"{MY}/ennead/RELEASES/runs/ab-gates-20261214/results/ab_results.json", "ab_results")
arm_summary(f"{MY}/ennead/RELEASES/runs/ab-gates-20261214/results/frontier_results.json", "frontier")

# ---------- PART C: VRC fee grounding ----------
print("\n=== C) VRC ENGINE FEE MODEL (realdata state) ===")
def dig(o, pre="", out=None, depth=0):
    if out is None:
        out = []
    if depth > 3 or not isinstance(o, dict):
        return out
    for k, v in o.items():
        kk = f"{pre}{k}"
        if any(t in k.lower() for t in ("fee", "maker", "taker", "slip", "bps", "cost_model")) and not isinstance(v, (dict, list)):
            out.append(f"{kk} = {v}")
        dig(v, kk + ".", out, depth + 1)
    return out

for name in ("exectest_BTCUSDT", "honest_BTCUSDT"):
    p = f"{MY}/realdata/state/{name}.json"
    try:
        d = json.load(open(p))
        print(f"-- {name} --")
        for l in dig(d)[:12]:
            print("  ", l)
        for l in dig(d, "cfg.")[:0]:
            pass
    except Exception as ex:
        print(name, "fail:", ex)

csvp = f"{MY}/realdata/state/exectest_BTCUSDT_trades.csv"
try:
    rows = open(csvp).read().strip().splitlines()
    print(f"-- exectest trades CSV: {len(rows)} rows --")
    print("header:", rows[0][:220])
    for r in rows[-4:]:
        print("  ", r[:220])
except Exception as ex:
    print("csv fail:", ex)
print("DONE")
