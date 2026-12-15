#!/usr/bin/env python3
"""AUTOPSY_v192 double-check: counterfactual of the exectest gate changes
(cost_gate_mult 0.1->0.5, min_ev_bps -8->0) on the 13 recorded admissions.

Uses each trade's RECORDED admission odds (p_win_entry, stop_bps, tp_bps,
e_move_entry) and the config's own blended-cost / EV math.  The engine's
oracle correction (p_eff) can only LOWER p_win below the model value, so
this is an UPPER BOUND on what the new gates admit: any trade blocked here
is definitely blocked live; a pass here may still be blocked live.
"""
import csv, sys
sys.path.insert(0, '/home/z/my-project/vrc_scalp')
from vrc_scalp.config import EdgeConfig

CSV = '/home/z/my-project/realdata/state/exectest_BTCUSDT_trades.csv'
rows = list(csv.DictReader(open(CSV)))

old = EdgeConfig(entry_mode='maker', cost_gate_mult=0.1, min_ev_bps=-8.0,
                 taker_fee_bps=5.5, maker_fee_bps=2.0, slippage_bps=1.0)
new = EdgeConfig(entry_mode='maker', cost_gate_mult=0.5, min_ev_bps=0.0,
                 taker_fee_bps=5.5, maker_fee_bps=2.0, slippage_bps=1.0)

def ev(c, p_win, tp, stop):
    """Config-comment EV formula: p_eff*(TP - win_cost) - (1-p)*(S + lose_cost).
    win branch: maker entry + maker TP exit fees; lose branch: maker entry +
    taker stop exit + stop slippage.  Model p_win as p_eff (oracle only
    lowers it further)."""
    win_cost = c.maker_fee_bps + c.maker_fee_bps
    lose_cost = c.maker_fee_bps + c.taker_fee_bps + c.stop_slippage_bps
    return p_win * (tp - win_cost) - (1 - p_win) * (stop + lose_cost)

print(f"{'exit_ts':<20} {'pnl':>8} {'e_move':>7} {'cost05':>7} "
      f"{'EV':>7} {'old':>6} {'new':>6}")
blocked_pnl = kept_pnl = 0.0
for r in rows:
    pnl = float(r['pnl_usd'] or 0)
    p_win = float(r['p_win_entry']) if r.get('p_win_entry') else 0.5
    tp = float(r['tp_bps']) if r.get('tp_bps') else 30.0
    stop = float(r['stop_bps']) if r.get('stop_bps') else 20.0
    emv = float(r['e_move_entry']) if r.get('e_move_entry') else float('nan')
    ev_v = ev(new, p_win, tp, stop)
    pw = p_win if p_win == p_win else 0.5
    base_cost_old = old.expected_round_trip_bps(pw) * old.cost_gate_mult
    base_cost_new = new.expected_round_trip_bps(pw) * new.cost_gate_mult
    cost_ok_old = not (emv == emv) or emv >= base_cost_old
    cost_ok_new = not (emv == emv) or emv >= base_cost_new
    old_pass = cost_ok_old and ev_v >= old.min_ev_bps
    new_pass = cost_ok_new and ev_v >= new.min_ev_bps
    tag = ''
    if old_pass and not new_pass:
        blocked_pnl += pnl
        tag = '  <-- BLOCKED (saved)'
    elif new_pass and pnl < 0:
        kept_pnl += pnl
        tag = '  (loser still admitted — model EV was positive)'
    print(f"{r['exit_ts'][:19]:<20} {pnl:>8.2f} {emv:>7.2f} "
          f"{base_cost_new:>7.2f} {ev_v:>7.2f} "
          f"{'PASS' if old_pass else 'blk':>6} {'PASS' if new_pass else 'blk':>6}{tag}")
print(f"\nTotal recorded PnL of the session : {sum(float(r['pnl_usd'] or 0) for r in rows):+.2f}")
print(f"PnL of trades the NEW gates block : {blocked_pnl:+.2f}")
print(f"PnL of losers still admitted (model-EV positive): {kept_pnl:+.2f}")
