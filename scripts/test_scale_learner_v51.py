#!/usr/bin/env python3
"""C0 unit test — ScaleLearner v5.1 least-squares estimator.

Verification charter (Step C0):
  * On a synthetic series where realized = 0.25 x pred (pred = 35 x |score|),
    the learner must suggest ~0.25 x current (= 8.75), i.e. a SHRINK.
  * The v5.0 failure mode (EWMA of |realized|/|score| dominated by
    small-|score| samples, pegging at the clamp cap and suggesting UP)
    must be gone: with small-|score| noise samples the new estimator
    stays near the honest scale while the old one pegs >= 45.
  * Cold safety: while < min_obs(60) samples exist, suggest() returns the
    current scale unchanged (constitution: no silent change without
    evidence).
  * Anti-correlated realizations (model wrong in the opposite direction)
    drive the suggestion to the [5, 60] floor — honest silence territory.

The fold wiring contract is exercised the way fovea calls it: side is
passed as the float the fold stores (1.0 / -1.0), realized_bps is the
move ALREADY signed in the detection's direction.
"""
import sys

sys.path.insert(0, "/home/z/my-project")

from ennead.ai.agents import ScaleLearner          # noqa: E402
from ennead.ai.adaptive import EWMA                 # noqa: E402


class OldScaleLearner:
    """Verbatim v5.0 estimator, emulated for the A/B inside this test."""

    def __init__(self):
        self._ewma = EWMA(0.05, 60)
        self.lo, self.hi = 5.0, 60.0
        self.shrink_ratio, self.grow_ratio = 0.80, 1.25
        self.cooldown = 200
        self._since_last = 10 ** 9
        self.rescales = 0

    def observe(self, realized_bps, score):
        s = abs(float(score))
        if s < 1e-6:
            return
        if realized_bps is None:
            return
        self._ewma.update(abs(float(realized_bps)) / s)

    def suggest(self, current):
        self._since_last += 1
        v = self._ewma.value
        if v is None or self._since_last < self.cooldown:
            return current
        ratio = v / max(current, 1e-9)
        if ratio <= self.shrink_ratio or ratio >= self.grow_ratio:
            new = max(self.lo, min(self.hi, v))
            if abs(new - current) > 1e-9:
                self._since_last = 0
                self.rescales += 1
                return new
        return current


CURRENT = 35.0        # fovea.vrc.score_scale_bps (live.json)
TRUE_SCALE = 8.75     # 0.25 x 35 — predictions 4x oversized
N = 240

failures = []


def check(name, cond, detail=""):
    tag = "PASS" if cond else "FAIL"
    print(f"[{tag}] {name}" + (f"  ({detail})" if detail else ""))
    if not cond:
        failures.append(name)


# -- 1. proportional: realized = 0.25 x pred --------------------------------
learn = ScaleLearner()
scores = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
for i in range(N):
    s = scores[i % len(scores)]
    side = 1.0 if (i % 2 == 0) else -1.0          # the fold stores floats
    realized = TRUE_SCALE * s                      # in-direction signed move
    learn.observe(realized, s, side)
sugg = learn.suggest(CURRENT)
st = learn.state()
check("1a proportional shrink ~8.75", abs(sugg - 8.75) < 0.05, f"suggest={sugg:.3f}")
check("1b it is a SHRINK not UP", sugg < CURRENT, f"{sugg:.2f} < {CURRENT}")
check("1c rescale counted once", st["rescales"] == 1, f"state={st}")
check("1d state shape intact",
      sorted(st.keys()) == ["ewma_scale", "ready", "rescales", "samples"],
      f"keys={sorted(st.keys())}")

# -- 2. small-|score| noise dominance (the v5.0 failure mode) ----------------
new_l, old_l = ScaleLearner(), OldScaleLearner()
large = [1.5, 2.0, 2.5, 3.0]
small = [0.15, 0.25, 0.40, 0.60]
k_small = 0
for i in range(N):
    if i % 2 == 0:                                   # large |score|: honest
        s = large[(i // 2) % len(large)]
        realized = TRUE_SCALE * s
    else:                                            # small |score|: +-25bps noise
        s = small[(i // 2) % len(small)]
        realized = 25.0 if (k_small % 2 == 0) else -25.0
        k_small += 1
    side = 1.0 if (i % 4 < 2) else -1.0
    new_l.observe(realized, s, side)
    old_l.observe(realized, s)
new_sugg = new_l.suggest(CURRENT)
old_sugg = old_l.suggest(CURRENT)
check("2a NEW stays near honest scale (5..13)", 5.0 <= new_sugg <= 13.0,
      f"new={new_sugg:.2f} (true 8.75)")
check("2b OLD pegs near clamp cap (>=45)", old_sugg >= 45.0,
      f"old={old_sugg:.2f}")
check("2c OLD suggested the WRONG DIRECTION (UP)", old_sugg > CURRENT,
      f"old={old_sugg:.2f} > {CURRENT}")
check("2d NEW beats OLD by >4x here", old_sugg > 4 * new_sugg,
      f"{old_sugg:.1f} vs {new_sugg:.1f}")

# -- 3. cold safety -----------------------------------------------------------
cold = ScaleLearner()
for i in range(30):
    cold.observe(2.0 * (i % 5 + 1), 1.0 + (i % 3), 1)
check("3a cold suggest == current", cold.suggest(CURRENT) == CURRENT)
check("3b cold state not ready", cold.state()["ready"] is False)

# -- 4. anti-correlated model -> honest floor ---------------------------------
anti = ScaleLearner()
for i in range(N):
    s = scores[i % len(scores)]
    anti.observe(-17.5 * s, s, -1.0)
anti_sugg = anti.suggest(CURRENT)
check("4a anti-correlated -> floor 5.0", anti_sugg == 5.0, f"suggest={anti_sugg}")
check("4b state ewma_scale is negative", anti.state()["ewma_scale"] == -17.5,
      f"state={anti.state()}")

print()
if failures:
    print(f"RESULT: {len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("RESULT: all checks passed — ScaleLearner v5.1 (least-squares) verified.")
