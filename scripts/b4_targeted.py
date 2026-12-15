#!/usr/bin/env python3
"""B4 targeted verification (ENNEAD v5.1) — deterministic unit-level tests
for everything the replay smoke could not exercise:

  A. BREATH / BracketLearner
     A1 cold shock multiplier == config; heartbeat keys seeded
     A2 per-bar gauge refresh (shock_mult_eff == config after first bar)
     A3 escalation: repeated favourable-candle shock exits raise the
        effective multiplier 3.0 -> 3.5 -> ... -> 5.0 (cap), never beyond
     A4 adverse-only exits never lower it below the 3.0 floor
     A5 full shock-exit path through the bus: giant ADVERSE candle ->
        breath.alarm published AND learner observes (n=1, was_favorable=False);
        giant FAVOURABLE candle -> ratchet (no alarm), learner NOT fed
     A6 percentile feed: 100 bracket cuts -> adverse_p88_ewma warmed

  B. GATEKEEPER / RiskSizer + assayer lens
     B1 cold: value_mult 1.0, seeded metrics
     B2 lens freshness: fresh lens applied; >60 bars stale -> 1.0;
        malformed lens ignored
     B3 cold sizing: risk_amount == cash x 0.1% EXACTLY (pre-v5.1 formula)
     B4 gate.closed outcome -> sizer label (+1/-1/0 by |pnl_r|<0.05)
     B5 warmed sizer x lens: risk = cash x 0.1% x 0.95 x 1.2
     B6 lens clamp [0.30, 1.35] inside effective_risk_pct
     B7 vetoes + two-key rule untouched (cost_dominant_bracket,
        missing_brackets rejections still fire)

  C. frozen A/B cold-equivalence vs the v5.0 baseline bots
     (current tree snapshot vs same snapshot with breath.py/gatekeeper.py
     swapped to RELEASES/ennead-v5.0; lens pinned warming; identical
     trades/metrics expected while everything is cold)
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List

BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE))

from ennead.bots.breath import BreathBot
from ennead.bots.gatekeeper import GatekeeperBot
from ennead.core.config import Config
from ennead.core.events import TOPICS, Bus
from ennead.core.types import Candle
from ennead.data.account import PaperAccount

LIVE = json.loads((BASE / "ennead" / "configs" / "live.json").read_text())

FAILURES: List[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(name)


def live_cfg(**over: Any) -> Config:
    cfg = json.loads(json.dumps(LIVE))
    cfg["engine"]["warmup_bars"] = 0  # unit tests open at once
    for k, v in over.items():
        cfg[k] = v
    return Config(cfg)


def candle(i: int, o: float, h: float, l: float, c: float) -> Candle:
    return Candle(idx=i, ts=1_700_000_000_000 + i * 60_000,
                  open=o, high=h, low=l, close=c, volume=1000.0,
                  taker_buy=500.0, trades=10)


def calm(i: int, px: float = 100.0) -> Candle:
    return candle(i, px, px + 0.01, px - 0.01, px)


# ----------------------------------------------------------------- A: BREATH
print("=== A: BREATH / BracketLearner ===")
bus = Bus()
bot = BreathBot(bus, live_cfg())
learner = bot._bracket_learner
check("A1 learner instantiated", learner is not None)
check("A1 cold _shock_mult_eff(3.0) == 3.0", bot._shock_mult_eff(3.0) == 3.0)
m = bot.metrics()
check("A1 metrics seeded: bracket_learner + shock_mult_eff",
      "bracket_learner" in m and "shock_mult_eff" in m,
      f"bracket_learner={m.get('bracket_learner')} shock_mult_eff={m.get('shock_mult_eff')}")

bot._ingest(calm(0))
check("A2 per-bar gauge: shock_mult_eff == 3.0 after first bar",
      bot.metrics()["shock_mult_eff"] == 3.0, str(bot.metrics()["shock_mult_eff"]))

# A3 escalation — repeated favourable-candle shock exits
seq = []
for _ in range(12):
    learner.observe_shock_exit(True)
    seq.append(bot._shock_mult_eff(3.0))
check("A3 escalation 3.0 -> 3.5 after 6 favourable exits", seq[5] == 3.5, str(seq[:6]))
check("A3 escalation reaches the 5.0 cap and never beyond",
      seq[8] == 5.0 and max(seq) == 5.0, str(seq))

# A4 adverse-only exits keep the floor
bot4 = BreathBot(Bus(), live_cfg())
for _ in range(10):
    bot4._bracket_learner.observe_shock_exit(False)
check("A4 adverse-only exits: multiplier pinned at the 3.0 floor",
      bot4._shock_mult_eff(3.0) == 3.0, str(bot4._shock_mult_eff(3.0)))

# A5 full shock-exit path through the bus
def shock_run(side: str, giant: Candle) -> Dict[str, Any]:
    b = BreathBot(Bus(), live_cfg())
    for i in range(20):
        b.bus.publish(TOPICS.CANDLE, calm(i))
    b.bus.publish(TOPICS.GATE_OPENED, {
        "position_id": "pos-000020", "side": side, "entry_idx": 20,
        "entry_ref": 100.0, "qty": 10.0,
    })
    b.bus.publish(TOPICS.CANDLE, calm(20))
    b.bus.publish(TOPICS.CANDLE, giant)
    alarms = [r[3] for r in b.bus.history(TOPICS.BREATH_ALARM)]
    return {
        "bot": b,
        "alarms": alarms,
        "learner_n": b._bracket_learner._shock_on_favorable.n,
        "favorable_shocks": int(b.metrics().get("favorable_shocks", 0)),
        "shocks": int(b.metrics().get("shocks", 0)),
    }

# LONG, giant ADVERSE candle (close < open), low stays above SL, high below TP
adv = shock_run("long", candle(21, 100.0, 100.40, 99.75, 99.90))
check("A5 adverse shock: breath.alarm published", len(adv["alarms"]) == 1,
      json.dumps(adv["alarms"]))
check("A5 adverse shock: learner observed it (n=1)",
      adv["learner_n"] == 1, f"n={adv['learner_n']}")
check("A5 adverse shock: recorded as NOT favourable (winner-scratching=False)",
      adv["bot"]._bracket_learner._shock_on_favorable._v == 0.0,
      f"_v={adv['bot']._bracket_learner._shock_on_favorable._v}")
# LONG, giant FAVOURABLE candle (close > open) -> ratchet, no exit, no feed
fav = shock_run("long", candle(21, 100.0, 100.45, 99.80, 100.20))
check("A5 favourable shock: NO alarm (ratcheted instead)",
      len(fav["alarms"]) == 0 and fav["favorable_shocks"] == 1,
      f"alarms={len(fav['alarms'])} favorable_shocks={fav['favorable_shocks']}")
check("A5 favourable shock: learner NOT fed (exit-only feed, by design)",
      fav["learner_n"] == 0, f"n={fav['learner_n']}")

# A6 percentile feed warms the EWMA (BR1 visibility)
bot6 = BreathBot(Bus(), live_cfg())
for i in range(20):
    bot6._store_candle(calm(i))
for k in range(100):
    bot6._compute_brackets("long", 100.0, 19, f"pos-{k:06d}")
st = bot6._bracket_learner.state()
check("A6 100 bracket cuts -> adverse_p88_ewma warmed",
      st["adverse_p88_ewma"] is not None and st["favorable_p80_ewma"] is not None,
      json.dumps(st))

# ------------------------------------------------------------ B: GATEKEEPER
print("\n=== B: GATEKEEPER / RiskSizer + assayer lens ===")
gbus = Bus()
gcfg = live_cfg()
acct = PaperAccount(gcfg)
gk = GatekeeperBot(gbus, gcfg, acct)
check("B1 sizer instantiated", gk._risk_sizer is not None)
check("B1 cold value mult == 1.0", gk._effective_value_mult() == 1.0)
gm = gk.metrics()
check("B1 metrics seeded: risk_multiplier + value_mult_applied",
      "risk_multiplier" in gm and gm.get("value_mult_applied") == 1.0,
      f"risk_multiplier={gm.get('risk_multiplier')} value_mult_applied={gm.get('value_mult_applied')}")

# B2 lens freshness / staleness / malformed
gbus.publish(TOPICS.CANDLE, calm(10))
gbus.publish(TOPICS.ASSAYER_LENS, {"idx": 10, "value_multiplier": 1.2})
check("B2 fresh lens applied (1.2)", gk._effective_value_mult() == 1.2,
      str(gk._effective_value_mult()))
gbus.publish(TOPICS.CANDLE, calm(71))
check("B2 lens stale after >60 bars -> 1.0", gk._effective_value_mult() == 1.0,
      str(gk._effective_value_mult()))
gbus.publish(TOPICS.ASSAYER_LENS, {"idx": 71, "value_multiplier": 0.8})
check("B2 fresh lens again (0.8)", gk._effective_value_mult() == 0.8,
      str(gk._effective_value_mult()))
gbus.publish(TOPICS.ASSAYER_LENS, {"idx": 72, "value_multiplier": "junk"})
check("B2 malformed lens ignored (0.8 stands)", gk._effective_value_mult() == 0.8,
      str(gk._effective_value_mult()))
gbus.publish(TOPICS.ASSAYER_LENS, {"idx": 72, "value_multiplier": 1.0})  # back to neutral


def try_open(idx: int, sl_pct: float = 0.6) -> Dict[str, Any]:
    """Candle + brackets + proposal for pos-{idx}; returns the gate answer."""
    gbus.publish(TOPICS.CANDLE, calm(idx))
    if sl_pct > 0.0:
        gbus.publish(TOPICS.BREATH_BRACKETS, {
            "position_id": f"pos-{idx:06d}", "side": "long", "entry": 100.0,
            "sl": 100.0 * (1 - sl_pct / 100.0), "tp": 100.0 * (1 + 0.6 / 100.0),
            "sl_pct": sl_pct, "tp_pct": 0.6, "forced": False,
        })
    gbus.publish(TOPICS.TRIGGER_PROPOSAL, {"idx": idx, "side": "long"})
    opened = [r[3] for r in gbus.history(TOPICS.GATE_OPENED) if r[3].get("position_id") == f"pos-{idx:06d}"]
    rejected = [r[3] for r in gbus.history(TOPICS.GATE_REJECTED)
                if r[3].get("detail", {}).get("position_id") == f"pos-{idx:06d}"]
    return {"opened": opened[0] if opened else None,
            "rejected": rejected[0] if rejected else None}


# B3 cold sizing — exactly the pre-v5.1 formula
r = try_open(100)
check("B3 cold open accepted (two-key rule)", r["opened"] is not None,
      json.dumps(r["rejected"]))
if r["opened"]:
    expected = 10000.0 * gcfg.get("gatekeeper.risk_per_trade_pct") / 100.0
    check("B3 cold risk_amount == equity x 0.1% EXACTLY",
          abs(r["opened"]["risk_amount"] - expected) < 1e-9,
          f"risk_amount={r['opened']['risk_amount']:.6f} expected={expected:.6f}")
    check("B3 value_mult_applied metric == 1.0", gk.metrics()["value_mult_applied"] == 1.0,
          str(gk.metrics()["value_mult_applied"]))

# B4 outcome label feed via a real close path (breath.hit)
gbus.publish(TOPICS.BREATH_HIT, {"idx": 101, "position_id": "pos-000100",
                                 "price": 100.0 * (1 - 0.006), "kind": "sl"})
closed = [r[3] for r in gbus.history(TOPICS.GATE_CLOSED)]
check("B4 gate.closed published", len(closed) == 1, f"closes={len(closed)}")
sz = gk._risk_sizer.state()
check("B4 sizer observed the loss label (labels=1, multiplier still cold 1.0)",
      sz["labels"] == 1 and sz["multiplier"] == 1.0, json.dumps(sz))
check("B4 risk_multiplier heartbeat metric updated",
      gk.metrics()["risk_multiplier"]["labels"] == 1, json.dumps(gk.metrics()["risk_multiplier"]))
pnl_r1 = float(closed[0].get("pnl_r") or 0.0)
check("B4 the close was a real loss (label -1, |pnl_r| >= 0.05)",
      pnl_r1 <= -0.05, f"pnl_r={pnl_r1:.4f}")

# B5 warmed sizer x fresh lens — 9 more loss labels -> multiplier 0.95
for _ in range(9):
    gk._risk_sizer.observe(-1)
check("B5 sizer warmed to 0.95 after 10 loss labels",
      gk._risk_sizer.multiplier() == 0.95, str(gk._risk_sizer.multiplier()))
gbus.publish(TOPICS.ASSAYER_LENS, {"idx": 110, "value_multiplier": 1.2})
r5 = try_open(110)
check("B5 second open accepted (past the 8-bar loss cooldown)", r5["opened"] is not None,
      json.dumps(r5["rejected"]))
if r5["opened"]:
    cash2 = acct.cash  # cash after close #1
    expected5 = cash2 * (0.1 * 0.95 * 1.2) / 100.0
    check("B5 risk_amount == cash x 0.1% x sizer 0.95 x lens 1.2",
          abs(r5["opened"]["risk_amount"] - expected5) < 1e-9,
          f"risk={r5['opened']['risk_amount']:.6f} expected={expected5:.6f} cash={cash2:.4f}")
    check("B5 value_mult_applied metric == 1.2",
          gk.metrics()["value_mult_applied"] == 1.2, str(gk.metrics()["value_mult_applied"]))

# B6 lens clamps inside effective_risk_pct
check("B6 lens clamp hi: vm 2.0 -> x1.35",
      abs(gk._risk_sizer.effective_risk_pct(0.1, 2.0) - 0.1 * 0.95 * 1.35) < 1e-12,
      str(gk._risk_sizer.effective_risk_pct(0.1, 2.0)))
check("B6 lens clamp lo: vm 0.1 -> x0.30",
      abs(gk._risk_sizer.effective_risk_pct(0.1, 0.1) - 0.1 * 0.95 * 0.30) < 1e-12,
      str(gk._risk_sizer.effective_risk_pct(0.1, 0.1)))

# B7 vetoes + two-key rule untouched (close pos-000110 first: the reject
# ladder answers "position_open" before any other reason while a position
# is live)
gbus.publish(TOPICS.BREATH_HIT, {"idx": 111, "position_id": "pos-000110",
                                 "price": 100.0 * (1 + 0.006), "kind": "tp"})
r7 = try_open(130, sl_pct=0.2)  # cost share 0.13/0.2 = 65% > 35% -> veto
check("B7 cost_dominant_bracket veto still fires",
      r7["opened"] is None and r7["rejected"] is not None
      and r7["rejected"]["reason"] == "cost_dominant_bracket",
      json.dumps(r7["rejected"]))
gbus.publish(TOPICS.CANDLE, calm(140))
gbus.publish(TOPICS.TRIGGER_PROPOSAL, {"idx": 140, "side": "long"})  # no brackets
rej = [r[3] for r in gbus.history(TOPICS.GATE_REJECTED)
       if r[3].get("detail", {}).get("position_id") == "pos-000140"]
check("B7 two-key rule: proposal without brackets -> missing_brackets",
      rej and rej[-1]["reason"] == "missing_brackets", json.dumps(rej[-1] if rej else None))

# --------------------------------------------- C: frozen A/B vs v5.0 bots
print("\n=== C: frozen A/B cold-equivalence vs v5.0 baseline bots ===")
SNAP = Path("/tmp/b4_ab")
if SNAP.exists():
    shutil.rmtree(SNAP)
SNAP.mkdir(parents=True)
shutil.copytree(BASE / "ennead", SNAP / "ennead_cur",
                ignore=shutil.ignore_patterns("__pycache__", "RELEASES", "live", "runs"))
shutil.copytree(BASE / "ennead", SNAP / "ennead_v50",
                ignore=shutil.ignore_patterns("__pycache__", "RELEASES", "live", "runs"))
# the ONLY difference: breath.py + gatekeeper.py swapped to the v5.0 release
shutil.copy(BASE / "ennead/RELEASES/ennead-v5.0/bots/breath.py",
            SNAP / "ennead_v50/bots/breath.py")
shutil.copy(BASE / "ennead/RELEASES/ennead-v5.0/bots/gatekeeper.py",
            SNAP / "ennead_v50/bots/gatekeeper.py")
sys.path.insert(0, str(SNAP))

import ennead_cur.engine as cur_eng
import ennead_v50.engine as base_eng

rows = [json.loads(x) for x in
        (BASE / "scripts/v43-validation-data/SOLUSDT_1m.jsonl").read_text().splitlines()
        if x.strip()]
rows = rows[-1999:]
candles = [Candle(idx=i, ts=int(r["ts"]), open=float(r["open"]), high=float(r["high"]),
                  low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]),
                  taker_buy=float(r.get("taker_buy", 0.0)), trades=int(r.get("trades", 0)))
           for i, r in enumerate(rows)]


def ab_run(engine_mod, tag: str) -> Dict[str, Any]:
    cfg = json.loads(json.dumps(LIVE))
    cfg["assayer"]["min_samples"] = 10 ** 9  # pin the lens warming (vm=1.0)
    # Pin value_multiplier to EXACTLY 1.0: zero the three loop weights and
    # disable the probe lift (the level/slope loops nudge vm by ~0.0003 even
    # while "warming", which would legitimately diverge GK1 sizing).
    cfg["assayer"]["mult_w_level"] = 0.0
    cfg["assayer"]["mult_w_slope"] = 0.0
    cfg["assayer"]["mult_w_trade"] = 0.0
    cfg["assayer"]["probe"]["enabled"] = False
    cfg["trigger"]["theta_hi"] = 0.10        # let a NEUTRAL lens still fire
    cfg["maestro"]["cadence"]["enabled"] = False  # no theta fights in the A/B
    # Relax FOVEA's quality gates EQUALLY in both arms so the frozen snapshot
    # actually produces detections/trades on this window (the parallel v5.1
    # fovea work starves it otherwise). The A/B isolates breath+gatekeeper:
    # every other file (and all config) is identical between the arms.
    cfg["fovea"]["focus_threshold"] = 0.05
    cfg["fovea"]["vrc"]["min_z"] = 0.0
    cfg["fovea"]["vrc"]["min_edge"] = 0.0
    cfg["fovea"]["vrc"]["ic_block_ratio"] = 0.0
    cfg["fovea"]["vrc"]["cost_gate_mult"] = 0.1
    cfg["scribe"]["journal_dir"] = f"/tmp/b4_runs/ab_{tag}"
    config = Config(cfg)

    def feed():
        yield from candles

    eng = engine_mod.EnneadEngine(config, feed(), log_tag=f"ab:{tag}")
    report = eng.run()
    trades = [{k: t.get(k) for k in
               ("id", "side", "entry_price", "exit_price", "qty", "pnl", "pnl_r",
                "risk_amount", "exit_reason")} for t in report["trades"]]
    return {
        "trades": trades,
        "equity": round(report["account"]["equity"], 6),
        "opens": len(eng.bus.history(TOPICS.GATE_OPENED)),
        "closes": len(eng.bus.history(TOPICS.GATE_CLOSED)),
        "breath": {k: report["bots"]["breath"]["metrics"].get(k) for k in
                   ("shocks", "favorable_shocks", "sl_hits", "tp_hits",
                    "migrations", "forced_brackets")},
        "lens_values": sorted({str(r[3].get("value_multiplier")) for r in
                               eng.bus.history(TOPICS.ASSAYER_LENS)}),
    }


cur = ab_run(cur_eng, "cur")
base = ab_run(base_eng, "v50")
check("C lens pinned to 1.0 in both arms (cold stack)",
      cur["lens_values"] == ["1.0"] and base["lens_values"] == ["1.0"],
      f"cur={cur['lens_values']} base={base['lens_values']}")
check("C both arms actually traded (the A/B is meaningful)",
      cur["opens"] > 0 and cur["opens"] == base["opens"] and cur["closes"] == base["closes"],
      f"cur opens={cur['opens']} closes={cur['closes']} | base opens={base['opens']} closes={base['closes']}")
# Trade-by-trade comparison. While BOTH agents are cold (sizer < 10 labels,
# lens 1.0) the arms must be BIT-IDENTICAL. Divergence is only legitimate
# from the first open AFTER the 10th label (GK2 by design).
diff_idx = next((i for i, (a, b) in enumerate(zip(cur["trades"], base["trades"]))
                  if a != b), None)
if diff_idx is None and len(cur["trades"]) == len(base["trades"]):
    check(f"C identical trades end-to-end ({len(cur['trades'])} trades, cold throughout)",
          True, f"equity cur={cur['equity']} base={base['equity']}")
else:
    check(f"C identical trades while cold (first divergence at trade #{diff_idx}, "
          f">= 10 labels only)", diff_idx is None or diff_idx >= 10,
          f"cur={cur['trades'][diff_idx] if diff_idx is not None else None} "
          f"base={base['trades'][diff_idx] if diff_idx is not None else None}")
check("C identical equity while cold (or fully identical)",
      cur["equity"] == base["equity"] or diff_idx is None or diff_idx >= 10,
      f"cur={cur['equity']} base={base['equity']}")
check("C identical breath outcome metrics",
      cur["breath"] == base["breath"], f"cur={cur['breath']} base={base['breath']}")
print(f"    -> A/B: cur trades={len(cur['trades'])} base trades={len(base['trades'])} "
      f"first_divergence={diff_idx} "
      f"breath={cur['breath']}")

print("\n" + ("ALL TARGETED CHECKS PASSED" if not FAILURES else f"FAILURES: {FAILURES}"))
sys.exit(1 if FAILURES else 0)
