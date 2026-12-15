#!/usr/bin/env python3
"""VRC-SCALP post-mortem: aggregate ALL trades across all CSV versions + equity ledger."""
import csv, glob, json, os
from collections import defaultdict

ST = '/home/z/my-project/realdata/state'

def load(fn):
    rows = []
    if not os.path.exists(fn):
        return rows
    with open(fn) as f:
        r = csv.DictReader(f)
        for row in r:
            try:
                row['pnl_usd'] = float(row.get('pnl_usd') or 0)
                row['gross_bps'] = float(row.get('gross_bps') or 0) if row.get('gross_bps') else None
                row['net_bps'] = float(row.get('net_bps') or 0) if row.get('net_bps') else None
                row['mfe_bps'] = float(row.get('mfe_bps') or 0) if row.get('mfe_bps') else None
                row['hold_s'] = float(row.get('hold_s') or 0) if row.get('hold_s') else None
            except (ValueError, TypeError):
                pass
            rows.append(row)
    return rows

print('=' * 70)
print('1) EQUITY LEDGER (per engine, start=10000)')
print('=' * 70)
equities = {}
for f in sorted(glob.glob(f'{ST}/*.json')):
    b = os.path.basename(f)
    if '_weakness' in b or b.startswith('run_'):
        continue
    try:
        d = json.load(open(f))
        eq = d.get('engine', {}).get('equity')
        if eq is not None:
            equities[b.replace('.json', '')] = eq
    except Exception as e:
        print(b, 'ERR', e)
tot_delta = 0
for k, eq in sorted(equities.items()):
    delta = eq - 10000
    tot_delta += delta
    print(f'  {k:28s} equity={eq:10.2f}  delta={delta:+9.2f} ({delta/100:+.3f}%)')
print(f'  {"TOTAL":28s} {"":16s}  delta={tot_delta:+9.2f}')

print()
print('=' * 70)
print('2) ALL TRADE FILES AGGREGATE')
print('=' * 70)
for f in sorted(glob.glob(f'{ST}/*_trades*.csv')):
    b = os.path.basename(f)
    rows = load(f)
    if not rows:
        print(f'  {b:45s} EMPTY')
        continue
    pnls = [r['pnl_usd'] for r in rows]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    byreason = defaultdict(lambda: [0, 0.0])
    for r in rows:
        byreason[r.get('reason', '?')][0] += 1
        byreason[r.get('reason', '?')][1] += r['pnl_usd']
    print(f'  {b:45s} n={len(rows):3d}  sum={sum(pnls):+9.2f}  win={len(wins)}({sum(wins):+.1f})  loss={len(losses)}({sum(losses):+.1f})')
    for reason, (n, s) in sorted(byreason.items(), key=lambda x: x[1][1]):
        print(f'      {reason:24s} n={n:3d}  pnl={s:+9.2f}')

print()
print('=' * 70)
print('3) WEAKNESS FILES')
print('=' * 70)
for f in sorted(glob.glob(f'{ST}/*_weakness.json')):
    b = os.path.basename(f)
    print(f'--- {b}')
    try:
        d = json.load(open(f))
        print(json.dumps(d, indent=1)[:1200])
    except Exception as e:
        print('  ERR', e)

print()
print('=' * 70)
print('4) CURRENT STATE DETAIL: halt/gates/last_decision/runner')
print('=' * 70)
for f in sorted(glob.glob(f'{ST}/*.json')):
    b = os.path.basename(f)
    if '_weakness' in b or b.startswith('run_'):
        continue
    try:
        d = json.load(open(f))
    except Exception:
        continue
    eng = d.get('engine', {})
    print(f'--- {b}')
    print('  halted:', eng.get('halted'), '| halt_reason:', eng.get('halt_reason'),
          '| consec_losses:', eng.get('consecutive_losses'), '| trades_closed:', eng.get('trades_closed'))
    run = d.get('runner', {})
    if run:
        print('  runner:', json.dumps(run)[:300])
    pap = d.get('paper', {})
    print('  paper: fees_paid=', pap.get('fees_paid'), ' n_trades=', pap.get('n_trades'),
          ' n_polls=', pap.get('n_polls'), ' n_quotes=', pap.get('n_quotes'))
    gr = d.get('gate_rejections_last400')
    if gr:
        print('  gate_rejections:', json.dumps(gr)[:400])
    ld = d.get('last_decision')
    if ld:
        print('  last_decision:', json.dumps(ld)[:400])
