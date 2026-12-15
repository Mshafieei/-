#!/usr/bin/env python3
"""Extract all trades from recent live sessions with full context for autopsy."""
import json, glob, os, sys
from datetime import datetime, timezone

CUTOFF = 1796774400  # Dec 9 2026 00:00 UTC (covers ALL 7 real engine trades; panel aggregate = 7 trades 1W/6L)

def ts2str(ms):
    if ms > 1e12:
        ms = ms / 1000.0
    return datetime.fromtimestamp(ms, tz=timezone.utc).strftime('%m-%d %H:%M:%S')

files = []
for f in glob.glob('/home/z/my-project/runs/live/*/session-*/journal.jsonl'):
    if os.path.getmtime(f) >= CUTOFF:
        files.append(f)
files.sort(key=lambda f: os.path.getmtime(f))

trades = []          # closed trades
positions = {}       # symbol -> open position info
events = []          # all interesting events

for f in files:
    sym = f.split('/runs/live/')[1].split('/')[0]
    sess = f.split('/')[-2]
    for line in open(f):
        if '_quarantine' in f or sym.startswith('_'):
            continue  # synthetic validation-harness symbols are not real engine trades
        try:
            e = json.loads(line)
        except Exception:
            continue
        topic = e.get('topic', '?')
        p = e.get('payload', {})
        ts = e.get('ts', 0)
        if topic == 'gate.opened':
            positions[sym] = {'open_ts': ts, 'open': p, 'sess': sess}
        elif topic == 'gate.closed':
            t = {'symbol': sym, 'session': sess, 'close': p, 'open': positions.pop(sym, {}).get('open'), 'open_ts': positions.get(sym, {}).get('open_ts')}
            trades.append(t)
        elif topic in ('gate.rejected', 'trigger.proposal', 'echo.proposal', 'fovea.detection',
                       'coroner.cod', 'breath.alarm', 'breath.hit', 'immune.canary', 'maestro.patch'):
            events.append({'ts': ts, 'topic': topic, 'symbol': sym, 'payload': p})

trades.sort(key=lambda t: t['close'].get('ts', t.get('open_ts') or 0))

print(f"=== {len(trades)} CLOSED TRADES (since Dec10 20:00 UTC) ===")
wins = losses = 0
for i, t in enumerate(trades, 1):
    c, o = t['close'], t.get('open') or {}
    pnl = c.get('pnl', c.get('realized_pnl', 0))
    fee = c.get('fees', c.get('fee', 0))
    side = c.get('side', o.get('side', '?'))
    entry = c.get('entry', o.get('entry'))
    exitp = c.get('exit', c.get('close_price'))
    reason = c.get('reason', c.get('exit_reason', '?'))
    dur = ''
    if t.get('open_ts') and c.get('ts'):
        dur = f"{(c['ts'] - t['open_ts'])/1000:.0f}s"
    w = 'WIN ' if (pnl or 0) > 0 else 'LOSS'
    if (pnl or 0) > 0: wins += 1
    else: losses += 1
    print(f"\n#{i} [{w}] {t['symbol']} {side} | pnl={pnl} fee={fee} | entry={entry} exit={exitp} | reason={reason} | dur={dur}")
    print(f"   open_ts={ts2str(t['open_ts']) if t.get('open_ts') else '?'} close_ts={ts2str(c.get('ts',0))}")
    okeys = {k: o[k] for k in o if k not in ('side','entry')}
    if okeys: print(f"   open_payload: {json.dumps(okeys, default=str)[:400]}")
    ckeys = {k: c[k] for k in c if k not in ('pnl','fees','fee','side','entry','exit','close_price','reason','ts')}
    if ckeys: print(f"   close_payload: {json.dumps(ckeys, default=str)[:500]}")

print(f"\n=== TOTAL: {len(trades)} trades | {wins} wins | {losses} losses | win_rate={wins/max(1,len(trades)):.1%} ===")
print(f"\n=== {len(events)} context events ===")
from collections import Counter
print(Counter(e['topic'] for e in events))

json.dump({'trades': trades, 'events': events}, open('/home/z/my-project/runs/autopsy/v45_trades_raw.json', 'w'), default=str, indent=1)
print("\nSaved raw -> runs/autopsy/v45_trades_raw.json")
