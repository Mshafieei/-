#!/usr/bin/env python3
"""Autopsy v2: session inventory + real-trade identification.
Order: state aggregate (ground truth) -> A/B ladder -> VRC fees -> session inventory -> trade listings.
Harness sessions (validation runs) get summary lines; real engine sessions get full trade lines."""
import json, glob, os, traceback
from datetime import datetime, timezone

MY = "/home/z/my-project"

def ts2str(ms):
    if not ms:
        return "?"
    if ms > 1e12:
        ms = ms / 1000.0
    return datetime.fromtimestamp(ms, tz=timezone.utc).strftime("%m-%d %H:%M")

# ---------- 0) state.json aggregate: ground truth ----------
print("=== 0) STATE AGGREGATE (ground truth target) ===")
try:
    st = json.load(open(f"{MY}/ennead/live/state.json"))
    agg = st.get("aggregate", {})
    flat = {k: v for k, v in agg.items() if not isinstance(v, (dict, list))}
    print("aggregate:", json.dumps(flat, default=str)[:700])
    ps = st.get("per_symbol", {})
    for s, d in ps.items():
        if isinstance(d, dict):
            keep = {k: d[k] for k in d if any(x in k.lower() for x in ("trade", "pnl", "fee", "win", "equity", "open")) and not isinstance(d[k], (dict, list))}
            if keep:
                print(" ", s, keep)
except Exception:
    traceback.print_exc()
print("PANEL TARGET (user screenshot): 7 trades | 1W/6L | pnl -64.24 | fees 38.03")

# ---------- 1) A/B ladder ----------
print("\n=== 1) A/B LADDER (5000 bars/symbol, 83h tape) ===")
def arm_summary(path, name):
    try:
        d = json.load(open(path))
    except Exception as ex:
        print(name, "parse fail:", ex)
        return
    if not isinstance(d, dict):
        print(name, "unexpected type:", type(d).__name__)
        return
    print(f"  [{name} top keys:] {list(d)[:10]}")
    for arm, syms in d.items():
        if not isinstance(syms, dict):
            print(f"  {arm}: (non-dict {type(syms).__name__}) {str(syms)[:80]}")
            continue
        sdicts = [v for v in syms.values() if isinstance(v, dict)]
        if not sdicts:
            continue
        tt = sum((s.get("trades") or 0) for s in sdicts)
        pp = sum(((s.get("journal") or {}).get("proposals") or 0) for s in sdicts)
        mb = sum((((s.get("journal") or {}).get("rejected") or {}).get("missing_brackets") or 0) for s in sdicts)
        npnl = sum((s.get("net_pnl") or 0) for s in sdicts)
        ffees = sum((s.get("fees_total") or 0) for s in sdicts)
        print(f"{arm:>4}: trades={tt:>2} proposals={pp:>3} miss_brk={mb:>3} net_pnl={npnl:+.2f} fees={ffees:.2f}")

arm_summary(f"{MY}/ennead/RELEASES/runs/ab-gates-20261214/results/ab_results.json", "ab_results")
arm_summary(f"{MY}/ennead/RELEASES/runs/ab-gates-20261214/results/frontier_results.json", "frontier")

# ---------- 2) VRC fee grounding ----------
print("\n=== 2) VRC ENGINE FEE MODEL (realdata) ===")
def dig(o, pre="", out=None, depth=0):
    if out is None:
        out = []
    if depth > 3 or not isinstance(o, dict):
        return out
    for k, v in o.items():
        kk = f"{pre}{k}"
        if any(t in k.lower() for t in ("fee", "maker", "taker", "slip", "bps", "cost")) and not isinstance(v, (dict, list)):
            out.append(f"{kk} = {v}")
        dig(v, kk + ".", out, depth + 1)
    return out

for name in ("exectest_BTCUSDT", "honest_BTCUSDT"):
    try:
        d = json.load(open(f"{MY}/realdata/state/{name}.json"))
        print(f"-- {name} --")
        for l in dig(d)[:10]:
            print("  ", l)
    except Exception as ex:
        print(name, "fail:", ex)
try:
    rows = open(f"{MY}/realdata/state/exectest_BTCUSDT_trades.csv").read().strip().splitlines()
    print(f"-- exectest trades CSV ({len(rows)} rows) --")
    print("header:", rows[0][:200])
    for r in rows[-3:]:
        print("  ", r[:200])
except Exception as ex:
    print("csv fail:", ex)

# ---------- 3) session inventory + trade listing ----------
print("\n=== 3) SESSIONS WITH TRADES (runs/live, mtime>=Dec9, excl _quarantine) ===")
CUTOFF = 1796774400
files = []
for f in glob.glob(f"{MY}/runs/live/*/session-*/journal.jsonl"):
    if "_quarantine" in f:
        continue
    if os.path.getmtime(f) >= CUTOFF:
        files.append(f)
files.sort(key=lambda f: os.path.getmtime(f))

sess = {}   # (sym, sess) -> list of dicts
opens = {}  # (sym, sess) -> open info
nfiles = 0
zero_sessions = 0
for f in files:
    sym = f.split("/runs/live/")[1].split("/")[0]
    sname = f.split("/")[-2]
    nfiles += 1
    lst = sess.setdefault((sym, sname), [])
    opened = opens.get((sym, sname))
    for line in open(f, errors="replace"):
        if ('"topic": "gate.' not in line) and ('"topic":"gate.' not in line):
            continue
        try:
            e = json.loads(line)
        except Exception:
            continue
        topic = e.get("topic", "?")
        p = e.get("payload", {}) or {}
        if topic == "gate.opened":
            opens[(sym, sname)] = {"ts": e.get("ts", 0), "p": p}
        elif topic == "gate.closed":
            oo = opens.pop((sym, sname), None) or {}
            op = oo.get("p") or {}
            br = p.get("brackets") or op.get("brackets") or {}
            lst.append({
                "pnl": p.get("pnl") or 0, "fee": p.get("fees", p.get("fee")) or 0,
                "slip": p.get("slippage_cost") or 0,
                "exit": p.get("exit_reason", "?"),
                "sl_pct": br.get("sl_pct"), "forced": br.get("forced"),
                "risk": op.get("risk_amount") or p.get("risk_amount"),
                "idx": op.get("entry_idx") or p.get("entry_idx"),
                "open_ts": oo.get("ts"), "close_ts": p.get("ts") or p.get("closed_ts"),
            })

trading = [(k, v) for k, v in sess.items() if v]
zero_sessions = nfiles - len(trading)
print(f"scanned {nfiles} session journals; {len(trading)} with trades, {zero_sessions} without")
print()
grand_pnl = grand_fee = 0.0
grand_n = grand_w = 0
for (sym, sname), lst in sorted(trading, key=lambda kv: kv[0][1]):
    n = len(lst)
    pnl = sum(t["pnl"] or 0 for t in lst)
    fee = sum(t["fee"] or 0 for t in lst)
    wins = sum(1 for t in lst if (t["pnl"] or 0) > 0)
    risk0 = lst[0].get("risk")
    slp0 = lst[0].get("sl_pct")
    grand_pnl += pnl; grand_fee += fee; grand_n += n; grand_w += wins
    kind = "HARNESS?" if n >= 10 else "real?"
    print(f"[{kind}] {sname} {sym}: {n} trades {wins}W | pnl={pnl:+.2f} fee={fee:.2f} | risk~{risk0} sl~{slp0}")
    show = lst if n <= 8 else lst[:3] + [None] + lst[-3:]
    for t in show:
        if t is None:
            print(f"    ... ({n-6} more)")
            continue
        print(f"    pnl={t['pnl']:+.2f} fee={t['fee']:.2f} slip={t['slip']:.2f} exit={t['exit']} sl={t['sl_pct']} forced={t['forced']} risk={t['risk']} idx={t['idx']} {ts2str(t['open_ts'])}->{ts2str(t['close_ts'])}")
print(f"\nGRAND (all sessions incl harness): {grand_n} trades {grand_w}W/{grand_n-grand_w}L | pnl={grand_pnl:+.2f} fees={grand_fee:.2f}")
print("DONE")
