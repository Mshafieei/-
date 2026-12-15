#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract judge/gate/desire blocks from live state + journal discovery + rescale stats."""
import json, time, glob, os, re, subprocess
from collections import Counter

ST = '/home/z/my-project/ennead/live/state.json'
d = json.load(open(ST))
ps = d.get('per_symbol', {})

print('##### 1. ENGINE CMDLINE (which code is live) #####')
print(subprocess.run("pgrep -af 'run_live'", shell=True, capture_output=True, text=True).stdout.strip() or '(not found)')

print()
print('##### 2. AGGREGATE #####')
print(json.dumps(d.get('aggregate'), ensure_ascii=False, default=str)[:900])

for sym in sorted(ps):
    s = ps[sym]
    if not isinstance(s, dict):
        continue
    print()
    print('##### %s #####' % sym)
    for blk, cap in (('fovea', 1700), ('gate', 900), ('desire', 600)):
        v = s.get(blk)
        if v is None:
            continue
        txt = json.dumps(v, ensure_ascii=False, default=str)
        print('  [%s] %s' % (blk, txt[:cap]))
    certs = s.get('certificates')
    if certs is not None:
        print('  [certificates-keys] %s' % str(sorted(certs.keys()) if isinstance(certs, dict) else type(certs))[:300])

print()
print('##### 3. JOURNAL DISCOVERY #####')
for pat in ('/home/z/my-project/ennead/runs/**/*.jsonl',
            '/home/z/my-project/ennead/**/*.jsonl'):
    fs = [f for f in glob.glob(pat, recursive=True) if 'node_modules' not in f]
    print(pat.replace('/home/z/my-project/', ''), '->', len(fs))
    for f in sorted(fs, key=os.path.getmtime, reverse=True)[:4]:
        print('   %s (age %ds)' % (f.replace('/home/z/my-project/', ''), int(time.time() - os.path.getmtime(f))))

print()
print('##### 4. RESCALE / ORIENTATION STATS (engine.log) #####')
log = open('/home/z/my-project/ennead/live/engine.log', errors='replace').read()
lines = log.splitlines()
resc = [l for l in lines if 'rescaled' in l]
ori = [l for l in lines if 'orientation suspect' in l]
cod = [l for l in lines if 'calibration_death' in l or 'cod' in l.lower()]
print('engine.log total lines:', len(lines))
print('rescale lines:', len(resc))
oc = Counter((re.search(r'live:(\w+):', l) or [None, '?'])[1] if re.search(r'live:(\w+):', l) else '?' for l in ori)
print('orientation warnings:', len(ori), dict(oc))
print('cod/calibration_death lines:', len(cod))
for l in cod[-5:]:
    print('   ', l[:220])
i = next((k for k, l in enumerate(lines) if 'rescaled' in l), None)
if i is not None:
    print()
    print('context around FIRST rescale line:')
    for l in lines[max(0, i - 3):i + 3]:
        print('   ', l[:200])
