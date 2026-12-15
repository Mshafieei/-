#!/usr/bin/env python3
"""epoch_trade_watch.py — پایش معاملات اپوک جاری + تشخیص تکرار «براکت اجباری» (v1.0)

فقط-خواندنی. سشن‌های فعال در N ساعت اخیر را اسکن می‌کند و چاپ می‌کند:
  [1] لیست سشن‌ها  [2] سرشماری نوع رویدادها  [3] رویدادهای چرخهٔ معامله
  [4] رویدادهای breath/bracket  [5] وتوها  [6] رخدادهای 'forced'
  [7] پروب‌ها  [8] وضعیت FLAT  [VERDICT] تکرار براکت اجباری؟

Usage: python3 scripts/epoch_trade_watch.py [--hours 26] [--max-print 60]
خروجی verdict در runs/epoch_watch.log هم appending می‌شود (رد پایش پیوسته).
"""
import argparse
import glob
import json
import os
import time
from collections import Counter

BASE = '/home/z/my-project'


def ev_type(o):
    for k in ('topic', 'type', 'kind', 'event', 'name'):
        v = o.get(k)
        if isinstance(v, str):
            return v
    return '?'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--hours', type=float, default=26.0,
                    help='scan sessions active within this window (default 26h)')
    ap.add_argument('--max-print', type=int, default=60)
    a = ap.parse_args()

    now = time.time()
    ts = time.strftime('%F %T')
    print(f"[watch] {ts} scanning sessions active <= {a.hours}h")

    paths = []
    for p in glob.glob(f'{BASE}/runs/live/*/session-*/journal.jsonl'):
        if '_quarantine' in p:
            continue
        try:
            m = os.path.getmtime(p)
        except OSError:
            continue
        if now - m <= a.hours * 3600:
            paths.append((m, p))
    paths.sort(reverse=True)

    census = Counter()
    trades = []
    brackets = []
    forced_hits = []
    vetoes = []
    probes = Counter()

    for m, p in paths:
        sym = p.split('/live/')[1].split('/')[0]
        try:
            fh = open(p, errors='replace')
        except OSError:
            continue
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except Exception:
                continue
            t = ev_type(o)
            census[t] += 1
            tl = t.lower()
            blob = line.lower()
            if 'probe' in tl:
                probes[t] += 1
            if any(x in tl for x in ('fill', 'trade', 'exit', 'closed', 'position')):
                trades.append((sym, t, o))
            if 'bracket' in tl or 'breath' in tl:
                brackets.append((sym, t, o))
            payload = o.get('payload') if isinstance(o.get('payload'), dict) else {}
            is_gauge = 'metrics' in payload
            if is_gauge:
                # periodic metric snapshot: only real signals count — the metric
                # KEY 'forced_brackets' is not an event; its VALUE is the signal.
                mtr = payload.get('metrics', {})
                fb, bv = mtr.get('forced_brackets'), mtr.get('breath_vetoes')
                if isinstance(fb, (int, float)) and fb > 0:
                    forced_hits.append((sym, t, line))
                if isinstance(bv, (int, float)) and bv > 0:
                    vetoes.append((sym, t, o))
            else:
                if '"forced": true' in blob or '"forced":true' in blob:
                    forced_hits.append((sym, t, line))
                if 'veto' in tl:
                    vetoes.append((sym, t, o))
        fh.close()

    print(f"\n[1] sessions ({len(paths)}):")
    for m, p in paths:
        print(f"    {time.strftime('%m-%d %H:%M', time.localtime(m))}  {p.split('/live/')[1]}")

    print("\n[2] event census (top 30):")
    for t, c in census.most_common(30):
        print(f"    {c:7d}  {t}")

    print(f"\n[3] trade lifecycle events ({len(trades)}, last {a.max_print}):")
    for sym, t, o in trades[-a.max_print:]:
        print(f"    {sym:9s} {t:26s} {json.dumps(o, ensure_ascii=False)[:220]}")

    print(f"\n[4] breath/bracket events ({len(brackets)}, last {a.max_print}):")
    for sym, t, o in brackets[-a.max_print:]:
        print(f"    {sym:9s} {t:26s} {json.dumps(o, ensure_ascii=False)[:220]}")

    print(f"\n[5] veto events ({len(vetoes)}):")
    vc = Counter((s, t) for s, t, _ in vetoes)
    for (s, t), c in vc.most_common(20):
        print(f"    {c:5d}  {s}  {t}")

    print(f"\n[6] 'forced' occurrences: {len(forced_hits)} (last 15):")
    for sym, t, line in forced_hits[-15:]:
        print(f"    {sym:9s} {t:22s} {line[:200]}")

    print(f"\n[7] probe events: {dict(probes) or 'none'}")

    flat = '?'
    try:
        st = json.load(open(f'{BASE}/ennead/live/state.json'))
        agg = st.get('aggregate', {}) if isinstance(st, dict) else {}
        op = agg.get('open_positions')
        flat = 'FLAT' if not op else f'IN_POSITION({op})'
        print(f"\n[8] state.json: equity={agg.get('equity')} trades={agg.get('trades')} open_positions={op} -> {flat}")
        ps = st.get('per_symbol') or st.get('symbols') or {}
        if isinstance(ps, dict):
            for sym, s in ps.items():
                if not isinstance(s, dict):
                    continue
                pos = None
                for k in ('position', 'open_position', 'open'):
                    if s.get(k):
                        pos = s[k]
                        break
                if pos:
                    print(f"    OPEN {sym}: {json.dumps(pos, ensure_ascii=False)[:340]}")
    except Exception as e:
        print(f"\n[8] state.json read failed: {e}")

    n_forced = len(forced_hits)
    n_trades = len(trades)
    verdict = 'FORCED_BRACKET_REPEAT=YES' if n_forced > 0 else 'FORCED_BRACKET_REPEAT=no'
    action = ("ACTION: فعال‌سازی فیکس breath.min_sl_pct/min_tp_pct (v55) توصیه می‌شود"
              if n_forced > 0 else "ACTION: ادامهٔ پایش؛ فیکس v55 هنوز لازم نیست")
    print(f"\n[VERDICT] trade_events={n_trades} forced_events={n_forced} flat={flat}")
    print(f"[VERDICT] {verdict}")
    print(f"[VERDICT] {action}")

    try:
        with open(f'{BASE}/runs/epoch_watch.log', 'a') as f:
            f.write(f"{ts} trade_events={n_trades} forced={n_forced} flat={flat} {verdict}\n")
    except OSError:
        pass


if __name__ == '__main__':
    main()
