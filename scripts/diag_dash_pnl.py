#!/usr/bin/env python3
"""ENNEAD dashboard diagnostics — bug: 'daily PnL = +$49,935.76' (equity leaked into daily PnL)
+ red equity-protection box. Goal: locate day-anchor logic, halt flags, trades, deploy/sync setup."""
import json, subprocess

MY = '/home/z/my-project'

def sh(cmd, t=30):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=t)
        out = r.stdout.strip()
        err = r.stderr.strip()
        return out + (('\n[ERR] ' + err[:250]) if err else '')
    except Exception as e:
        return f'[EXC] {e}'

print('=== TIME ==='); print(sh('date'))
print('=== MY TOP ==='); print(sh(f'ls {MY}'))
print('=== ENNEAD TOP ==='); print(sh(f'ls {MY}/ennead'))
print('=== DASH TOP ==='); print(sh(f'ls {MY}/dashboard 2>/dev/null | head -25'))

print('=== PORTS ===')
for p in (3000, 3011):
    print(f'port {p} ->', sh(f'curl -s -o /dev/null -w "%{{http_code}}" -m 4 http://localhost:{p}/'))

print('=== PROCS ===')
print(sh('ps -eo pid,etime,args | rg -i "node|python|bun" | rg -v "rg -i" | head -14'))

print('=== API /api/state (first 500c) ===')
print(sh('curl -s -m 5 http://localhost:3000/api/state | head -c 500'))

print('=== STATE FILE ===')
try:
    s = json.load(open(f'{MY}/ennead/live/state.json'))
    print('keys:', sorted(s.keys()))
    scal = {k: v for k, v in s.items() if not isinstance(v, (dict, list))}
    print('scalars:', json.dumps(scal, ensure_ascii=False, default=str)[:1400])
    for k, v in s.items():
        if isinstance(v, dict):
            flat = {kk: vv for kk, vv in v.items() if not isinstance(vv, (dict, list))}
            kl = k.lower()
            if any(x in kl for x in ('halt', 'session', 'risk', 'day', 'protect', 'guard',
                                     'maestro', 'anchor', 'equity', 'pnl', 'cool', 'tilt')):
                print(f'[{k}] =', json.dumps(flat, ensure_ascii=False, default=str)[:800])
    tr = None; trloc = ''
    for cand in ('trades', 'trade_history', 'closed_trades'):
        if isinstance(s.get(cand), list):
            tr, trloc = s[cand], cand; break
    if tr is None:
        for k, v in s.items():
            if isinstance(v, dict):
                for kk, vv in v.items():
                    if isinstance(vv, list) and ('trad' in kk or 'history' in kk):
                        tr, trloc = vv, f'{k}.{kk}'; break
            if tr:
                break
    if tr is not None:
        print(f'trades @ {trloc}: n={len(tr)}')
        for t in tr:
            print('  T:', json.dumps(t, ensure_ascii=False, default=str)[:460])
    else:
        print('no trades list found at top level')
except Exception as e:
    print('state error:', repr(e))

print('=== DASH LOG TAIL ==='); print(sh(f'tail -n 15 {MY}/dashboard/prod.log 2>/dev/null'))
print('=== DASH SRC ===')
print(sh(f'ls {MY}/dashboard/app 2>/dev/null | head -15'))
print(sh(f'ls {MY}/dashboard/src 2>/dev/null | head -15'))
print('=== DEPLOY/SYNC SCRIPTS ===')
print(sh(f'ls {MY}/*.sh {MY}/scripts/*.sh 2>/dev/null | head -20'))
