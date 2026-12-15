#!/usr/bin/env python3
"""Win-pattern forensics: what makes WINNING trades different from losers?
Uses ALL closed trades across all live journals (all eras)."""
import json, glob, datetime
from collections import Counter, defaultdict

files = sorted(glob.glob('/home/z/my-project/runs/live/*/session-*/journal.jsonl'))
trades = []
for f in files:
    rest = f.split('/runs/live/')[1]
    sym = rest.split('/')[0]
    for line in open(f):
        try: e = json.loads(line)
        except: continue
        if e.get('topic') != 'gate.closed': continue
        c = e.get('payload', {})
        ts = (c.get('closed_ts') or 0) / 1000
        if ts < 1796500000:  # skip nothing; keep all
            pass
        det = c.get('exit_detail') or {}
        th = c.get('thesis_snapshot') or {}
        trades.append({
            'ts': ts, 'sym': sym, 'pnl': c.get('pnl') or 0, 'r': c.get('pnl_r') or 0,
            'reason': c.get('exit_reason'), 'bars': det.get('bars_held'),
            'support_at_exit': det.get('support_at_exit'),
            'th': th, 'sl_pct': (c.get('brackets') or {}).get('sl_pct'),
            'tp_pct': (c.get('brackets') or {}).get('tp_pct'),
        })

wins = [t for t in trades if t['pnl'] > 0]
losses = [t for t in trades if t['pnl'] <= 0]
print(f"ALL-TIME: {len(trades)} trades | {len(wins)} wins | {len(losses)} losses | WR={len(wins)/max(1,len(trades)):.1%}")

def dist(name, vals):
    vals = [v for v in vals if v is not None]
    if not vals: return f"{name}: n=0"
    vals.sort()
    n = len(vals)
    return f"{name}: n={n} mean={sum(vals)/n:.3f} p25={vals[n//4]:.3f} p50={vals[n//2]:.3f} p75={vals[3*n//4]:.3f} p95={vals[int(n*0.95)]:.3f}"

print("\n=== EXIT REASON x OUTCOME ===")
by_reason = defaultdict(lambda: [0,0,0.0,0.0])  # n, wins, pnl_sum, r_sum
for t in trades:
    b = by_reason[t['reason']]
    b[0] += 1; b[1] += (1 if t['pnl'] > 0 else 0); b[2] += t['pnl']; b[3] += t['r']
for r, (n, w, pnl, rs) in sorted(by_reason.items(), key=lambda x: x[1][2]):
    print(f"  {str(r):16s} n={n:4d} win%={w/n:5.1%} net=${pnl:9.2f} avg_r={rs/n:+.3f}")

print("\n=== HOLD BARS: WINS vs LOSSES ===")
print(dist("WINS bars", [t['bars'] for t in wins]))
print(dist("LOSS bars", [t['bars'] for t in losses]))

print("\n=== THESIS COMPONENTS AT ENTRY: WINS vs LOSSES (0..1) ===")
for comp in ['absorb', 'imb', 'liq', 'mom', 'rev', 'vol']:
    wv = [t['th'].get(comp) for t in wins if t['th']]
    lv = [t['th'].get(comp) for t in losses if t['th']]
    def stat(v):
        v = [x for x in v if x is not None]
        if not v: return "n=0"
        return f"mean={sum(v)/len(v):.3f} p50={sorted(v)[len(v)//2]:.3f}"
    print(f"  {comp:7s} WIN {stat(wv):28s} | LOSS {stat(lv)}")

print("\n=== WINS BY SYMBOL ===")
by_sym = defaultdict(lambda: [0,0,0.0])
for t in trades:
    b = by_sym[t['sym']]
    b[0] += 1; b[1] += (1 if t['pnl'] > 0 else 0); b[2] += t['pnl']
for s, (n, w, pnl) in sorted(by_sym.items(), key=lambda x: x[1][2]):
    print(f"  {s:10s} n={n:4d} win%={w/n:5.1%} net=${pnl:9.2f}")

print("\n=== WIN MECHANICS (how did the 57 wins exit?) ===")
wreason = Counter(t['reason'] for t in wins)
print("  win exit reasons:", dict(wreason))
print("  " + dist("win r", [t['r'] for t in wins]))
big = [t for t in wins if t['r'] >= 0.5]
print(f"  wins with r>=0.5: {len(big)} of {len(wins)}")
for t in sorted(big, key=lambda x: -x['r'])[:8]:
    print(f"    {datetime.datetime.fromtimestamp(t['ts'], tz=datetime.timezone.utc).strftime('%m-%d %H:%M')} {t['sym']:10s} r={t['r']:+.2f} reason={t['reason']} bars={t['bars']} sl%={t['sl_pct']} tp%={t['tp_pct']}")

print("\n=== KEY QUESTION: would tighter TP have converted decay/shock losers? ===")
# trades that went favorable first but exited as loss via decay/shock
stuck = [t for t in losses if t['reason'] in ('thesis_decay', 'shock', 'silence_timeout', 'opposing_focus')]
print(f"  soft-exit losers (decay/shock/silence/opposing): {len(stuck)} | their avg r = {sum(t['r'] for t in stuck)/max(1,len(stuck)):+.3f}")
print(f"  hard SL losers: {sum(1 for t in losses if t['reason']=='sl')} | their avg r = {sum(t['r'] for t in losses if t['reason']=='sl')/max(1,sum(1 for t in losses if t['reason']=='sl')):+.3f}")
