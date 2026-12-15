"""Calibrate Fovea focus_threshold from the synthetic feed distribution.

Run:  python3 scripts/ennead-calibrate.py
Prints the focus distribution (v1.1 directional-clarity formula) and event
counts at candidate thresholds. Used once to set configs/default.json.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ennead.core.config import Config
from ennead.core.events import Bus
from ennead.bots.fovea import FoveaBot
from ennead.data.feed import SyntheticFeed


def pct(sorted_vals, p):
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def run(threshold, bars=2000, seed=7):
    cfg = Config({"fovea": {"focus_threshold": threshold}})
    bus = Bus()
    fovea = FoveaBot(bus, cfg)
    fovea.start()
    focus_samples, events = [], {"long": 0, "short": 0}
    for candle in SyntheticFeed(bars=bars, seed=seed):
        fovea.on_candle(candle)
        snap = fovea.snapshot()
        if snap.get("ready"):
            focus_samples.append(snap["focus"])
        det = bus.last("fovea.detection")
    events = {"long": fovea.metrics().get("events_long", 0),
              "short": fovea.metrics().get("events_short", 0)}
    return focus_samples, events


def main():
    print("=== Fovea focus calibration (v1.1 directional clarity), 2000 bars, seed 7 ===")
    samples, _ = run(0.62)   # threshold irrelevant for the distribution itself
    ready = [s for s in samples]
    srt = sorted(ready)
    n = len(srt)
    print(f"ready bars: {n}")
    for p in (50, 75, 90, 95, 97, 99):
        print(f"  P{p:02d}: {pct(srt, p):.4f}")
    print(f"  max : {srt[-1]:.4f}")
    for th in (0.40, 0.45, 0.50, 0.55, 0.62):
        _, ev = run(th)
        total = ev["long"] + ev["short"]
        per = (2000 / total) if total else float("inf")
        print(f"threshold {th:.2f} -> events L{ev['long']}/S{ev['short']} = {total} "
              f"(~1 per {per:.0f} bars)")


if __name__ == "__main__":
    main()
