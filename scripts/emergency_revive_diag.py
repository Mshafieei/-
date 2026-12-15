#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ENNEAD v5 — emergency one-shot: revive + full diagnosis.
Answers: (1) stack alive? (2) why is it not trading?
(3) leftover#1 rescale loop SOL/BTC  (4) leftover#2 BTC calibration death
(5) VRC fleet  (6) dashboard + published-site freshness."""
import subprocess, json, os, time, glob

ROOT = '/home/z/my-project'
EN   = ROOT + '/ennead'
ST   = EN + '/live/state.json'

def sh(cmd, timeout=90):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return ((r.stdout or '') + (r.stderr or '')).strip()
    except subprocess.TimeoutExpired:
        return 'TIMEOUT'
    except Exception as e:
        return 'ERR ' + repr(e)

def first(*vals):
    for v in vals:
        if v is not None:
            return v
    return None

print('##### A. PROCS BEFORE #####')
print(sh("pgrep -af 'run_live|paper_live|next-server|bun' | head -12") or '(none running)')

print()
print('##### B. STATE AGE BEFORE #####')
if os.path.exists(ST):
    print('live/state.json age = %d s' % int(time.time() - os.path.getmtime(ST)))
else:
    print('live/state.json MISSING')

print()
print('##### C. REVIVE (idempotent, up to ~2.5 min) #####')
print(sh('timeout 150 bash ' + ROOT + '/revive_stack.sh all 2>&1 | tail -30', timeout=165) or '(no output)')

time.sleep(3)

print()
print('##### D. HEALTH AFTER #####')
print('watchdog_3011/healthz:', sh('curl -s -m 8 http://127.0.0.1:3011/healthz') or '(no answer)')
TMP = ROOT + '/scripts/tmp_dashstate.json'
code = sh("curl -s -m 12 -o " + TMP + " -w '%{http_code}' http://localhost:3000/api/state")
print('dashboard /api/state HTTP:', code)
try:
    dd = json.load(open(TMP))
    if isinstance(dd, dict):
        print('  engine_status:', dd.get('engine_status'), '| age_secs:', dd.get('age_secs'), '| stale:', dd.get('stale'))
except Exception as e:
    print('  (api parse failed:', str(e)[:60], ')')
if os.path.exists(ST):
    print('live/state.json age after = %d s' % int(time.time() - os.path.getmtime(ST)))
print('engine procs:', (sh("pgrep -cf 'tools.run_live'") or '0'), '| vrc procs:', (sh("pgrep -cf 'paper_live.py'") or '0'))

print()
print('##### E. STATE PER-SYMBOL (focus / theta / cal / assayer) #####')
try:
    d = json.load(open(ST))
    print('top keys:', sorted(d.keys())[:35])
    for k in ('engine_status', 'status', 'session', 'session_id', 'wall', 'ts', 't', 'now',
              'updated_at', 'pnl', 'equity', 'fees', 'fees_paid', 'total_fees', 'trade_count'):
        if k in d:
            print('  %s = %s' % (k, str(d[k])[:80]))
    ps = d.get('per_symbol')
    if isinstance(ps, dict):
        for sym in sorted(ps):
            s = ps[sym]
            if not isinstance(s, dict):
                print('  %s = %s' % (sym, str(s)[:100]))
                continue
            def g(*path):
                cur = s
                for p in path:
                    if not isinstance(cur, dict):
                        return None
                    cur = cur.get(p)
                return cur
            ass = s.get('assayer') if isinstance(s.get('assayer'), dict) else {}
            print('  %-9s focus=%s theta=%s cal_ratio=%s cal_n=%s assayer_mult=%s' % (
                sym,
                first(g('focus'), g('fovea', 'focus')),
                first(g('theta'), g('trigger', 'theta')),
                first(g('cal_ratio'), g('calibration', 'ratio')),
                first(g('cal_n'), g('calibration', 'n')),
                ass.get('value_multiplier')))
            print('             keys: %s' % str(sorted(s.keys()))[:200])
        if isinstance(ps.get('BTCUSDT'), dict):
            print()
            print('  --- BTCUSDT full block (first 1600 chars) ---')
            print(json.dumps(ps['BTCUSDT'], ensure_ascii=False, default=str)[:1600])
    tr = d.get('trades')
    if isinstance(tr, list):
        print()
        print('  n_trades total = %d' % len(tr))
        for x in tr[-3:]:
            if isinstance(x, dict):
                keep = {k: x.get(k) for k in ('t', 'ts', 'time', 'symbol', 'sym', 'side',
                                              'pnl', 'r', 'exit_reason', 'reason', 'fees') if k in x}
                print('   last:', json.dumps(keep, ensure_ascii=False, default=str)[:240])
except Exception as e:
    print('ERR parse state.json:', repr(e))

print()
print('##### F. RECENT JOURNAL EVENTS (newest 2 sessions) #####')
jfs = sorted(glob.glob(EN + '/runs/live/*/session-*/journal.jsonl'), key=os.path.getmtime, reverse=True)
print('journal files:', len(jfs))
for jf in jfs[:2]:
    print('--- %s (age %ds) ---' % (jf.replace(ROOT + '/', ''), int(time.time() - os.path.getmtime(jf))))
    try:
        for ln in open(jf, errors='replace').readlines()[-6:]:
            print('   ', ln.strip()[:240])
    except Exception as e:
        print('    ERR', e)

print()
print('##### G. BREATH/CAL MONITOR (same script cron runs, read-only) #####')
print(sh('python3 ' + ROOT + '/scripts/monitor_breath_cal.py --line', timeout=60) or '(no output)')

print()
print('##### H. ENGINE LOG TAIL (25) #####')
print(sh('tail -n 25 ' + EN + '/live/engine.log') or '(empty)')

print()
print('##### I. LEFTOVER#1 — RESCALE/CLAMP: log + code #####')
print('--- log ---')
print(sh("grep -aiE 'rescale|clamp' " + EN + "/live/engine.log 2>/dev/null | tail -12") or '(no rescale/clamp lines in engine.log)')
print('--- code locations ---')
print(sh("grep -rn 'rescale' " + EN + " --include='*.py' 2>/dev/null | grep -v __pycache__ | cut -c1-200 | head -12") or '(rescale not found in code)')

print()
print('##### J. LEFTOVER#2 — CALIB/JUDGE/IC LINES #####')
print(sh("grep -aiE 'calib|judge|ic_dishonest|orientation' " + EN + "/live/engine.log 2>/dev/null | tail -12") or '(none)')

print()
print('##### K. DASHBOARD LOG TAIL #####')
print(sh('tail -n 12 ' + EN + '/dashboard/prod.log') or '(empty)')

print()
print('##### L. VRC PAPER ENGINES #####')
print(sh("pgrep -af 'paper_live.py' | head -6") or '(none)')
print(sh('for f in ' + ROOT + '/realdata/state/*.json; do b=$(basename "$f"); a=$(( $(date +%s) - $(stat -c %Y "$f") )); echo "$b: ${a}s"; done 2>/dev/null | head -8') or '(no vrc state)')

print()
print('##### M. PUBLISHED SITE / BRIDGE #####')
print('https://zai-ai.site/ ->', (sh("curl -s -m 12 -o /dev/null -w '%{http_code}' https://zai-ai.site/") or '(unreachable)'))
print('dashboard refs:', (sh("grep -rln 'zai-ai.site' " + EN + "/dashboard 2>/dev/null | grep -v node_modules | head -4") or '(none)'))

print()
print('##### END #####')
