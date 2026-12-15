#!/usr/bin/env python3
"""Inspect durable trade ledgers + zcode-site link — design data for a real
'daily PnL (Tehran)' KPI computed from the append-only ledgers."""
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

MY = Path('/home/z/my-project')

print('=== .zcode-site.json (site link) ===')
p = MY / '.zcode-site.json'
print(p.read_text()[:500] if p.exists() else 'MISSING — deploy would create a NEW site!')

print('\n=== ledgers (runs/live/*/trades.jsonl) ===')
TEH = timezone(timedelta(hours=3, minutes=30))
now = datetime.now(TEH)
mid = now.replace(hour=0, minute=0, second=0, microsecond=0)
mid_ms = int(mid.timestamp() * 1000)
print('now Tehran:', now.isoformat(), '| Tehran midnight epoch ms:', mid_ms)

total = {'day_pnl': 0.0, 'day_trades': 0, 'day_fees': 0.0, 'all_entries': 0}
keys_seen = None
for sym in ('BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'XRPUSDT', 'DOGEUSDT'):
    f = MY / 'runs' / 'live' / sym / 'trades.jsonl'
    if not f.exists():
        print(f'{sym}: NO LEDGER')
        continue
    lines = [l for l in f.read_text().splitlines() if l.strip()]
    print(f'{sym}: {len(lines)} entries')
    for l in lines:
        try:
            t = json.loads(l)
        except ValueError:
            continue
        if keys_seen is None and t:
            keys_seen = sorted(t.keys())
            print('  entry keys:', keys_seen)
        ts = t.get('closed_ts') or t.get('ts') or 0
        synthetic = t.get('synthetic') or (t.get('tags') or {}).get('synthetic')
        pnl = t.get('pnl') or 0
        fee = t.get('fee') or t.get('fees') or t.get('fees_total') or 0
        total['all_entries'] += 1
        if ts and ts >= mid_ms and not synthetic:
            total['day_pnl'] += pnl
            total['day_trades'] += 1
            total['day_fees'] += fee
    if lines:
        print('  last:', lines[-1][:300])
print('\nTOTALS (today, non-synthetic):', json.dumps(total, ensure_ascii=False))
