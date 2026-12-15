#!/usr/bin/env python3
"""Compact autopsy of ALL ledger trades — per-trade CoD + cost decomposition.
Mission step: کالبدشکافی ضررها -> دیباگ و تقویت. Output: console + JSON/MD in runs/autopsy/."""
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

MY = Path('/home/z/my-project')
TEH = timezone(timedelta(hours=3, minutes=30))
OUT = MY / 'runs' / 'autopsy'
OUT.mkdir(parents=True, exist_ok=True)

rows = []
for sym in ('BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'XRPUSDT', 'DOGEUSDT'):
    f = MY / 'runs' / 'live' / sym / 'trades.jsonl'
    if not f.exists():
        continue
    for line in f.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line:
            continue
        t = json.loads(line)
        b = t.get('brackets') or {}
        ed = t.get('exit_detail') or {}
        rows.append({
            'sym': sym, 'id': t.get('id'), 'side': t.get('side'),
            'opened': datetime.fromtimestamp((t.get('opened_ts') or 0) / 1000, TEH).strftime('%m-%d %H:%M'),
            'closed': datetime.fromtimestamp((t.get('closed_ts') or 0) / 1000, TEH).strftime('%m-%d %H:%M'),
            'closed_ts': t.get('closed_ts'),
            'reason': t.get('exit_reason'), 'bars': ed.get('bars_held'),
            'pnl': t.get('pnl') or 0.0, 'pnl_r': t.get('pnl_r'),
            'fees': t.get('fees') or 0.0, 'slip': t.get('slippage_cost') or 0.0,
            'cod': t.get('cod') or [], 'sl_pct': b.get('sl_pct'), 'tp_pct': b.get('tp_pct'),
            'forced': b.get('forced'), 'qty': t.get('qty'), 'risk': t.get('risk_amount'),
            'synthetic': bool(t.get('synthetic')), 'seeded': bool(t.get('seeded')),
        })

rows.sort(key=lambda r: r['closed_ts'] or 0)

hdr = f"{'SYM':9}{'side':7}{'closed':12}{'reason':12}{'bars':6}{'pnl$':>8}{'R':>7}{'fees$':>7}{'slip$':>7}  CoD / flags"
print(hdr)
print('-' * len(hdr))
for r in rows:
    flags = []
    if r['forced']:
        flags.append('FORCED-BRACKET')
    if r['seeded']:
        flags.append('seeded')
    if r['synthetic']:
        flags.append('SYNTHETIC')
    cod = ' '.join(f"CoD-{c}" for c in r['cod']) or '—'
    print(f"{r['sym'][:8]:9}{(r['side'] or '?'):7}{r['closed']:12}{(r['reason'] or '?'):12}"
          f"{str(r['bars']):6}{r['pnl']:>8.2f}{(r['pnl_r'] if r['pnl_r'] is not None else 0):>7.2f}"
          f"{r['fees']:>7.2f}{r['slip']:>7.2f}  {cod} {' '.join(flags)}")

tot_pnl = sum(r['pnl'] for r in rows)
tot_fees = sum(r['fees'] for r in rows)
tot_slip = sum(r['slip'] for r in rows)
wins = [r for r in rows if r['pnl'] > 0]
losses = [r for r in rows if r['pnl'] <= 0]
gross = tot_pnl + tot_fees + tot_slip

print('\n=== AGGREGATE ===')
print(f"trades={len(rows)}  W/L={len(wins)}/{len(losses)}  pnl=${tot_pnl:.2f}  "
      f"fees=${tot_fees:.2f}  slip=${tot_slip:.2f}  friction=${tot_fees + tot_slip:.2f} "
      f"({(tot_fees + tot_slip) / abs(tot_pnl) * 100 if tot_pnl else 0:.0f}% of |loss|)")
print(f"gross (pnl+fees+slip) = ${gross:.2f}  -> strategy edge BEFORE costs: "
      f"{'POSITIVE' if gross > 0 else 'NEGATIVE'}")
print(f"avg loss = ${sum(r['pnl'] for r in losses) / len(losses):.2f} | "
      f"avg win = ${sum(r['pnl'] for r in wins) / len(wins) if wins else 0:.2f}")

print('\n=== EXIT REASONS ===')
for reason in sorted({r['reason'] for r in rows}):
    sub = [r for r in rows if r['reason'] == reason]
    print(f"  {reason:22} n={len(sub)}  pnl=${sum(r['pnl'] for r in sub):.2f}  "
          f"avgR={sum(r['pnl_r'] or 0 for r in sub) / len(sub):.2f}  bars={sum(r['bars'] or 0 for r in sub) / len(sub):.1f}")

print('\n=== BRACKET GEOMETRY (the v4.4 legacy) ===')
for r in rows:
    print(f"  {r['sym'][:8]:9} SL={r['sl_pct']}%  TP={r['tp_pct']}%  RR={((r['tp_pct'] or 0) / (r['sl_pct'] or 1)):.2f}  "
          f"{'FORCED' if r['forced'] else 'breath'}")

sl_losses = [r for r in losses if r['reason'] == 'sl']
if sl_losses:
    print(f"\nSL-losses avg R = {sum(r['pnl_r'] or 0 for r in sl_losses) / len(sl_losses):.2f} "
          f"(healthy = -1.0; worse = overshoot/geometry)")

print('\n=== PER SYMBOL ===')
for sym in ('BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'XRPUSDT', 'DOGEUSDT'):
    sub = [r for r in rows if r['sym'] == sym]
    if not sub:
        print(f"  {sym}: no ledger trades (ETH +3.08 realized in persist WITHOUT ledger entry = anomaly, "
              f"likely a restart-settlement synthetic)")
        continue
    print(f"  {sym}: n={len(sub)} pnl=${sum(r['pnl'] for r in sub):.2f} "
          f"fees=${sum(r['fees'] for r in sub):.2f} slip=${sum(r['slip'] for r in sub):.2f}")

(OUT / 'autopsy_20261213.json').write_text(
    json.dumps({'rows': rows, 'totals': {'pnl': tot_pnl, 'fees': tot_fees, 'slip': tot_slip,
                                          'gross': gross, 'wins': len(wins), 'losses': len(losses)}},
               ensure_ascii=False, indent=1), encoding='utf-8')
print(f"\nsaved -> {OUT / 'autopsy_20261213.json'}")
