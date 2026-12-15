#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stack_guardian.py — disk-based self-healing guardian for the ENNEAD stack.

WHY THIS EXISTS (full ops manual: /home/z/my-project/STACK_STATE.md):
  The platform RECYCLES this sandbox every few hours when idle. A recycle
  kills EVERY process (engine, dashboard, VRC watchdog, pusher, this
  guardian...) — only disk files survive. An in-sandbox guardian therefore
  protects only against component deaths BETWEEN recycles; the outer layer
  is the platform cron auto-heal (scripts/stack_keeper.sh + watchdog
  --ensure), which re-arms this guardian on every pass. This script is the
  disk-based inner layer: independent of the bash watchdog (task 2-c) —
  different runtime, looser thresholds — so one broken keeper never leaves
  the stack unguarded.

WHAT IT DOES (daemon mode, default — one check every --interval seconds):
  (a) ennead/live/state.json mtime age < 300s   -> engine healthy (heartbeat)
  (b) http://localhost:3000/  answers (< 500)   -> dashboard healthy
  (c) http://localhost:3011/  answers (< 500)   -> VRC watchdog healthy
  If ANY check fails -> spawn (DETACHED, never waited):
      bash /home/z/my-project/revive_stack.sh all   [append >> /tmp/revive.log]
  Rate limit: at most ONE recovery launch per 300s (persisted in /tmp so a
  restarted guardian still honours it). state.json freshness is re-checked
  immediately before launching so a concurrent revive (orchestrator / keeper
  / watchdog) that already won the race does not get a second one stacked.

SAFETY CONTRACT (non-negotiable — mirrors stack_watchdog.sh / stack_keeper.sh):
  * NEVER kills or signals anything (os.kill(pid, 0) is an existence PROBE
    only — signal 0 cannot kill).
  * NEVER touches ennead/live/state.lock, configs, ledgers or state.json;
    the engine is only ever observed via its state file's mtime.
  * Revive parents that linger in wait4() are the ENGINE'S PARENTS — this
    script never waits on them, never kills them.
  * Single instance: /tmp/guardian.lock (PID + flock, auto-released on death).
  * stdlib only; every loop iteration is exception-guarded — never crashes.

CLI:
  python3 stack_guardian.py               # daemon loop, 60s interval
  python3 stack_guardian.py --once        # single check (heals if unhealthy)
  python3 stack_guardian.py --once --dry  # single check, report-only
  python3 stack_guardian.py --interval 30 # faster loop
Exit codes (--once): 0 = HEALTHY, 1 = DEGRADED/ERROR. Daemon: always 0.
Log: /home/z/my-project/runs/guardian.log — ONE compact line per check:
  <ts> age=<s> p3000=<ok|down> p3011=<ok|down> verdict=<...> action=<...>
"""

import argparse
import fcntl
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

# --------------------------------------------------------------- constants --
BASE           = '/home/z/my-project'
STATE_JSON     = BASE + '/ennead/live/state.json'   # mtime probe ONLY (read)
REVIVE_SH      = BASE + '/revive_stack.sh'
REVIVE_LOG     = '/tmp/revive.log'                  # shared revive sink
LOG_FILE       = BASE + '/runs/guardian.log'
LOCK_FILE      = '/tmp/guardian.lock'
COOLDOWN_FILE  = '/tmp/guardian.last-recover'

DASH_URL = 'http://localhost:3000/'
VRC_URL  = 'http://localhost:3011/'

STATE_STALE_S    = 300   # state.json older than this => engine unhealthy
RECOVER_COOLDOWN = 300   # max one revive launch per this many seconds
HTTP_TIMEOUT_S   = 3
LOG_CAP_BYTES    = 5 * 1024 * 1024   # guardian.log cap (one .1 generation)

# no proxies for localhost probes (an http_proxy env would break the checks)
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

_LOCK_FD = None   # held for the daemon's lifetime; flock dies with the proc


# ----------------------------------------------------------------- helpers --
def now_ts():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def state_age_s():
    """mtime age of ennead/live/state.json in seconds; None if unreadable."""
    try:
        return max(0, int(time.time() - os.path.getmtime(STATE_JSON)))
    except OSError:
        return None


def http_ok(url):
    """True iff url answers with an HTTP status < 500 (even a 404 proves the
    server process is alive; refused/timeout/5xx => down)."""
    try:
        with _OPENER.open(url, timeout=HTTP_TIMEOUT_S) as resp:
            return resp.status < 500
    except urllib.error.HTTPError as err:
        return err.code < 500      # got a real HTTP answer -> server alive
    except Exception:
        return False


def append_log(text):
    """Bounded append (5MB -> one .1). Logging must never crash the guardian."""
    try:
        if os.path.getsize(LOG_FILE) > LOG_CAP_BYTES:
            try:
                os.replace(LOG_FILE, LOG_FILE + '.1')
            except OSError:
                pass
    except OSError:
        pass
    try:
        with open(LOG_FILE, 'a', encoding='utf-8') as fh:
            fh.write(text.rstrip('\n') + '\n')
    except OSError:
        pass


def log_check(age, dash_ok, vrc_ok, verdict, action):
    """The contract: ONE compact line per check."""
    append_log('%s age=%s p3000=%s p3011=%s verdict=%s action=%s' % (
        now_ts(),
        'none' if age is None else '%ds' % age,
        'ok' if dash_ok else 'down',
        'ok' if vrc_ok else 'down',
        verdict, action))


def read_last_recover():
    try:
        with open(COOLDOWN_FILE, 'r') as fh:
            return float(fh.read().strip())
    except (OSError, ValueError):
        return None


def write_last_recover(ts):
    try:
        with open(COOLDOWN_FILE, 'w') as fh:
            fh.write('%.3f\n' % ts)
    except OSError:
        pass


# ---------------------------------------------------------------- recovery --
def launch_revive():
    """Spawn `bash revive_stack.sh all` DETACHED (new session) — never
    waited, never killed; it re-arms watchdog + guardian itself (idempotent,
    always exit 0). Output appends to the shared /tmp/revive.log sink."""
    out = None
    try:
        out = open(REVIVE_LOG, 'ab')
    except OSError:
        out = subprocess.DEVNULL
    try:
        subprocess.Popen(
            ['bash', REVIVE_SH, 'all'],
            stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            cwd=BASE, start_new_session=True)
        return True
    except Exception:
        return False
    finally:
        if out is not None and out is not subprocess.DEVNULL:
            out.close()


def decide_action(engine_stale, dry):
    """Recovery decision for a DEGRADED snapshot. Order:
       1. cooldown        — max one revive launch per RECOVER_COOLDOWN
       2. double-revive guard — re-check state.json mtime NOW; if the engine
          came back between the snapshot and here (a concurrent revive won
          the race) and both HTTP probes pass again, skip stacking a second
          revive (retried naturally on the next cycle if still needed).
       3. dry-run         — report only, no action.
       4. launch          — detached revive; persist cooldown timestamp."""
    now = time.time()
    last = read_last_recover()
    if last is not None and (now - last) < RECOVER_COOLDOWN:
        left = max(0, int(RECOVER_COOLDOWN - (now - last)))
        return 'skip-cooldown(%ds left)' % left
    if engine_stale:
        age = state_age_s()
        if age is not None and age < STATE_STALE_S:
            if http_ok(DASH_URL) and http_ok(VRC_URL):
                return 'skip-recovered-race'
    if dry:
        return 'would-recover'
    if launch_revive():
        write_last_recover(now)
        return 'recover-launched'
    return 'recover-FAILED'


# ------------------------------------------------------------ check cycle ---
def run_cycle(dry):
    """One full health check + (maybe) recovery. Returns a status dict."""
    age = state_age_s()
    engine_ok = age is not None and age < STATE_STALE_S
    dash_ok = http_ok(DASH_URL)
    vrc_ok = http_ok(VRC_URL)
    if engine_ok and dash_ok and vrc_ok:
        verdict, action = 'HEALTHY', 'none'
    else:
        verdict = 'DEGRADED'
        action = decide_action(not engine_ok, dry)
    log_check(age, dash_ok, vrc_ok, verdict, action)
    return {'age': age, 'engine': engine_ok, 'p3000': dash_ok,
            'p3011': vrc_ok, 'verdict': verdict, 'action': action}


def run_cycle_safe(dry):
    """Never-crash wrapper: ANY exception becomes one ERROR line + continue."""
    try:
        return run_cycle(dry)
    except Exception as exc:  # noqa: BLE001 — the guardian must never die
        try:
            log_check(None, False, False, 'ERROR',
                      'continue(%s: %s)' % (type(exc).__name__, exc))
        except Exception:
            pass
        return {'age': None, 'engine': False, 'p3000': False,
                'p3011': False, 'verdict': 'ERROR', 'action': 'continue'}


# ------------------------------------------------------- single instance ----
def _pid_is_live_guardian(pid):
    """True iff pid exists, is not us, and looks like this script.
    os.kill(pid, 0) is an existence PROBE ONLY — signal 0 never kills."""
    if pid <= 0 or pid == os.getpid():
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True   # exists but not probeable — be conservative
    try:
        with open('/proc/%d/cmdline' % pid, 'rb') as fh:
            cmd = fh.read().decode('utf-8', 'replace')
    except OSError:
        return True   # alive but not inspectable — be conservative
    return 'stack_guardian.py' in cmd


def acquire_single_instance():
    """/tmp/guardian.lock holds the daemon PID. If a live guardian already
    runs (per the PID file — including PID-reuse checks via /proc cmdline —
    or a lost race on flock) => False (caller exits 0). On success, writes
    our PID and holds an exclusive flock for the process lifetime (released
    automatically on crash, so a fresh guardian can always take over)."""
    try:
        with open(LOCK_FILE, 'r') as fh:
            old = fh.read().strip()
    except OSError:
        old = ''
    if old.isdigit() and _pid_is_live_guardian(int(old)):
        return False
    try:
        fd = os.open(LOCK_FILE, os.O_RDWR | os.O_CREAT, 0o644)
    except OSError:
        return True   # cannot lock at all => run unlocked (guarding > purity)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return False   # someone raced us and holds the flock — defer
    try:
        os.ftruncate(fd, 0)
        os.write(fd, ('%d\n' % os.getpid()).encode())
    except OSError:
        pass
    global _LOCK_FD
    _LOCK_FD = fd      # keep open for life: flock auto-releases on death
    return True


# ------------------------------------------------------------------- main ---
def parse_args():
    ap = argparse.ArgumentParser(
        description='ENNEAD stack guardian — probes state.json freshness + '
                    ':3000 + :3011 and self-heals via revive_stack.sh '
                    '(spawn-only, NEVER kills).')
    ap.add_argument('--once', action='store_true',
                    help='single health check (heals if unhealthy), then exit')
    ap.add_argument('--dry', action='store_true',
                    help='report what WOULD be done; never launch recovery')
    ap.add_argument('--interval', type=int, default=60, metavar='N',
                    help='daemon loop interval in seconds (default: 60)')
    args = ap.parse_args()
    if args.interval < 1:
        ap.error('--interval must be >= 1 second')
    return args


def main():
    args = parse_args()
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    except OSError:
        pass

    if args.once:
        r = run_cycle_safe(args.dry)
        print('[guardian] %s state_age=%s engine=%s p3000=%s p3011=%s '
              'verdict=%s action=%s'
              % (now_ts(),
                 'none' if r['age'] is None else '%ds' % r['age'],
                 'ok' if r['engine'] else 'down',
                 'ok' if r['p3000'] else 'down',
                 'ok' if r['p3011'] else 'down',
                 r['verdict'], r['action']))
        sys.exit(0 if r['verdict'] == 'HEALTHY' else 1)

    # daemon mode — single instance (a live sibling => exit 0, per contract)
    if not acquire_single_instance():
        print('[guardian] %s another live instance holds %s — exiting 0'
              % (now_ts(), LOCK_FILE))
        sys.exit(0)
    append_log('%s guardian-started pid=%d interval=%ds stale=%ds '
               'cooldown=%ds dry=%s'
               % (now_ts(), os.getpid(), args.interval, STATE_STALE_S,
                  RECOVER_COOLDOWN, args.dry))
    try:
        while True:
            run_cycle_safe(args.dry)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        append_log('%s guardian-stopped (interrupt)' % now_ts())
        sys.exit(0)


if __name__ == '__main__':
    main()
