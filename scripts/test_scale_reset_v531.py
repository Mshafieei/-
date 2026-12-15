#!/usr/bin/env python3
"""v5.3.1 unit test — the CoD-192 budget re-arm handler (_on_coroner_cod).

Three assertions:
  1. INERT with the key absent from config (default 0 = v5.3 behaviour).
  2. Ignores every non-192 certificate (e.g. the ubiquitous synthetic 190)
     and garbage payloads.
  3. With fovea.scale_reset_on_recovery=1: a 192 certificate zeroes the
     budget, publishes the metrics, and is a no-op when already full.
"""
import json
import sys
import tempfile
from pathlib import Path

BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE))

from ennead.bots.fovea import FoveaBot          # noqa: E402
from ennead.core.config import Config            # noqa: E402
from ennead.core.events import Bus, TOPICS       # noqa: E402

live = json.loads((BASE / "ennead" / "configs" / "live.json").read_text())
tmp = Path(tempfile.mkdtemp())

# 1) key absent -> inert (v5.3-identical)
p1 = tmp / "off.json"
p1.write_text(json.dumps(live))
b_off = FoveaBot(Bus(), Config.load(p1))
b_off._scale_rescales = 3
b_off._on_coroner_cod({"primary": 192, "codes": [192], "synthetic": True},
                      {"topic": TOPICS.CORONER_COD})
assert b_off._scale_rescales == 3, "FAIL: re-armed with key absent"
assert "scale_budget_rearmed" not in b_off.metrics(), \
    "FAIL: metric recorded with key absent"
print("1/3 inert with key absent: OK")

# 2) key on, non-192 ignored
live["fovea"]["scale_reset_on_recovery"] = 1
p2 = tmp / "on.json"
p2.write_text(json.dumps(live))
b_on = FoveaBot(Bus(), Config.load(p2))
b_on._scale_rescales = 3
b_on._on_coroner_cod({"primary": 190, "codes": [190], "synthetic": True}, {})
b_on._on_coroner_cod({"primary": 103, "codes": [103]}, {})
b_on._on_coroner_cod({"codes": []}, {})
b_on._on_coroner_cod("garbage", {})
b_on._on_coroner_cod(None, {})
assert b_on._scale_rescales == 3, "FAIL: non-192 mutated the budget"
assert "scale_budget_rearmed" not in b_on.metrics(), \
    "FAIL: non-192 recorded the metric"
print("2/3 non-192 ignored: OK")

# 3) key on + CoD-192 -> re-arm exactly once, metrics published
b_on._on_coroner_cod({"primary": 192, "codes": [192], "synthetic": True,
                      "detail": {"raw_ratio": 1.13, "cal_n": 74}}, {})
assert b_on._scale_rescales == 0, "FAIL: 192 did not re-arm"
assert b_on.metrics().get("vrc_scale_rescales") == 0.0, \
    "FAIL: metric vrc_scale_rescales not reset"
assert b_on.metrics().get("scale_budget_rearmed") == 1.0, \
    "FAIL: scale_budget_rearmed not recorded"
b_on._scale_rescales = 0
b_on._on_coroner_cod({"primary": 192, "codes": [192]}, {})  # already full
assert b_on.metrics().get("scale_budget_rearmed") == 1.0, \
    "FAIL: double-counted a no-op re-arm"
print("3/3 re-arm on CoD-192 (once, metric published): OK")
print("UNIT PASS: 3/3")
