#!/usr/bin/env python3
"""Seed the durable per-symbol trade ledgers (runs/live/<SYM>/trades.jsonl)
from the REAL live journal sessions (>= 2026-12-10, the v4.5 era), excluding
synthetic restart settlements. This rebuilds the trade history that the
2026-12-11 restart cascade partially destroyed (the user's 16-trade run:
12 losses / 4 wins at last sighting; only the 7-trade counter slice survived
in the persist block).

Also prints the recovered W/L summary per symbol.
"""
import json, glob, os, re
from collections import defaultdict

BASE = '/home/z/my-project'
CUT = '20261210T000000Z'  # v4.5 era start (live.json current profile)

def _norm_session(s):
    """v5.1 (S2): the ledger mixes pre-normalisation rows ("session-...",
    written by older Scribe builds) with bare-stamp rows ("20261211T...",
    the seed script's own format and the scribe's format since v5.1).
    Strip a leading "session-" from BOTH sides of the (session, id) dedup
    key so the two writers' rows converge and a re-run never appends a
    trade that is already there. Rows WRITTEN keep their existing format."""
    return s[8:] if isinstance(s, str) and s.startswith('session-') else s

def real_sessions():
    out = []
    for d in glob.glob(f'{BASE}/runs/live/*/session-*'):
        m = re.search(r'runs/live/([A-Z0-9]+)/session-(\d{8}T\d{6}Z)', d)
        if not m:
            continue
        sym, stamp = m.group(1), m.group(2)
        if stamp < CUT:
            continue  # pre-v4.5 replay/demo era — not the live profile
        out.append((sym, stamp, d + '/journal.jsonl'))
    return out

seeded = defaultdict(list)
for sym, stamp, jpath in sorted(real_sessions()):
    if not os.path.exists(jpath):
        continue
    for line in open(jpath, encoding='utf-8'):
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get('topic') != 'gate.closed':
            continue
        p = e.get('payload', {})
        if str(p.get('exit_reason', '')) == 'restart_settlement':
            continue
        rec = dict(p)
        rec['session'] = stamp
        rec['symbol'] = sym
        rec['seeded'] = True
        seeded[sym].append(rec)

total = wins = losses = 0
for sym in sorted(seeded):
    path = f'{BASE}/runs/live/{sym}/trades.jsonl'
    existing = []
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            existing = [json.loads(l) for l in fh if l.strip()]
    have = {(_norm_session(r.get('session')), r.get('id')) for r in existing}
    new = [r for r in seeded[sym]
           if (_norm_session(r.get('session')), r.get('id')) not in have]
    with open(path, 'a', encoding='utf-8') as fh:
        for r in new:
            fh.write(json.dumps(r, sort_keys=True, default=str) + '\n')
    allr = existing + new
    w = sum(1 for r in allr if (r.get('pnl') or 0) > 0)
    l = sum(1 for r in allr if (r.get('pnl') or 0) < 0)
    total += len(allr); wins += w; losses += l
    print(f'{sym:<10} ledger={len(allr):>3} (+{len(new):>2} new)  W={w} L={l}')

print(f'\nTOTAL in durable ledgers: {total} trades | {wins} wins | {losses} losses')
