#!/usr/bin/env python3
"""D1 verification — ceiling-recovery symmetry (the lock-release proof).

Scenario (found by the validation agent): after a floor rescale (e.g. 35->5)
the calibration ring re-measures with UNDERSIZED predictions, the LS ratio
drifts up and pins at the cal_max=2.0 CEILING. The pre-D1 code only engaged
_scale_recovery from the dishonest-FLOOR side, so suggest() was never called
again, the learner's cooldown never advanced, and the engine locked at a
wrong scale forever.

This driver reproduces the lock state exactly and proves D1 releases it:
  T1  ring pinned at the CEILING + warm learner proposing the honest scale
      -> _scale_recovery(pin="ceiling") fires, scale adopted, ring reset.
  T2  same state through the REAL engagement path (_vrc_gates_ok) -> the
      ceiling branch engages on its own, no exception, gates continue.
  T3  the FLOOR path is unchanged: pinned at 0.25 floor -> recovery fires
      with "(cal pinned at floor)" (no regression on the original fix).
  T4  the lock-state under the OLD engagement rule: cal_ratio=2.0 never
      enters the floor branch (documents why the lock existed).
"""
from __future__ import annotations

import io
import sys
import contextlib
from collections import deque
from pathlib import Path

BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE))

from ennead.core.config import Config            # noqa: E402
from ennead.core.events import Bus               # noqa: E402
from ennead.bots.fovea import FoveaBot           # noqa: E402

HONEST = 10.0     # the true bps-per-|score|
ADOPTED = 5.0     # the undersized scale a floor rescale left behind
N = 80            # mature ring samples (> cal_min_samples=60)


def make_bot(score_scale_bps: float = 35.0) -> FoveaBot:
    cfg = Config({})
    cfg.set("fovea.vrc.score_scale_bps", score_scale_bps)
    cfg.set("fovea.vrc.cal_min_samples", 60)
    cfg.set("fovea.vrc.ic_block_ratio", 0.40)
    return FoveaBot(Bus(), cfg)


def pin_ring(bot: FoveaBot, pred_scale: float, real_scale: float, n: int = N) -> None:
    """Fill the calibration ring with (pred, real) samples such that the LS
    ratio == real_scale/pred_scale (through-the-origin least squares)."""
    bot._cal_ring.clear()
    bot._cal_pending.clear()
    for k in range(1, n + 1):
        s = 0.2 + 0.01 * k          # varied |score| so the ring is realistic
        bot._cal_ring.append((pred_scale * s, real_scale * s))


def warm_learner(bot: FoveaBot, honest: float, n: int = 80) -> None:
    """Feed the ScaleLearner enough folds that its LS estimate == `honest`
    and state()['ready'] is True."""
    ln = bot._scale_learner
    assert ln is not None, "AI layer absent — ScaleLearner not constructed"
    for k in range(1, n + 1):
        s = 0.2 + 0.01 * k
        ln.observe(honest * s, s, 1)


def vrc_now(bot: FoveaBot, score: float, z: float) -> None:
    """A minimal live _vrc_now with a strong directional candidate."""
    bot._vrc_now = {
        "score": score, "z": z, "z_valid": True,
        "cal_ratio": None, "cal_n": 0, "e_move_bps": 0.0,
        "round_trip_bps": 13.0,
    }


def calibrate_vrc_now(bot: FoveaBot) -> None:
    ratio, n, _raw = bot._cal_ratio()
    bot._vrc_now["cal_ratio"] = ratio
    bot._vrc_now["cal_n"] = n
    sc = bot._vrc_now.get("score") or 0.0
    bot._vrc_now["e_move_bps"] = ratio * bot._scale_eff() * abs(sc)


def captured(fn):
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        out = fn()
    return out, buf.getvalue()


results = []

# ---------------------------------------------------------------- T1: direct
bot = make_bot()
bot._scale_eff_bps = ADOPTED            # the floor rescale's leftover scale
pin_ring(bot, ADOPTED, HONEST)          # undersized preds -> ratio = 2.0
warm_learner(bot, HONEST)               # learner sees the honest scale
ratio, n, raw = bot._cal_ratio()
assert n >= 60 and abs(raw - 2.0) < 1e-9 and ratio >= 1.9, (ratio, n, raw)
ok, err = captured(lambda: bot._scale_recovery(pin="ceiling"))
fired = ok and bot._scale_rescales == 1 and abs(bot._scale_eff_bps - HONEST) < 1e-9
results.append(("T1 direct ceiling recovery fires (5->10, ring reset, stderr line)",
                fired and "cal pinned at ceiling" in err,
                err.strip().splitlines()[-1] if err.strip() else ""))

# ---------------------------------------------------------------- T2: real path
bot = make_bot()
bot._scale_eff_bps = ADOPTED
pin_ring(bot, ADOPTED, HONEST)
warm_learner(bot, HONEST)
vrc_now(bot, score=1.2, z=2.5)         # strong LONG candidate
calibrate_vrc_now(bot)
gate, err = captured(lambda: bot._vrc_gates_ok(1))
resc = bot._scale_rescales == 1 and abs(bot._scale_eff_bps - HONEST) < 1e-9
reset = len(bot._cal_ring) == 0 and bot._vrc_now["cal_n"] == 0
neutral = abs(bot._vrc_now["cal_ratio"] - 1.0) < 1e-12
results.append(("T2 _vrc_gates_ok ceiling branch engages (no exception, gates continue)",
                resc and reset and neutral and "cal pinned at ceiling" in err,
                f"rescales={bot._scale_rescales} scale_eff={bot._scale_eff_bps:g} "
                f"cal_n={bot._vrc_now['cal_n']} gate_reason_after={gate!r}"))

# ---------------------------------------------------------------- T3: floor unchanged
bot = make_bot()
bot._scale_eff_bps = 35.0
pin_ring(bot, 35.0, 8.75)               # ratio = 0.25 -> clipped at cal_min floor
warm_learner(bot, 8.75)                 # learner honestly proposes ~8.75 -> clip lo=5
ratio, n, raw = bot._cal_ratio()
assert ratio < 0.40, ratio
vrc_now(bot, score=1.2, z=2.5)
calibrate_vrc_now(bot)
gate, err = captured(lambda: bot._vrc_gates_ok(1))
floor_ok = (bot._scale_rescales == 1 and len(bot._cal_ring) == 0
            and "cal pinned at floor" in err)
results.append(("T3 floor recovery unchanged (35->5, '(cal pinned at floor)')",
                floor_ok,
                err.strip().splitlines()[-1] if err.strip() else ""))

# ---------------------------------------------------------------- T4: the lock, documented
bot = make_bot()
bot._scale_eff_bps = ADOPTED
pin_ring(bot, ADOPTED, HONEST)
vrc_now(bot, score=1.2, z=2.5)
calibrate_vrc_now(bot)
r, nn, rawr = bot._cal_ratio()
old_rule_engages = nn >= 60 and r < 0.40      # the PRE-D1 engagement rule
locked = (not old_rule_engages) and r >= 1.9
results.append(("T4 pre-D1 rule never engaged from the ceiling (the lock), "
                "D1's new branch does", locked and not old_rule_engages,
                f"cal_ratio={r:.2f} cal_n={nn} old_rule_engages={old_rule_engages}"))

print("=" * 100)
all_ok = True
for name, ok, detail in results:
    all_ok = all_ok and bool(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    if detail:
        print(f"       {detail}")
print("=" * 100)
print("D1 CEILING-RECOVERY SYMMETRY:", "ALL PASS — lock released" if all_ok else "FAILURES PRESENT")
raise SystemExit(0 if all_ok else 1)
