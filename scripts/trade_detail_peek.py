#!/usr/bin/env python3
"""trade_detail_peek.py — جزئیات کامل آخرین معاملات + هشدارها (v1.1)

Usage: python3 scripts/trade_detail_peek.py ['session-20261215T*']
فقط-خواندنی. فیلتر بر اساس فیلد topic (نه substring خط — هارت‌بیت‌ها کلید
gate.opened داخل payload دارند و substring آن‌ها را می‌گیرد!).
چاپ: gate.opened/gate.closed/breath.hit کامل + coroner/immune فشرده
+ سرشماری دلایل gate.rejected.
"""
import glob
import json
import sys
from collections import Counter

BASE = '/home/z/my-project'
pat = sys.argv[1] if len(sys.argv) > 1 else 'session-20261215T*'

TARGETS = ('gate.opened', 'gate.closed', 'breath.hit', 'gate.rejected',
           'coroner.alert', 'immune.alert')

details, alerts, rejections = [], [], []
for p in glob.glob(f'{BASE}/runs/live/*/{pat}/journal.jsonl'):
    sym = p.split('/live/')[1].split('/')[0]
    for line in open(p, errors='replace'):
        line = line.strip()
        if not line:
            continue
        try:
            o = json.loads(line)
        except Exception:
            continue
        t = o.get('topic')
        if t not in TARGETS:
            continue
        if t == 'gate.rejected':
            pl = o.get('payload', {}) if isinstance(o.get('payload'), dict) else {}
            key = pl.get('reason') or pl.get('blocker') or pl.get('veto') or '?'
            rejections.append(f"{sym}|{str(key)[:70]}")
        elif t in ('coroner.alert', 'immune.alert'):
            alerts.append((sym, t, o.get('payload', o)))
        else:
            details.append((sym, t, o.get('payload', o)))

print(f"[peek] pattern={pat} -> details={len(details)} alerts={len(alerts)} rejections={len(rejections)}")

print("\n===== TRADE LIFECYCLE (gate.opened / gate.closed / breath.hit) =====")
for sym, t, pl in details:
    print(f"\n--- {sym} {t} ---")
    print(json.dumps(pl, ensure_ascii=False, indent=1)[:1600])

print("\n===== ALERTS (coroner.alert / immune.alert) =====")
for sym, t, pl in alerts:
    print(f"  {sym:9s} {t:14s} {json.dumps(pl, ensure_ascii=False)[:220]}")

print("\n===== gate.rejected reasons =====")
c = Counter(r.split('|', 1)[1] for r in rejections)
for r, n in c.most_common(15):
    print(f"  {n:5d}  {r}")
