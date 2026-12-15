#!/usr/bin/env python3
"""Autopsy v4.6b — full live trade history directly from gate.closed events.

Each gate.closed payload is self-contained (opened_ts, entry, exit, pnl, fees,
exit_reason, thesis_snapshot, brackets). Dedupe per session. Output:
  - full chronological table + win/loss stats
  - focus window: last 24h
  - writes download/autopsy_v46_trades.json
"""
import json, glob, os, re
from datetime import datetime, timezone
from collections import defaultdict

BASE = '/home/z/my-project'
FILES = sorted(glob.glob(f'{BASE}/runs/live/*/session-*/journal.jsonl')) \
      + sorted(glob.glob(f'{BASE}/runs/live/session-*/journal.jsonl'))

def sess_ts(path):
    m = re.search(r'session-(\d{8}T\d{6}Z)', path)
    return m.group(1) if m else '00000000T000000Z'

trades = {}
for f in FILES:
    st = sess_ts(f)
    sym = '?'
    m = re.search(r'runs/live/([A-Z0-9]+)/', f)
    if m:
        sym = m.group(1)
    try:
        lines = open(f).readlines()
    except Exception:
        continue
    for L in lines:
        try:
            e = json.loads(L)
        except Exception:
            continue
        if e.get('topic') != 'gate.closed':
            continue
        p = e.get('payload', {})
        pid = p.get('id', f"pos-{e.get('seq')}")
        key = (st, sym, pid)
        if key in trades:      # dedupe: keep first close
            continue
        trades[key] = {
            'sess': st, 'sym': sym, 'pid': pid,
            'opened_ts': p.get('opened_ts'), 'closed_ts': p.get('closed_ts', e.get('ts')),
            'side': p.get('side'),
            'entry': p.get('entry_price'), 'exit': p.get('exit_price'),
            'qty': p.get('qty'), 'risk_amount': p.get('risk_amount'),
            'pnl': p.get('pnl', 0.0), 'pnl_r': p.get('pnl_r'),
            'fees': p.get('fees', 0.0), 'slippage': p.get('slippage_cost', 0.0),
            'exit_reason': p.get('exit_reason'),
            'bars_held': (p.get('exit_detail') or {}).get('bars_held'),
            'brackets': p.get('brackets'),
            'thesis': p.get('thesis_snapshot'),
            'cod': p.get('cod', []),
        }

tlist = sorted(trades.values(), key=lambda t: (t['closed_ts'] or 0))
print(f'total closed trades in ALL live journals: {len(tlist)}')

def fmt(ms):
    if not ms: return '?'
    return datetime.fromtimestamp(ms/1000, tz=timezone.utc).strftime('%m-%d %H:%M')

def stats(segment, label):
    if not segment:
        print(f'\n--- {label}: no trades ---')
        return
    wins = [t for t in segment if t['pnl'] > 0]
    losses = [t for t in segment if t['pnl'] < 0]
    net = sum(t['pnl'] for t in segment)
    fees = sum(t['fees'] for t in segment)
    slip = sum(t['slippage'] for t in segment)
    print(f'\n===== {label} =====')
    print(f'trades={len(segment)}  W={len(wins)}  L={len(losses)}  winrate={len(wins)/len(segment)*100:.0f}%')
    print(f'net pnl={net:.2f}  fees={fees:.2f}  slippage={slip:.2f}')
    if wins:  print(f'avg win = {sum(t["pnl"] for t in wins)/len(wins):+.2f}  (sum {sum(t["pnl"] for t in wins):+.2f})')
    if losses: print(f'avg loss= {sum(t["pnl"] for t in losses)/len(losses):+.2f} (sum {sum(t["pnl"] for t in losses):+.2f})')
    # per symbol
    by = defaultdict(list)
    for t in segment: by[t['sym']].append(t)
    for s, ts in sorted(by.items()):
        w = sum(1 for t in ts if t['pnl'] > 0); l = sum(1 for t in ts if t['pnl'] < 0)
        print(f'  {s:<9} n={len(ts):>2} W={w} L={l} net={sum(t["pnl"] for t in ts):+8.2f}')
    # per exit reason
    by = defaultdict(list)
    for t in segment: by[str(t['exit_reason'])].append(t)
    print('  exit reasons:')
    for r, ts in sorted(by.items(), key=lambda kv: -len(kv[1])):
        w = sum(1 for t in ts if t['pnl'] > 0); l = sum(1 for t in ts if t['pnl'] < 0)
        print(f'    {r:<24} n={len(ts):>2} W={w} L={l} net={sum(t["pnl"] for t in ts):+8.2f}')
    # per side
    by = defaultdict(list)
    for t in segment: by[str(t['side'])].append(t)
    print('  sides:')
    for r, ts in sorted(by.items()):
        w = sum(1 for t in ts if t['pnl'] > 0); l = sum(1 for t in ts if t['pnl'] < 0)
        print(f'    {r:<6} n={len(ts):>2} W={w} L={l} net={sum(t["pnl"] for t in ts):+8.2f}')
    # R distribution
    print('  table:')
    for i, t in enumerate(segment):
        print(f"  {i+1:>2} {fmt(t['opened_ts'])} {t['sym']:<9} {str(t['side']):<5} "
              f"entry={t['entry']:.4g} exit={t['exit']:.4g} pnl={t['pnl']:+7.2f} r={t['pnl_r']:+.2f} "
              f"held={str(t['bars_held']):>3}bars {str(t['exit_reason'])}")

# ---- ALL ----
stats(tlist, 'ALL-TIME (all live journals)')
# ---- focus: last 26h ----
now = max((t['closed_ts'] or 0) for t in tlist) if tlist else 0
recent = [t for t in tlist if (t['closed_ts'] or 0) >= now - 26*3600*1000]
stats(recent, 'LAST 26 HOURS (the 9h run + margin)')

with open(f'{BASE}/download/autopsy_v46_trades.json', 'w') as fh:
    json.dump({'generated': datetime.now(timezone.utc).isoformat(),
               'count': len(tlist), 'trades': tlist}, fh, indent=1, default=str)
print('\nwritten -> download/autopsy_v46_trades.json')
