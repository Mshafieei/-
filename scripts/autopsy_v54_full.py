#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ENNEAD v54-era — FULL TRADE AUTOPSY (read-only)
================================================
Reconstructs and analyzes EVERY real trade of the ENNEAD dry-live engine from the
append-only journals (runs/live/<SYM>/session-*/journal.jsonl), cross-checks against
the golden ledgers (runs/live/<SYM>/trades.jsonl[.arch-v60|.arch-v56]), reconciles
the dashboard epoch numbers (state.json.arch-v60: 7 trades / -$64.24 / fees $38.03)
and quantifies WHY the engine almost never trades (gate funnel from journals).

Strictly READ-ONLY on ennead/** and runs/** — writes nothing, kills nothing.

Usage:  python3 scripts/autopsy_v54_full.py
"""
import json
import glob
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = os.path.join(ROOT, 'runs', 'live')
REAL_SYMS = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'XRPUSDT', 'DOGEUSDT']
WARMUP_BARS = 350          # engine.warmup_bars — idx < 350 == warmup replay
LIVE_MS = 15_000           # warmup replay completes in < ~40s; opened later = live

# ----------------------------------------------------------------------------
def ts2str(ms):
    if ms is None:
        return '?'
    if ms > 1e12:
        ms = ms / 1000.0
    return datetime.fromtimestamp(ms, tz=timezone.utc).strftime('%m-%d %H:%M:%S')

def hour_of(ms):
    if ms is None:
        return None
    if ms > 1e12:
        ms = ms / 1000.0
    return datetime.fromtimestamp(ms, tz=timezone.utc).strftime('%H')

def pct(x, n):
    return f"{100.0 * x / n:.1f}%" if n else "n/a"

def f2(x):
    return f"{x:.2f}" if x is not None else "?"

# ----------------------------------------------------------------------------
# 1) GOLDEN LEDGERS — the engine's own accounting (authoritative trade list)
# ----------------------------------------------------------------------------
ledger = {}   # (symbol, pos_id, session) -> entry
ledger_sessions = set()
for path in sorted(glob.glob(os.path.join(RUNS, '*', 'trades.jsonl*'))):
    if '_quarantine' in path:
        continue
    for line in open(path):
        try:
            t = json.loads(line)
        except Exception:
            continue
        sym = t.get('symbol') or path.split('/')[-2]
        ledger[(sym, t.get('id'), t.get('session'))] = t
        if t.get('session'):
            ledger_sessions.add(t['session'])

# dashboard (arch-v60) epoch boundary = first ledger-trade session stamp
# 'pre'     -> v4.x pre-ledger engine (13bps taker era, before Dec 10 03:09Z)
# 'epoch'   -> dashboard epoch (first ledger session .. v60 archive Dec 11 15:07Z)
# 'post'    -> post-archive engine (engine_silent era, 4bps maker cost)
EPOCH_T0 = min(datetime.strptime(s, '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
               .timestamp() * 1000 for s in ledger_sessions) if ledger_sessions else 0
ARCH_V60_T = 1797001620000   # 2026-12-11 15:07Z — trades.jsonl.arch-v60 rotation

# ----------------------------------------------------------------------------
# 2) JOURNALS — parse every session, collect trades + funnel events
# ----------------------------------------------------------------------------
sessions = []            # session metadata
trades = []              # every gate.opened→gate.closed pair (live + replay)
orphans = []             # gate.opened with no gate.closed in same session (restart-settled)
funnel = defaultdict(Counter)   # era -> counter
stats = defaultdict(lambda: defaultdict(list))  # era -> name -> values
cod_primary = defaultdict(Counter)
alert_pathogens = Counter()
halt_reasons = Counter()
candles_by_session = {}  # (sym, sess) -> {idx: (o,h,l,c)}

def era_of(sess_stamp, ts):
    """'pre' = pre-ledger v4.x era (before Dec 10 03:09Z), 'epoch' = dashboard
    (arch-v60) epoch, 'post' = after the v60 archive (Dec 11 15:07Z)."""
    if ts is None:
        return 'pre'
    if ts < EPOCH_T0:
        return 'pre'
    if ts < ARCH_V60_T:
        return 'epoch'
    return 'post'

files = [f for f in sorted(glob.glob(os.path.join(RUNS, '*', 'session-*', 'journal.jsonl')))
         if '_quarantine' not in f]

# live gate reference values straight from the live config (read-only)
CFG = {}
_cfg_path = os.path.join(ROOT, 'ennead', 'configs', 'live.json')
if os.path.exists(_cfg_path):
    CFG = json.load(open(_cfg_path))
MIN_Z = (CFG.get('fovea', {}).get('vrc', {}) or {}).get('min_z', 0.8)
MIN_EDGE = (CFG.get('fovea', {}).get('vrc', {}) or {}).get('min_edge', 0.06)
THETA_HI = CFG.get('trigger', {}).get('theta_hi', 0.1)
FOCUS_TH = CFG.get('fovea', {}).get('focus_threshold', 0.08)

opens = {}               # (sym, sess) -> {pos_id: open payload}
live_open_era = Counter()
orphans_by_era = Counter()
live_bars_era = Counter()
for path in files:
    parts = path.split(os.sep)
    sym, sess = parts[-3], parts[-2]
    if sym not in REAL_SYMS:
        continue
    started = None
    n_candles_live = 0
    n_candles_replay = 0
    for line in open(path):
        try:
            e = json.loads(line)
        except Exception:
            continue
        topic = e.get('topic')
        p = e.get('payload', {})
        ts = e.get('ts')
        idx = p.get('idx', p.get('entry_idx'))
        if topic == 'maestro.session_start':
            started = p.get('ts')
        elif topic == 'candle':
            cidx = p.get('idx')
            if cidx is not None and cidx >= WARMUP_BARS:
                n_candles_live += 1
            else:
                n_candles_replay += 1
            if (sym, sess) not in candles_by_session:
                candles_by_session[(sym, sess)] = {}
            candles_by_session[(sym, sess)][cidx] = (p.get('open'), p.get('high'),
                                                     p.get('low'), p.get('close'))
        elif topic == 'gate.opened':
            opens.setdefault((sym, sess), {})[p.get('position_id')] = p
            if p.get('entry_idx') is not None and p['entry_idx'] >= WARMUP_BARS:
                live_open_era[era_of(sess, ts)] += 1
        elif topic == 'gate.closed':
            op = opens.get((sym, sess), {}).pop(p.get('id'), None)
            trades.append(dict(symbol=sym, session=sess, started=started, close=p,
                               open=op, closed_ts=p.get('closed_ts', ts)))
        elif topic in ('gate.rejected', 'fovea.shadow', 'fovea.detection',
                       'trigger.proposal', 'assayer.lens', 'maestro.halt',
                       'coroner.cod', 'breath.alarm', 'immune.alert'):
            if topic == 'gate.rejected':
                live = idx is not None and idx >= WARMUP_BARS
                er = era_of(sess, ts)
                funnel[er if live else 'replay']['gate.rejected:' + str(p.get('reason'))] += 1
                if live:
                    funnel[er]['gate.rejected_live'] += 1
            elif topic == 'fovea.shadow':
                live = idx is not None and idx >= WARMUP_BARS
                bucket = era_of(sess, ts) if live else 'replay'
                funnel[bucket]['shadow'] += 1
                funnel[bucket]['shadow:blocked_' + str(p.get('blocked_by'))] += 1
                if live:
                    st = stats[era_of(sess, ts)]
                    st['z'].append(p.get('z'))
                    st['e_move'].append(p.get('e_move_bps'))
                    st['focus_shadow'].append(p.get('focus'))
                    if p.get('blocked_by') == 'cost':
                        st['e_move_cost_blocked'].append(p.get('e_move_bps'))
                    if p.get('blocked_by') == 'z' and p.get('z') is not None:
                        # min_z was 1.5 until the v54/v55 measurement fix (now 0.8)
                        st['z_block_band'].append('<0.8' if p['z'] < 0.8 else
                                                  ('0.8-1.5' if p['z'] < 1.5 else '>=1.5'))
                    if p.get('z') is not None and p.get('z') >= MIN_Z:
                        funnel[bucket]['shadow:z>=min_z'] += 1
            elif topic == 'fovea.detection':
                live = idx is not None and idx >= WARMUP_BARS
                funnel[era_of(sess, ts) if live else 'replay']['detection'] += 1
                if live:
                    stats[era_of(sess, ts)]['focus_det'].append(p.get('focus'))
            elif topic == 'trigger.proposal':
                live = idx is not None and idx >= WARMUP_BARS
                funnel[era_of(sess, ts) if live else 'replay']['proposal'] += 1
                if live:
                    stats[era_of(sess, ts)]['desirability'].append(p.get('desirability'))
            elif topic == 'assayer.lens':
                live = idx is not None and idx >= WARMUP_BARS
                bucket = era_of(sess, ts) if live else 'replay'
                funnel[bucket]['lens:' + str(p.get('verdict'))] += 1
                funnel[bucket]['lens'] += 1
                if live:
                    st = stats[era_of(sess, ts)]
                    st['info_payback'].append(p.get('info_payback_bps'))
                    st['cost_bps'].append(p.get('cost_bps'))
                    st['probes_used'].append(p.get('probes_used'))
                    st['value_mult'].append(p.get('value_multiplier'))
            elif topic == 'maestro.halt':
                halt_reasons[str(p.get('reason'))] += 1
                funnel[era_of(sess, ts)]['halt'] += 1
            elif topic == 'coroner.cod':
                er = era_of(sess, ts)
                syn = bool(p.get('synthetic'))
                cod_primary[er][f"{p.get('primary')}{'_syn' if syn else ''}"] += 1
            elif topic == 'breath.alarm':
                funnel[era_of(sess, ts)]['breath_alarm'] += 1
            elif topic == 'immune.alert':
                alert_pathogens[str(p.get('pathogen'))] += 1
    # leftover opens in this session = orphans (settled on restart, engine.log)
    for pid, op in opens.get((sym, sess), {}).items():
        orphans.append(dict(symbol=sym, session=sess, open=op, started=started))
        if op.get('entry_idx') is not None and op['entry_idx'] >= WARMUP_BARS:
            orphans_by_era[era_of(sess, started)] += 1
    sessions.append(dict(symbol=sym, session=sess, started=started,
                         live_bars=n_candles_live, replay_bars=n_candles_replay,
                         era=era_of(sess, started)))
    live_bars_era[era_of(sess, started)] += n_candles_live

# ----------------------------------------------------------------------------
# 3) TRADE CLASSIFICATION — live vs warmup-replay, ledger vs pre-ledger era
# ----------------------------------------------------------------------------
for t in trades:
    c, o = t['close'], t.get('open') or {}
    t['entry_idx'] = c.get('entry_idx', o.get('entry_idx'))
    t['opened_ts'] = c.get('opened_ts') or o.get('opened_ts') or (t['started'])
    t['is_live'] = (t['entry_idx'] is not None and t['entry_idx'] >= WARMUP_BARS
                    and t['started'] is not None
                    and (c.get('opened_ts') or 0) - t['started'] > LIVE_MS)
    t['in_ledger'] = (t['symbol'], c.get('id'), t['session'].replace('session-', '')) in ledger

live_trades = [t for t in trades if t['is_live']]
replay_trades = [t for t in trades if not t['is_live']]
real = [t for t in live_trades if t['in_ledger']]         # the engine's real accounting
pre_ledger = [t for t in live_trades if not t['in_ledger'] and (t['started'] or 0) < EPOCH_T0]
real.sort(key=lambda t: t['close'].get('closed_ts', 0))

# ----------------------------------------------------------------------------
# 4) PER-TRADE ANATOMY (incl. MFE/MAE from candles, fee bps, bracket geometry)
# ----------------------------------------------------------------------------
def anatomy(t):
    c = t['close']
    o = t.get('open') or {}
    entry, exitp = c.get('entry_price'), c.get('exit_price')
    side = c.get('side')
    qty = c.get('qty')
    pnl, fees = c.get('pnl', 0.0), c.get('fees', 0.0)
    slip = c.get('slippage_cost', 0.0)
    br = c.get('brackets') or {}
    sl, tp = br.get('sl'), br.get('tp')
    risk = abs((entry - sl)) if (entry is not None and sl is not None) else None
    tp_r = (abs(tp - entry) / risk) if risk else None
    dur_s = ((c.get('closed_ts') or 0) - (c.get('opened_ts') or 0)) / 1000.0
    bars = (c.get('exit_detail') or {}).get('bars_held')
    notional = qty * entry if (qty and entry) else None
    fee_rt_bps = (fees / notional * 1e4) if notional else None   # round-trip bps
    # MFE / MAE in R using session candles
    mfe = mae = mfe12 = None
    cs = candles_by_session.get((t['symbol'], t['session']), {})
    if risk and t['entry_idx'] is not None:
        eidx, xidx = t['entry_idx'], c.get('exit_idx')
        favs, advs = [], []
        for i in range(eidx, (xidx or eidx) + 1):
            ohlc = cs.get(i)
            if not ohlc:
                continue
            _, h, l, _ = ohlc
            if side == 'long':
                favs.append((h - entry) / risk); advs.append((entry - l) / risk)
            else:
                favs.append((entry - l) / risk); advs.append((h - entry) / risk)
        if favs:
            mfe, mae = max(favs), max(advs)
        favs12 = favs[:13]   # entry bar + echo.max_hold_bars=12
        if favs12:
            mfe12 = max(favs12)
    return dict(symbol=t['symbol'], session=t['session'], id=c.get('id'), side=side,
                opened=ts2str(c.get('opened_ts')), closed=ts2str(c.get('closed_ts')),
                opened_ts=c.get('opened_ts'), closed_ts=c.get('closed_ts'),
                entry=entry, exitp=exitp, qty=qty, dur_s=dur_s, bars=bars,
                pnl=pnl, fees=fees, slip=slip, gross=pnl + fees,
                pnl_r=c.get('pnl_r'), risk_amt=c.get('risk_amount'),
                reason=c.get('exit_reason'), sl_pct=br.get('sl_pct'),
                tp_pct=br.get('tp_pct'), forced=br.get('forced'), tp_r=tp_r,
                fee_rt_bps=fee_rt_bps, mfe_r=mfe, mae_r=mae, mfe12_r=mfe12,
                notional=notional)

anat = [anatomy(t) for t in real]

# ----------------------------------------------------------------------------
# 5) ENGINE.LOG — restart settlements + per-symbol cash reconciliation
# ----------------------------------------------------------------------------
def parse_engine_log(path):
    blocks, cur = [], None
    if not os.path.exists(path):
        return blocks
    for line in open(path, errors='replace'):
        if 'dry-live starting' in line:
            cur = {'pid': (re.search(r'pid=(\d+)', line) or [None, '?'])[1],
                   'restores': {}, 'settled': []}
            blocks.append(cur)
        elif cur is not None:
            m = re.search(r'\[live:(\w+)\] restored: cash=([\d.\-]+)', line)
            if m:
                cur['restores'][m.group(1)] = float(m.group(2))
            m = re.search(r'\[live:(\w+)\] inherited position settled mark-to-market: '
                          r'(\w+) qty=([\d.]+) entry=([\d.]+) -> ([\d.]+) pnl=([+\-\d.]+)', line)
            if m:
                cur['settled'].append((m.group(1), m.group(2), float(m.group(6))))
    return blocks

log_blocks = parse_engine_log(os.path.join(ROOT, 'ennead', 'live', 'engine.log')) + \
             parse_engine_log(os.path.join(ROOT, 'ennead', 'live', 'engine.log.pre-v51'))
all_settlements = [s for b in log_blocks for s in b['settled']]
# the dashboard-epoch cash vector = the restore block whose sum is minimal & < 50000
epoch_cash = None
for b in log_blocks:
    if b['restores'] and len(b['restores']) == 5:
        s = sum(b['restores'].values())
        if s < 49999:
            epoch_cash = b['restores']
            break

# ----------------------------------------------------------------------------
# 6) DASHBOARD RECONCILIATION (state.json.arch-v60)
# ----------------------------------------------------------------------------
dash = {}
snap = os.path.join(ROOT, 'ennead', 'live', 'state.json.arch-v60')
if os.path.exists(snap):
    dash = json.load(open(snap)).get('aggregate', {})

# ----------------------------------------------------------------------------
# 7) PRINT — executive numbers
# ----------------------------------------------------------------------------
W = 100
def hdr(s):
    print('\n' + '=' * W + '\n' + s + '\n' + '=' * W)

hdr(f"ENNEAD FULL AUTOPSY — {len(files)} journals, {len(sessions)} sessions, "
    f"{len(trades)} closed positions (incl. warmup-replay), {len(orphans)} orphans")

print(f"\nsessions per symbol: " + ', '.join(
    f"{s}:{sum(1 for x in sessions if x['symbol'] == s)}" for s in REAL_SYMS))
dead_warmup = [s for s in sessions if s['live_bars'] == 0]
print(f"sessions that died before/at warmup end (0 live bars): {len(dead_warmup)} "
      f"of {len(sessions)}  ({pct(len(dead_warmup), len(sessions))})")
live_bars_total = sum(s['live_bars'] for s in sessions)
print(f"total live 1m bars processed across fleet: {live_bars_total} "
      f"(~{live_bars_total / 60:.0f} hours of live tape)")

# --- THE REAL TRADES ---------------------------------------------------------
hdr("A) THE ENGINE'S REAL TRADES (golden-ledger era, live bars only)")
tot_pnl = sum(a['pnl'] for a in anat)
tot_fees = sum(a['fees'] for a in anat)
tot_gross = sum(a['gross'] for a in anat)
wins = [a for a in anat if a['pnl'] > 0]
losses = [a for a in anat if a['pnl'] <= 0]
print(f"real trades: {len(anat)}  |  wins {len(wins)}  losses {len(losses)}  "
      f"win-rate {pct(len(wins), len(anat))}")
print(f"net PnL ${tot_pnl:.2f}   fees ${tot_fees:.2f}   gross(price) ${tot_gross:.2f}   "
      f"avg win ${sum(a['pnl'] for a in wins)/max(1,len(wins)):.2f}   "
      f"avg loss ${sum(a['pnl'] for a in losses)/max(1,len(losses)):.2f}")
print(f"avg hold {sum(a['dur_s'] for a in anat)/max(1,len(anat)):.0f}s "
      f"({sum(a['bars'] or 0 for a in anat)/max(1,len(anat)):.1f} bars)")
print(f"\n{'#':<3}{'SYM':<9}{'side':<6}{'opened(UTC)':<15}{'closed(UTC)':<15}"
      f"{'dur':>6}{'entry':>11}{'exit':>11}{'gross$':>8}{'fees$':>7}{'net$':>8}"
      f"{'R':>7}{'feeRTbp':>8}  reason")
for i, a in enumerate(anat, 1):
    print(f"{i:<3}{a['symbol']:<9}{a['side']:<6}{a['opened']:<15}{a['closed']:<15}"
          f"{a['dur_s']:>5.0f}s{a['entry']:>11.4g}{a['exitp']:>11.4g}"
          f"{a['gross']:>8.2f}{a['fees']:>7.2f}{a['pnl']:>8.2f}{a['pnl_r']:>7.2f}"
          f"{a['fee_rt_bps']:>8.1f}  {a['reason']}")

print("\nbracket geometry (breath):")
for i, a in enumerate(anat, 1):
    print(f"  #{i} {a['symbol']:<9} SL {a['sl_pct']}%  TP {a['tp_pct']}%  "
          f"forced={a['forced']}  TP={a['tp_r']:.2f}R  "
          f"MFE(hold)={a['mfe_r'] if a['mfe_r'] is None else round(a['mfe_r'],2)}R  "
          f"MFE(12b)={a['mfe12_r'] if a['mfe12_r'] is None else round(a['mfe12_r'],2)}R  "
          f"MAE={a['mae_r'] if a['mae_r'] is None else round(a['mae_r'],2)}R")

per_sym = defaultdict(lambda: dict(n=0, pnl=0.0, fees=0.0, w=0))
for a in anat:
    d = per_sym[a['symbol']]
    d['n'] += 1; d['pnl'] += a['pnl']; d['fees'] += a['fees']; d['w'] += a['pnl'] > 0
print("\nper-symbol:")
for s, d in per_sym.items():
    print(f"  {s:<9} trades={d['n']}  wins={d['w']}  net=${d['pnl']:.2f}  fees=${d['fees']:.2f}")
print("\nexit reasons:", dict(Counter(a['reason'] for a in anat)))
print("entry hour-of-day (UTC):", dict(Counter(hour_of(a['opened_ts']) for a in anat)))

# --- CONTEXT: pre-ledger era + replay ---------------------------------------
hdr("B) CONTEXT — what is NOT in the dashboard number")
if pre_ledger:
    p_pnl = sum(t['close'].get('pnl', 0) for t in pre_ledger)
    p_fees = sum(t['close'].get('fees', 0) for t in pre_ledger)
    p_w = [t for t in pre_ledger if t['close'].get('pnl', 0) > 0]
    p_l = [t for t in pre_ledger if t['close'].get('pnl', 0) <= 0]
    print(f"pre-ledger live-era trades (v4.x engine, before {ts2str(EPOCH_T0)} UTC): "
          f"{len(pre_ledger)} trades, {len(p_w)}W/{len(p_l)}L, net ${p_pnl:.2f}, "
          f"fees ${p_fees:.2f} ({pct(p_fees, -p_pnl)} of the loss!), "
          f"avg win ${sum(t['close'].get('pnl',0) for t in p_w)/max(1,len(p_w)):.2f}, "
          f"avg loss ${sum(t['close'].get('pnl',0) for t in p_l)/max(1,len(p_l)):.2f}")
    print("   exit reasons: " + str(dict(Counter(t['close'].get('exit_reason')
                                                 for t in pre_ledger))) +
          "  — 13bps taker era, NOT counted by the dashboard epoch (stats were archived)")
print(f"warmup-replay closed positions (boot-time backfill on historical candles, "
      f"opened at idx<350 within seconds of session start): {len(replay_trades)} — "
      f"accounting artifacts, excluded everywhere")
print(f"orphan opens (position open at engine death, settled mark-to-market on next "
      f"boot via engine.log): {len(orphans)}")

# --- DASHBOARD RECONCILIATION ------------------------------------------------
hdr("C) DASHBOARD RECONCILIATION (state.json.arch-v60 epoch)")
if dash:
    d_pnl, d_fees = dash.get('pnl', 0), dash.get('fees_total', 0)
    # the 7 arch-v60 trades = all real trades except the post-archive SOL win
    e7 = [a for a in anat if not (a['session'] == 'session-20261214T060638Z' and a['symbol'] == 'SOLUSDT')]
    e7_pnl = sum(a['pnl'] for a in e7); e7_fees = sum(a['fees'] for a in e7)
    print(f"dashboard epoch: {dash.get('trades')} trades, {dash.get('wins')}W/"
          f"{dash.get('losses')}L, pnl ${d_pnl:.2f}, fees ${d_fees:.2f}, "
          f"equity ${dash.get('equity'):.2f}, open {dash.get('open_positions')}")
    print(f"ledger-verified real trades in that epoch: {len(e7)}  net ${e7_pnl:.2f}  "
          f"fees ${e7_fees:.2f}")
    print(f"restart-settlement tax: pnl ${d_pnl - e7_pnl:.2f}  fees ${d_fees - e7_fees:.2f} "
          f"(orphan positions re-settled mark-to-market on every boot, fees re-charged)")
    print(f"engine.log settlement lines found: {len(all_settlements)}; "
          f"mark-to-market sum ${sum(s[2] for s in all_settlements):.2f}")
    for s in all_settlements[:10]:
        print(f"    {s[0]:<9} {s[1]:<6} pnl={s[2]:+.2f}")
if epoch_cash:
    print(f"\nper-symbol cash at epoch end (engine.log restore): {epoch_cash}")
    print(f"sum = ${sum(epoch_cash.values()):.2f}  (dashboard equity "
          f"${dash.get('equity', 0):.2f})  ->  "
          f"{'MATCH' if abs(sum(epoch_cash.values()) - dash.get('equity', 0)) < 0.01 else 'MISMATCH'}")

# --- FEE AUTOPSY -------------------------------------------------------------
hdr("D) FEE AUTOPSY — fees vs PnL")
for i, a in enumerate(anat, 1):
    frac = (a['fees'] / abs(a['pnl'])) if a['pnl'] < 0 else None
    fr = f"{frac:.1%} of loss" if frac else f"{a['fees']/max(a['gross'],1e-9):.1%} of gross win"
    print(f"  #{i} {a['symbol']:<9} net {a['pnl']:>7.2f}  fees {a['fees']:>5.2f} "
          f"(fee RT {a['fee_rt_bps']:.1f}bps on ${a['notional']:.0f})  -> {fr}")
loss_tot = sum(a['pnl'] for a in losses)
loss_fees = sum(a['fees'] for a in losses)
print(f"\n  6 losers: total loss ${loss_tot:.2f}, of which fees ${loss_fees:.2f} "
      f"({pct(loss_fees, -loss_tot)}); slippage (inside price) "
      f"${sum(a['slip'] for a in anat):.2f}")
print(f"  fee as fraction of 1R risk: {pct(sum(a['fees'] for a in anat), sum(a['risk_amt'] or 0 for a in anat))}")
print(f"  counterfactual (maker 2bps/leg + zero slip, v56 BR2 profile): "
      f"7-trade net would be ${e7_pnl + e7_fees * 0.6 + sum(a['slip'] for a in e7):.2f}")

# --- GATE FUNNEL -------------------------------------------------------------
hdr("E) GATE FUNNEL — why the engine almost never trades (live bars only)")
for er in ('pre', 'epoch', 'post'):
    f = funnel[er]
    if not f:
        continue
    sh = f['shadow']
    print(f"\n  --- era: {er}  (live 1m bars: {live_bars_era[er]}, "
          f"live opens: {live_open_era[er]}, orphans: {orphans_by_era[er]}) ---")
    if sh:
        print(f"  fovea.shadow evaluations: {sh}")
        for k in ('z', 'edge', 'cost', 'ic_dishonest'):
            print(f"      blocked_by {k:<12} {f['shadow:blocked_' + k]:>6}  "
                  f"({pct(f['shadow:blocked_' + k], sh)})")
        print(f"      z >= min_z({MIN_Z}) while shadowed: {f['shadow:z>=min_z']}")
    print(f"  fovea.detection (passed fovea): {f['detection']}")
    print(f"  trigger.proposal (passed Schmidt gate): {f['proposal']}")
    print(f"  gate.rejected (live): {f['gate.rejected_live']}  " +
          '  '.join(f"{k.split(':',1)[1]}={v}" for k, v in sorted(f.items())
                    if k.startswith('gate.rejected:') and v))
    print(f"  maestro.halt: {f['halt']}   breath.alarm(shocks): {f['breath_alarm']}")
    print(f"  assayer.lens: {f['lens']}  verdicts: " +
          ', '.join(f"{k.split(':')[1]}={v}" for k, v in sorted(f.items())
                    if k.startswith('lens:') and k != 'lens'))

for er in ('epoch', 'post'):
    st = stats[er]
    if not st:
        continue
    print(f"\n  --- distributions, era {er} ---")
    zs = sorted(x for x in st['z'] if x is not None)
    em = [x for x in st['e_move'] if x is not None]
    fs = [x for x in st['focus_shadow'] if x is not None]
    ip = [x for x in st['info_payback'] if x is not None]
    cb = Counter(x for x in st['cost_bps'] if x is not None)
    zband = Counter(st.get('z_block_band', []))
    if zband:
        print(f"  z-blocked breakdown (min_z was 1.5 before the v54/v55 fix, 0.8 now): "
              f"z<0.8={zband.get('<0.8',0)}  0.8<=z<1.5={zband.get('0.8-1.5',0)}  "
              f"z>=1.5={zband.get('>=1.5',0)}")
    if zs:
        print(f"  shadow z: n={len(zs)} max={max(zs):.2f} p99={zs[int(len(zs)*0.99)]:.2f} "
              f">={MIN_Z}: {sum(1 for z in zs if z >= MIN_Z)} "
              f"({pct(sum(1 for z in zs if z>=MIN_Z), len(zs))})")
    if em:
        em.sort()
        print(f"  e_move_bps: median={em[len(em)//2]:.2f} p90={em[int(len(em)*0.9)]:.2f} "
              f"max={max(em):.2f}   cost_bps seen: {dict(cb)}")
        for cost in sorted(cb):
            n = sum(1 for x in em if x < cost)
            print(f"      e_move < cost({cost}bps): {n}/{len(em)} ({pct(n, len(em))})")
    emb = sorted(x for x in st.get('e_move_cost_blocked', []) if x is not None)
    if emb:
        print(f"  e_move of COST-BLOCKED shadows (z&edge already passed): "
              f"n={len(emb)} median={emb[len(emb)//2]:.2f} max={max(emb):.2f}bps "
              f"— nearest miss to the toll")
    if fs:
        fs.sort()
        print(f"  shadow focus: median={fs[len(fs)//2]:.3f} p90={fs[int(len(fs)*0.9)]:.3f} "
              f">={FOCUS_TH} (focus_threshold): {sum(1 for x in fs if x >= FOCUS_TH)} "
              f"({pct(sum(1 for x in fs if x >= FOCUS_TH), len(fs))})")
    if ip:
        ips = sorted(ip)
        print(f"  assayer info_payback_bps: n={len(ips)} min={min(ips):.1f} "
              f"median={ips[len(ips)//2]:.1f} max={max(ips):.1f}")
        for cost in sorted(cb):
            n = sum(1 for x in ips if x < cost)
            print(f"      info_payback < cost({cost}bps): {n}/{len(ips)} ({pct(n, len(ips))})")
    if st['probes_used']:
        pz = sum(1 for x in st['probes_used'] if x == 0)
        print(f"  probes_used==0 in {pz}/{len(st['probes_used'])} lens snapshots "
              f"({pct(pz, len(st['probes_used']))})")
    d = sorted(x for x in st['desirability'] if x is not None)
    if d:
        print(f"  trigger desirability (proposals): n={len(d)} median={d[len(d)//2]:.3f} "
              f"max={max(d):.3f} (theta_hi={THETA_HI})")

print(f"\n  coroner CoD primary codes (live+replay mix): " +
      ', '.join(f"{er}:{dict(c)}" for er, c in cod_primary.items() if c))
print(f"  immune.alert pathogens: {dict(alert_pathogens.most_common(8))}")
print(f"  maestro.halt reasons (all-time): {dict(halt_reasons)}")

# --- engine.log health lines --------------------------------------------------
log_txt = ''
for p in ('ennead/live/engine.log', 'ennead/live/engine.log.pre-v51'):
    fp = os.path.join(ROOT, p)
    if os.path.exists(fp):
        log_txt += open(fp, errors='replace').read()
print(f"\n  engine.log signals: orientation_suspect(engine standing aside)="
      f"{log_txt.count('orientation suspect')}  engine_silent_alerts="
      f"{log_txt.count('ALERT engine_silent')}  cadence_pinned_at_floor="
      f"{log_txt.count('cadence pinned')}  scale_rescaled="
      f"{log_txt.count('scale rescaled')}  calibration_death="
      f"{log_txt.count('ALERT calibration_death')}")

# --- A/B cross-check ----------------------------------------------------------
hdr("F) A/B CROSS-CHECK (v54 baseline vs v55 honest brackets, 2000-candle tape)")
for name, path in (('v54 baseline', 'RELEASES/ennead-v55/ab_v54_baseline.json'),
                   ('v55 honest  ', 'RELEASES/ennead-v55/ab_v55.json')):
    fp = os.path.join(ROOT, path)
    if not os.path.exists(fp):
        continue
    d = json.load(open(fp))
    n = w = 0
    net = fees = 0.0
    rs = []
    for sym, arms in d.items():
        b = arms.get('B_v45_scalp') or {}
        n += b.get('trades', 0); w += b.get('wins', 0)
        net += b.get('net', 0); fees += b.get('fees', 0)
        if b.get('avg_r') is not None:
            rs.append(b['avg_r'])
    print(f"  {name}: fleet trades={n} wins={w} net=${net:.2f} fees=${fees:.2f} "
          f"avgR={sum(rs)/len(rs) if rs else 0:.3f}")

print("\nDONE — read-only autopsy complete.")
