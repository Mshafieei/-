#!/usr/bin/env python3
"""diag_current_session.py — علت‌شناسی سکوت صادقانه‌ی موتور v5.1 در نشست جاری."""
import json, collections

BASE = '/home/z/my-project'
CUR = '20261211T233358Z'
SYMS = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'XRPUSDT', 'DOGEUSDT']

d = json.load(open(f'{BASE}/ennead/live/state.json'))
ps = d.get('per_symbol', {})
b = ps.get('BTCUSDT', {})
print('== BTCUSDT (scalar fields) ==')
for k, v in sorted(b.items()):
    if isinstance(v, (int, float, str, bool)):
        print(f'  {k} = {v}')
print('  nested:', [k for k in b if isinstance(b[k], dict)])
for path in ['maestro', 'trigger', 'fovea', 'assayer', 'positions', 'gatekeeper']:
    v = b.get(path)
    if isinstance(v, dict):
        sel = {k: x for k, x in v.items() if isinstance(x, (int, float, str, bool))}
        print(f'  [{path}]', json.dumps(sel, ensure_ascii=False)[:500])

c = collections.Counter()
last = []
for line in open(f'{BASE}/runs/live/BTCUSDT/session-{CUR}/journal.jsonl'):
    try:
        j = json.loads(line)
    except Exception:
        continue
    if j.get('topic') == 'coroner.cod':
        p = j.get('payload') or {}
        code = p.get('code') or (p.get('cert') or {}).get('code') or p.get('cod')
        c[str(code)] += 1
        if len(last) < 2:
            last.append(json.dumps(p, ensure_ascii=False)[:350])
print('== coroner.cod codes (BTC, current) ==', dict(c))
for x in last:
    print('  sample:', x)

for sym in SYMS:
    try:
        f = open(f'{BASE}/runs/live/{sym}/session-{CUR}/journal.jsonl')
    except FileNotFoundError:
        continue
    for line in f:
        try:
            j = json.loads(line)
        except Exception:
            continue
        if j.get('topic') == 'immune.alert':
            print(f'== immune.alert [{sym}] ==', json.dumps(j.get('payload'), ensure_ascii=False)[:350])

cnt = 0
for line in open(f'{BASE}/runs/live/BTCUSDT/session-{CUR}/journal.jsonl'):
    try:
        j = json.loads(line)
    except Exception:
        continue
    if j.get('topic') == 'assayer.lens':
        print('== assayer.lens sample ==', json.dumps(j.get('payload'), ensure_ascii=False)[:450])
        cnt += 1
        if cnt >= 2:
            break
