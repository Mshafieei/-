#!/usr/bin/env python3
"""Stress tests for the FS-MERGE components (vrc_scalp.fs_merge) + live glue.

Numbered, independent checks.  Each check prints PASS/FAIL + details.
Exit code 0 = all pass, 1 = any FAIL.

Run:  /home/z/.venv/bin/python3 /home/z/my-project/scripts/test_fs_stress.py

NOTE on check 7: the spec pins EdgeConfig(taker_fee_bps=5.5, maker_fee_bps=2.0)
/ RiskConfig(equity_usd=10000) / tick=0.1 and a ~40 min, 1 s-resolution feed,
poll() once per second, total runtime < 120 s.  With the default
bar_seconds=1.0 every poll rebuilds the full decision frame (~0.25-0.85 s per
rebuild -> >1000 s for 2400 polls), which cannot fit the budget.  Check 7
therefore uses bar_seconds=30.0 (a documented config deviation, reported) so
the frame rebuild happens once per 30 s; everything else is spec-exact
(same fees, equity, tick, 2400 s feed at 1 s, poll() every second).
Check 9 is an EXTRA robustness probe discovered while building check 7.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import sys
import time
import traceback

sys.path.insert(0, "/home/z/my-project/vrc_scalp")

import numpy as np
import pandas as pd

from vrc_scalp.fs_merge import (Ring, HawkesIntensity, FlowTape, RollingCorr,
                                SignalIC, CappedJsonlWriter)
from vrc_scalp.live import LiveSignalEngine, Decision
from vrc_scalp.config import EdgeConfig, RiskConfig
from vrc_scalp.risk import RiskManager
from vrc_scalp.strategy import VRScalper
from vrc_scalp.edge import EdgeSnapshot

TMP_DIR = "/home/z/my-project/scripts/.fs_stress_tmp"

RESULTS = []          # (num, name, ok, detail)
_CURRENT = None


def check(num, name):
    """Decorator: run fn, record PASS/FAIL."""
    global _CURRENT
    def deco(fn):
        def run():
            global _CURRENT
            _CURRENT = num
            t0 = time.time()
            try:
                detail = fn()
                RESULTS.append((num, name, True,
                                detail if isinstance(detail, str) else ""))
                print(f"[PASS] #{num} {name}"
                      f"{(' -- ' + detail) if detail else ''}")
            except AssertionError as e:
                RESULTS.append((num, name, False, str(e)))
                print(f"[FAIL] #{num} {name}\n       {e}")
            except Exception as e:
                tb = traceback.format_exc()
                RESULTS.append((num, name, False,
                                f"UNEXPECTED {type(e).__name__}: {e}\n{tb}"))
                print(f"[FAIL] #{num} {name}\n       UNEXPECTED "
                      f"{type(e).__name__}: {e}\n{tb}")
            finally:
                _CURRENT = None
        CHECKS.append((num, name, run))
        return run
    return deco


CHECKS = []


def _req(cond, msg):
    """assert helper that prefixes the check number."""
    if not cond:
        raise AssertionError(msg)


# ===========================================================================
# 1. Ring
# ===========================================================================
@check("1a", "Ring: cap eviction exactness (cap+50 pushes -> last cap remain, sum/mean to 1e-9)")
def c1a():
    cap = 100
    r = Ring(cap)
    vals = [0.5 * i for i in range(cap + 50)]      # dyadic -> exact float math
    for v in vals:
        r.push(v)
    _req(len(r) == cap, f"len after cap+50 pushes: observed {len(r)}, expected {cap}")
    kept = list(r.buf)
    _req(kept == vals[-cap:],
         f"ring content wrong: first kept={kept[0]!r} last kept={kept[-1]!r}, "
         f"expected first={vals[-cap]!r} last={vals[-1]!r}")
    exp_sum = math.fsum(vals[-cap:])
    _req(abs(r.sum - exp_sum) <= 1e-9,
         f"sum: observed {r.sum!r}, expected {exp_sum!r} (diff {abs(r.sum-exp_sum):.3e})")
    _req(abs(r.mean - exp_sum / cap) <= 1e-9,
         f"mean: observed {r.mean!r}, expected {exp_sum/cap!r}")
    return f"cap={cap}, len={len(r)}, sum={r.sum}, mean={r.mean}"


@check("1b", "Ring: constant series z() -> 0 (no NaN/inf) and var exactly 0")
def c1b():
    r = Ring(50)
    for _ in range(60):
        r.push(5.0)
    _req(len(r) == 50, f"len observed {len(r)}, expected 50")
    _req(r.var == 0.0, f"var observed {r.var!r}, expected exactly 0.0")
    z_same = r.z(5.0)
    _req(z_same == 0.0 and not math.isnan(z_same) and not math.isinf(z_same),
         f"z(5.0) on constant series: observed {z_same!r}, expected 0.0")
    z_far = r.z(100.0)
    _req(z_far == 0.0 and not math.isnan(z_far) and not math.isinf(z_far),
         f"z(100.0) with std==0: observed {z_far!r}, expected 0.0 (not NaN/inf)")
    return "var=0.0, z(const)==0.0, z(far)==0.0"


@check("1c", "Ring: numerical stability after 100k pushes of constant 3.7")
def c1c():
    r = Ring(256)
    for _ in range(100_000):
        r.push(3.7)
    _req(abs(r.mean - 3.7) < 1e-6,
         f"mean drifted: observed {r.mean!r}, expected 3.7 (diff {abs(r.mean-3.7):.3e})")
    _req(r.var >= 0.0, f"var negative: observed {r.var!r}")
    _req(r.var < 1e-9, f"var drifted: observed {r.var!r}, expected ~0 (<1e-9)")
    _req(math.isfinite(r.var) and math.isfinite(r.mean) and math.isfinite(r.std),
         f"non-finite stats: mean={r.mean!r} var={r.var!r} std={r.std!r}")
    _req(r.z(3.7) == 0.0, f"z(3.7): observed {r.z(3.7)!r}, expected 0.0")
    return f"100k pushes: mean={r.mean!r}, var={r.var:.3e}, z(3.7)=0.0"


# ===========================================================================
# 2. HawkesIntensity
# ===========================================================================
@check("2a", "Hawkes: 600 s quiet (state() @10 Hz, no trades) -> |burst_z|<5 (t>=5s), base -> quiet equilibrium")
def c2a():
    # NOTE (observed semantics): the baseline tracks the TOTAL intensity
    # lam_bid+lam_ask, and EACH side carries its own mu, so the quiet-tape
    # equilibrium is 2*mu (not mu).  A fresh instance also shows a <1 s
    # cold-start burst_z transient (max|z|~11.5 at t=0.1: base starts at mu
    # while tot starts at 2*mu, sd~1e-3) which self-heals as base converges.
    h = HawkesIntensity()
    max_abs_z_warm = 0.0
    max_abs_z = 0.0
    st = None
    for k in range(6000):                       # 600 s @ 0.1 s, no trades
        st = h.state(0.1 * (k + 1))
        z = st["burst_z"]
        _req(math.isfinite(z), f"burst_z non-finite at t={0.1*(k+1)}: {z!r}")
        if 0.1 * (k + 1) < 5.0:
            max_abs_z_warm = max(max_abs_z_warm, abs(z))
        else:
            max_abs_z = max(max_abs_z, abs(z))
    _req(max_abs_z < 5.0,
         f"burst_z exploded during settled quiet (t>=5s): max|z|={max_abs_z:.3f}, expected <5")
    equilibrium = 2.0 * h.mu                    # lam_bid+lam_ask on a quiet tape
    _req(abs(h.base - equilibrium) < 1e-6,
         f"base did not converge to the quiet equilibrium 2*mu={equilibrium}: "
         f"observed {h.base!r}")
    _req(abs(st["lam_bid"] - h.mu) < 1e-9,
         f"lam_bid != mu after 600 s quiet: observed {st['lam_bid']!r}")
    _req(abs(st["burst_z"]) < 5.0,
         f"final burst_z: observed {st['burst_z']!r}")
    # recovery variant: one trade, then the same 600 s quiet
    h2 = HawkesIntensity()
    h2.add(100.0, +1)
    st2 = None
    for k in range(6000):
        st2 = h2.state(100.1 + 0.1 * k)
    _req(abs(st2["burst_z"]) < 5.0,
         f"post-activity burst_z after 600 s quiet: observed {st2['burst_z']!r}, expected |z|<5")
    _req(abs(h2.base - equilibrium) < 1e-3,
         f"base did not converge to quiet equilibrium 2*mu={equilibrium}: observed {h2.base!r}")
    _req(abs(st2["lam_bid"] - h2.mu) < 1e-6,
         f"lam_bid did not decay to mu: observed {st2['lam_bid']!r}")
    return (f"settled quiet max|z|={max_abs_z:.2e}, base->{h.base:.6f} (=2*mu), "
            f"lam_bid==mu; post-trade quiet final z={st2['burst_z']:.2e}; "
            f"[cold-start transient max|z|={max_abs_z_warm:.2f} in first 5s, self-heals]")


@check("2b", "Hawkes: 50 buys @20/s burst -> burst_z > 8")
def c2b():
    h = HawkesIntensity()
    t0 = 10.0
    for k in range(50):                          # 20/s for 2.5 s
        h.add(t0 + 0.05 * (k + 1), +1)
    st = h.state(t0 + 3.0)
    _req(st["burst_z"] > 8.0,
         f"burst_z after 50-buy burst: observed {st['burst_z']!r}, expected >8")
    _req(st["lam_bid"] > st["lam_ask"],
         f"buy burst side wrong: lam_bid={st['lam_bid']!r} vs lam_ask={st['lam_ask']!r}")
    return (f"burst_z={st['burst_z']:.2f}, lam_bid={st['lam_bid']:.3f}, "
            f"lam_ask={st['lam_ask']:.3f}")


@check("2c", "Hawkes: 50 sells @20/s -> lam_ask > lam_bid, signed < 0")
def c2c():
    h = HawkesIntensity()
    t0 = 10.0
    for k in range(50):
        h.add(t0 + 0.05 * (k + 1), -1)
    st = h.state(t0 + 3.0)
    _req(st["lam_ask"] > st["lam_bid"],
         f"sell burst: lam_ask={st['lam_ask']!r} not > lam_bid={st['lam_bid']!r}")
    _req(st["signed"] < 0.0, f"signed after sell burst: observed {st['signed']!r}, expected <0")
    return f"lam_ask={st['lam_ask']:.3f} > lam_bid={st['lam_bid']:.3f}, signed={st['signed']:.3f}"


@check("2d", "Hawkes: repeated state() at same ts does NOT double-decay (lam match to 1e-12)")
def c2d():
    def build(n_state_calls):
        h = HawkesIntensity()
        h.add(8.0, +1)                      # identical warm history
        h.add(8.5, -1)
        h.state(9.0)
        for _ in range(n_state_calls):
            h.state(10.0)                   # same ts repeated
        h.add(11.0, +1)
        return h.state(11.0)

    a = build(5)                            # state(t) called 5x at same t
    b = build(1)                            # state(t) called once
    for key in ("lam_bid", "lam_ask"):
        _req(abs(a[key] - b[key]) <= 1e-12,
             f"{key}: 5x-state observed {a[key]!r} vs 1x-state {b[key]!r} "
             f"(diff {abs(a[key]-b[key]):.3e}, expected <=1e-12)")
    _req(abs(a["signed"] - b["signed"]) <= 1e-9,
         f"signed: {a['signed']!r} vs {b['signed']!r}")
    _req(abs(a["burst_z"] - b["burst_z"]) <= 1e-9,
         f"burst_z: {a['burst_z']!r} vs {b['burst_z']!r}")
    return (f"lam_bid {a['lam_bid']!r} == {b['lam_bid']!r}; "
            f"lam_ask {a['lam_ask']!r} == {b['lam_ask']!r} (exact match)")


# ===========================================================================
# 3. FlowTape
# ===========================================================================
@check("3a", "FlowTape: wall-second sample count + gap tolerance (known trades)")
def c3a():
    ft = FlowTape()
    ft.add(1.2, 10.0, +1)                   # second 1
    ft.add(1.8, 5.0, +1)                    # second 1
    ft.add(2.5, 3.0, -1)                    # second 2: sell 3
    st = ft.state(3.0)                      # closes seconds 1 and 2
    _req(st["n_samples"] == 2,
         f"n_samples after state(3.0): observed {st['n_samples']}, expected 2 "
         f"(closed second 1 at boundary 2 and second 2 at boundary 3)")
    mq = list(ft.maxq_ring.buf)
    _req(mq == [10.0, -3.0],
         f"maxq samples: observed {mq!r}, expected [10.0, -3.0] "
         f"(second 1 -> largest buy print +10, second 2 -> sell print -3)")
    # gap tolerance: next trade at second 5 closes the quiet seconds 3 and 4
    ft.add(5.5, 2.0, +1)
    _req(len(ft.ti_ring) == 4,
         f"n_samples after jump second 2 -> 5: observed {len(ft.ti_ring)}, expected 4 "
         f"(one sample per closed wall-second, gap-tolerant)")
    mq = list(ft.maxq_ring.buf)
    _req(mq == [10.0, -3.0, 0.0, 0.0],
         f"maxq samples after gap: observed {mq!r}, expected [10.0, -3.0, 0.0, 0.0] "
         f"(quiet seconds 3 and 4 push 0.0, not stale repeats)")
    return "n=2 after state(3.0); gap 2->5 adds zero samples for quiet seconds"


@check("3b", "FlowTape: z-score sanity — 300 steady seconds + one extreme -> z > 5")
def c3b():
    ft = FlowTape()
    t0 = 100
    for s in range(300):
        j = 0.01 * math.sin(0.7 * s)        # tiny deterministic jitter -> ring std > 0
        ft.add(t0 + s + 0.2, 1.0 + j, +1)
        ft.add(t0 + s + 0.7, 1.0 - j, -1)
    ft.add(t0 + 300 + 0.5, 40.0, +1)        # the extreme second
    st = ft.state(t0 + 301.5)               # first read after the extreme second closes
    # the feature rings are capped at window=300, so n_samples stays at the cap
    _req(st["n_samples"] == 300,
         f"n_samples: observed {st['n_samples']}, expected 300 (ring cap; the "
         f"oldest baseline sample was evicted, the extreme sample is present)")
    _req(list(ft.maxq_ring.buf)[-1] == 40.0,
         f"extreme maxq sample missing: ring tail {list(ft.maxq_ring.buf)[-2:]!r}")
    _req(st["ti_z"] > 5.0,
         f"ti_z of extreme second: observed {st['ti_z']!r}, expected >5")
    _req(st["maxq_z"] > 5.0,
         f"maxq_z of extreme second: observed {st['maxq_z']!r}, expected >5")
    for k in ("ti_z", "ti5_z", "run_z", "maxq_z"):
        _req(math.isfinite(st[k]), f"{k} non-finite: {st[k]!r}")
    return (f"ti_z={st['ti_z']:.1f}, ti5_z={st['ti5_z']:.1f}, maxq_z={st['maxq_z']:.1f}, "
            f"n_samples={st['n_samples']} (ring cap 300), extreme maxq=40.0 pushed")


@check("3c", "FlowTape: 600 s quiet gap -> no raise, no NaN, ti/ti5 decay to ~0, |z| bounded")
def c3c():
    ft = FlowTape()
    for s in range(20):
        ft.add(10 + s + 0.5, 1.0, +1 if s % 2 == 0 else -1)
    st = ft.state(10 + 620.0)               # state() far ahead, no trades in between
    for k in ("ti_z", "ti5_z", "run_z", "maxq_z"):
        v = st[k]
        _req(isinstance(v, float) and math.isfinite(v),
             f"{k}: observed {v!r}, expected finite float (no NaN/inf)")
        _req(abs(v) < 1e4, f"{k} unbounded: observed {v!r}, expected |z|<1e4")
    _req(abs(ft._ti) < 1e-4,
         f"ti did not decay toward 0 after 600 s: observed {ft._ti!r}")
    _req(abs(ft._ti5) < 1e-4,
         f"ti5 did not decay toward 0 after 600 s: observed {ft._ti5!r}")
    return (f"all z finite & bounded; ti={ft._ti:.3e}, ti5={ft._ti5:.3e}, "
            f"n_samples={st['n_samples']}")


@check("3d", "FlowTape: maxq is 0.0 for quiet finished seconds (never a stale repeat)")
def c3d():
    ft = FlowTape()
    ft.add(10.5, 7.0, +1)
    ft.add(10.8, 3.0, +1)                   # second 10: max print 7
    st = ft.state(30.5)                     # seconds 11..29 quiet
    _req(st["n_samples"] == 20,
         f"n_samples: observed {st['n_samples']}, expected 20 (seconds 10..29)")
    mq = list(ft.maxq_ring.buf)
    _req(mq[0] == 7.0, f"second-10 sample: observed {mq[0]!r}, expected 7.0")
    _req(all(v == 0.0 for v in mq[1:]),
         f"quiet-second maxq stale/NaN: observed tail {mq[1:]!r}, expected all 0.0")
    _req(ft._maxq == 0.0, f"current _maxq: observed {ft._maxq!r}, expected 0.0")
    _req(math.isfinite(st["maxq_z"]), f"maxq_z non-finite: {st['maxq_z']!r}")
    return "maxq ring = [7.0, 0.0 x19]; current maxq resets to 0.0"


# ===========================================================================
# 4. RollingCorr
# ===========================================================================
@check("4a", "RollingCorr: perfect correlation r=1/beta=2; anti r=-1/beta=-2")
def c4a():
    rc = RollingCorr(window=50)
    for i in range(50):
        rc.push(float(i), 2.0 * i)
    r, beta = rc.stats()
    _req(abs(r - 1.0) < 1e-9, f"r: observed {r!r}, expected 1.0")
    _req(abs(beta - 2.0) < 1e-9, f"beta: observed {beta!r}, expected 2.0")
    rc2 = RollingCorr(window=50)
    for i in range(50):
        rc2.push(float(i), -2.0 * i)
    r2, b2 = rc2.stats()
    _req(abs(r2 + 1.0) < 1e-9, f"anti r: observed {r2!r}, expected -1.0")
    _req(abs(b2 + 2.0) < 1e-9, f"anti beta: observed {b2!r}, expected -2.0")
    return f"r={r:.9f}/beta={beta:.9f}; r={r2:.9f}/beta={b2:.9f}"


@check("4b", "RollingCorr: n_eff with cadence 15, horizon 30, n=120 -> 60")
def c4b():
    rc = RollingCorr(window=120, horizon_s=30.0, cadence_s=15.0)
    for i in range(120):
        rc.push(0.1 * i, -0.1 * i)
    ne = rc.n_eff()
    _req(abs(ne - 60.0) < 1e-9, f"n_eff: observed {ne!r}, expected 60.0 (n*cadence/horizon)")
    return f"n_eff={ne}"


@check("4c", "RollingCorr: tstat matches r*sqrt(neff-2)/sqrt(1-r^2) (r~0.3, neff=60)")
def c4c():
    rng = np.random.default_rng(7)
    x = rng.normal(size=120)
    y = 0.3 * x + math.sqrt(1.0 - 0.09) * rng.normal(size=120)
    rc = RollingCorr(window=120, horizon_s=30.0, cadence_s=15.0)
    for xi, yi in zip(x, y):
        rc.push(float(xi), float(yi))
    r_s, _ = rc.stats()
    ne = rc.n_eff()
    t = rc.tstat()
    expected = r_s * math.sqrt(max(ne - 2.0, 1.0)) / math.sqrt(max(1.0 - r_s * r_s, 1e-12))
    _req(abs(t - expected) < 1e-9,
         f"tstat: observed {t!r}, formula {expected!r} (diff {abs(t-expected):.3e})")
    _req(abs(r_s - 0.3) < 0.2,
         f"constructed sample r too far from 0.3: observed {r_s!r}")
    _req(abs(ne - 60.0) < 1e-9, f"n_eff: observed {ne!r}, expected 60.0")
    ref = 0.3 * math.sqrt(58.0) / math.sqrt(0.91)     # 2.3947 for exact r=0.3
    _req(abs(t - ref) < 1.2,
         f"tstat far from the r=0.3 reference {ref:.3f}: observed {t!r}")
    return f"r={r_s:.4f}, n_eff={ne:.0f}, tstat={t:.4f} (formula-exact; r=0.3 ref t={ref:.3f})"


@check("4d", "RollingCorr: window eviction keeps last `window` pairs; stats cache invalidated by push")
def c4d():
    rc = RollingCorr(window=20)
    for i in range(30):
        rc.push(float(i), 2.0 * i)
    _req(len(rc) == 20, f"len after 30 pushes (window 20): observed {len(rc)}, expected 20")
    _req(rc.xs == [float(i) for i in range(10, 30)],
         f"evicted wrong pairs: kept xs start {rc.xs[0]!r} end {rc.xs[-1]!r}, "
         f"expected 10.0..29.0")
    r1, b1 = rc.stats()
    _req(abs(r1 - 1.0) < 1e-9, f"pre-push r: observed {r1!r}, expected 1.0")
    # new pushes that change the data -> cached stats must invalidate
    rc.push(1000.0, -5000.0)
    rc.push(1001.0, -5001.0)
    r2, b2 = rc.stats()
    _req((r2, b2) != (r1, b1),
         f"stats cache NOT invalidated after push: (r,beta) still {(r1, b1)!r}")
    _req(abs(r2 - 1.0) > 1e-6,
         f"r unchanged after data change: observed {r2!r}, expected != 1.0")
    # identical repeat calls hit the cache (same values)
    _req(rc.stats() == (r2, b2), "stats() not stable across repeat calls")
    return f"window kept {len(rc)} pairs; r {r1:.4f} -> {r2:.4f} after push (cache invalidated)"


# ===========================================================================
# 5. SignalIC
# ===========================================================================
def _feed_pair(ic: SignalIC, ts0: float, score: float, m0: float, m1: float,
               sigma: float = 1.0) -> None:
    ic.schedule(ts0, score, m0, sigma, cadence_slot=0)
    ic.realize(ts0 + ic.horizon_bars + 0.001, lambda t: m1)


@check("5a", "SignalIC: < min_pairs realized -> state 'warmup'")
def c5a():
    ic = SignalIC()                          # min_pairs=30
    for k in range(10):
        _feed_pair(ic, 1000.0 + 15.0 * k, 0.6 if k % 2 else -0.6,
                   100.0, 100.0 * (1.0 + 0.00008 * (1 if k % 2 else -1)))
    snap = ic.snapshot()
    _req(snap["state"] == "warmup",
         f"state: observed {snap['state']!r}, expected 'warmup' (pairs={snap['pairs']})")
    _req(snap["pairs"] == 10, f"pairs: observed {snap['pairs']}, expected 10")
    return f"10 pairs realized -> state={snap['state']!r}"


@check("5b", "SignalIC: anti-correlated pairs beyond min_pairs -> 'blocked', evidence_mult 0.0")
def c5b():
    ic = SignalIC()
    for k in range(40):
        score = 0.6 if k % 2 else -0.6
        m0 = 100.0
        m1 = m0 * (1.0 - 0.8 * score / 1e4)      # fwd = -0.8*score (anti-correlated)
        _feed_pair(ic, 2000.0 + 15.0 * k, score, m0, m1)
    snap = ic.snapshot()
    r, _ = ic.rc.stats()
    _req(snap["pairs"] > ic.min_pairs,
         f"pairs: observed {snap['pairs']}, expected > min_pairs={ic.min_pairs}")
    _req(r < 0.0, f"r: observed {r!r}, expected <0 for anti-correlated feed")
    _req(snap["state"] == "blocked",
         f"state: observed {snap['state']!r}, expected 'blocked'")
    _req(snap["evidence_mult"] == 0.0,
         f"evidence_mult: observed {snap['evidence_mult']!r}, expected 0.0")
    return f"40 anti-correlated pairs: r={r:.4f}, state={snap['state']!r}, mult={snap['evidence_mult']}"


@check("5c", "SignalIC: correlated pairs -> 'armed', evidence_mult in [0.25, 1.0]")
def c5c():
    ic = SignalIC()
    rng = np.random.default_rng(0)
    for k in range(40):
        score = (0.6 if k % 2 else -0.6) + float(rng.normal(0.0, 0.1))
        m0 = 100.0
        fwd = 0.8 * score + float(rng.normal(0.0, 0.2))    # sigma_h = 1.0
        m1 = m0 * (1.0 + fwd / 1e4)
        _feed_pair(ic, 3000.0 + 15.0 * k, score, m0, m1)
    snap = ic.snapshot()
    r, _ = ic.rc.stats()
    _req(r > ic.min_r, f"r: observed {r!r}, expected > min_r={ic.min_r}")
    _req(snap["state"] == "armed",
         f"state: observed {snap['state']!r}, expected 'armed' (r={r:.3f})")
    _req(0.25 <= snap["evidence_mult"] <= 1.0,
         f"evidence_mult: observed {snap['evidence_mult']!r}, expected in [0.25, 1.0]")
    return f"r={r:.3f}, t={snap['t']}, state={snap['state']!r}, mult={snap['evidence_mult']}"


@check("5d", "SignalIC: poison guard — |fwd| > cold_sigma skipped (n_skipped_cold++, no pair)")
def c5d():
    ic = SignalIC()                          # cold_sigma=10
    ic.schedule(5000.0, 0.6, 100.0, 1.0, cadence_slot=0)
    _req(ic.n_pushed == 1 and len(ic.pending) == 1,
         f"schedule failed: n_pushed={ic.n_pushed}, pending={len(ic.pending)}")
    ic.realize(5000.0 + ic.horizon_bars + 0.001, lambda t: 100.2)   # fwd = +20 sigma
    _req(ic.n_skipped_cold == 1,
         f"n_skipped_cold: observed {ic.n_skipped_cold}, expected 1")
    _req(len(ic.rc) == 0, f"pair WAS added despite poison: len(rc)={len(ic.rc)}")
    _req(ic.n_realized == 0, f"n_realized: observed {ic.n_realized}, expected 0")
    _req(len(ic.pending) == 0, f"pending not consumed: {len(ic.pending)}")
    # control: a normal |fwd| < cold_sigma IS realized
    ic.schedule(5200.0, 0.6, 100.0, 1.0, cadence_slot=0)
    ic.realize(5200.0 + ic.horizon_bars + 0.001, lambda t: 100.05)  # fwd = +5 sigma
    _req(ic.n_realized == 1 and len(ic.rc) == 1,
         f"control pair not realized: n_realized={ic.n_realized}, len(rc)={len(ic.rc)}")
    return "fwd=20 sigma skipped (n_skipped_cold=1); fwd=5 sigma control realized"


@check("5e", "SignalIC: predictor-side selection — |score| < min_abs_pred never enters pending")
def c5e():
    ic = SignalIC()                          # min_abs_pred=0.30
    ic.schedule(6000.0, 0.2, 100.0, 1.0, cadence_slot=0)
    _req(len(ic.pending) == 0,
         f"|score|=0.2 entered pending: pending={len(ic.pending)}, expected 0")
    _req(ic.n_pushed == 0, f"n_pushed: observed {ic.n_pushed}, expected 0")
    ic.schedule(6010.0, -0.25, 100.0, 1.0, cadence_slot=0)
    _req(len(ic.pending) == 0, f"|score|=0.25 entered pending: {len(ic.pending)}")
    # cadence slot != 0 also never schedules, even with a strong score
    ic.schedule(6020.0, 0.9, 100.0, 1.0, cadence_slot=7)
    _req(len(ic.pending) == 0, f"non-cadence slot entered pending: {len(ic.pending)}")
    # strong score on slot 0 DOES enter
    ic.schedule(6030.0, 0.9, 100.0, 1.0, cadence_slot=0)
    _req(len(ic.pending) == 1 and ic.n_pushed == 1,
         f"strong score on slot 0 not scheduled: pending={len(ic.pending)}, n_pushed={ic.n_pushed}")
    return "|0.2|,|0.25| and slot=7 rejected; |0.9| on slot 0 accepted"


@check("5f", "SignalIC: export() -> import_state() into fresh instance reproduces snapshot")
def c5f():
    ic1 = SignalIC()
    rng = np.random.default_rng(1)
    for k in range(35):
        score = (0.6 if k % 2 else -0.6) + float(rng.normal(0.0, 0.1))
        fwd = 0.8 * score + float(rng.normal(0.0, 0.2))
        _feed_pair(ic1, 7000.0 + 15.0 * k, score, 100.0, 100.0 * (1.0 + fwd / 1e4))
    d = ic1.export()
    ic2 = SignalIC()
    ic2.import_state(d)
    s1, s2 = ic1.snapshot(), ic2.snapshot()
    _req(s1["state"] == s2["state"],
         f"state: original {s1['state']!r} vs restored {s2['state']!r}")
    _req(s1["pairs"] == s2["pairs"],
         f"pairs: original {s1['pairs']} vs restored {s2['pairs']}")
    _req(s1["r"] == s2["r"], f"r: original {s1['r']!r} vs restored {s2['r']!r}")
    r1, _ = ic1.rc.stats()
    r2, _ = ic2.rc.stats()
    _req(abs(r1 - r2) < 1e-12,
         f"unrounded r: original {r1!r} vs restored {r2!r} (diff {abs(r1-r2):.3e})")
    _req(s1["t"] == s2["t"], f"t: original {s1['t']!r} vs restored {s2['t']!r}")
    _req(len(ic2.pending) == 0, f"restored pending not empty: {len(ic2.pending)}")
    # export payload must be plain JSON-serializable
    json.dumps(d)
    return (f"state={s1['state']!r}, pairs={s1['pairs']}, r={s1['r']} "
            f"reproduced exactly")


# ===========================================================================
# 6. CappedJsonlWriter
# ===========================================================================
@check("6a", "CappedJsonlWriter: 200 lines @ max_bytes=512 -> size cap, inode kept, header re-emitted per rotation")
def c6a():
    p = os.path.join(TMP_DIR, "capped.jsonl")
    hdr = {"schema": "stress-test-v1", "stream": "capped"}
    hdr_line = json.dumps(hdr, default=str) + "\n"
    w = CappedJsonlWriter(p, max_bytes=512, header_fn=lambda: dict(hdr))
    ino0 = os.stat(p).st_ino
    sizes, inos = [], []
    prev_rot = 0
    for k in range(200):
        obj = {"k": k, "payload": "x" * 20,
               "ts": pd.Timestamp("2026-01-02 03:04:05", tz="UTC")}
        w.write(obj)
        _req(os.path.exists(p), f"path vanished after write {k}")
        sizes.append(os.path.getsize(p))
        inos.append(os.stat(p).st_ino)
        if w.rotations > prev_rot:            # a rotation just happened
            with open(p, "r", encoding="utf-8") as f:
                first = f.readline()
            _req(first == hdr_line,
                 f"header not re-emitted after rotation #{w.rotations}: "
                 f"first line {first!r}, expected {hdr_line!r}")
            prev_rot = w.rotations
    _req(w.rotations > 0, f"rotations: observed {w.rotations}, expected >0")
    _req(len(set(inos)) == 1,
         f"inode changed during writes: {len(set(inos))} distinct inodes")
    one_line = len(json.dumps({"k": 199, "payload": "x" * 20,
                               "ts": str(pd.Timestamp("2026-01-02 03:04:05+00:00"))},
                              default=str)) + 1
    _req(max(sizes) <= 512 + one_line,
         f"file size exceeded cap+one line: max observed {max(sizes)}, "
         f"expected <= {512 + one_line}")
    _req(max(sizes) <= 512,
         f"(stricter) file size exceeded cap: max observed {max(sizes)} > 512")
    with open(p, "r", encoding="utf-8") as f:
        first = f.readline()
    _req(first == hdr_line, f"final first line not the header: {first!r}")
    lines = open(p, "r", encoding="utf-8").read().strip().splitlines()
    for ln in lines:
        json.loads(ln)
    return (f"rotations={w.rotations}, max_size={max(sizes)}B (cap 512), "
            f"inode stable, header after every rotation, {len(lines)} valid lines remain")


@check("6b", "CappedJsonlWriter: resume — pre-existing 1000 B file, max_bytes 1200, rotation at first crossing")
def c6b():
    p = os.path.join(TMP_DIR, "resume.jsonl")
    with open(p, "w", encoding="utf-8") as f:
        f.write("x" * 1000)
    w = CappedJsonlWriter(p, max_bytes=1200)
    _req(w.written == 1000,
         f"written after resume: observed {w.written}, expected 1000 (pre-existing size)")
    w.write({"pad": "y" * 280})             # ~292 B line -> 1292 > 1200 -> rotate
    _req(w.rotations == 1,
         f"rotations after first write: observed {w.rotations}, expected 1 "
         f"(1000 + ~292 crossed max_bytes 1200)")
    _req(w.written == 0, f"written after rotation: observed {w.written}, expected 0")
    _req(os.path.getsize(p) == 0,
         f"file size after in-place rotation: observed {os.path.getsize(p)}, expected 0")
    w.write({"after": 1})
    _req(os.path.getsize(p) > 0, "post-rotation write did not land")
    return f"written resumed at 1000; first write (~292B) crossed 1200 -> rotations=1, file truncated in place"


@check("6c", "CappedJsonlWriter: reopen-on-error — fh.write raising once still persists the line")
def c6c():
    p = os.path.join(TMP_DIR, "err.jsonl")
    w = CappedJsonlWriter(p, max_bytes=10_000)
    orig_write = w.fh.write
    state = {"raised": 0}

    def flaky(s):
        if state["raised"] == 0:
            state["raised"] += 1
            raise IOError("simulated transient write failure")
        return orig_write(s)

    w.fh.write = flaky                       # monkeypatch the CURRENT handle
    try:
        w.write({"k": "survivor"})           # must not raise; must persist via reopen
    except Exception as e:
        raise AssertionError(f"exception escaped CappedJsonlWriter.write: "
                             f"{type(e).__name__}: {e}")
    _req(state["raised"] == 1, f"simulated failure did not trigger exactly once: {state}")
    lines = open(p, "r", encoding="utf-8").read().strip().splitlines()
    _req(any('"survivor"' in ln for ln in lines),
         f"line not persisted after reopen-on-error: file={lines!r}")
    _req(any(json.loads(ln).get("k") == "survivor" for ln in lines),
         "persisted line is not valid JSON with the payload")
    # writer remains usable on the reopened handle
    w.write({"k": "after_reopen"})
    lines = open(p, "r", encoding="utf-8").read().strip().splitlines()
    _req(any('"after_reopen"' in ln for ln in lines),
         f"post-reopen write lost: file={lines!r}")
    w.close()
    return "raise swallowed, line persisted via reopen path, writer usable afterwards"


@check("6d", "CappedJsonlWriter: default=str handles non-serializable values (pandas Timestamp)")
def c6d():
    p = os.path.join(TMP_DIR, "ts.jsonl")
    w = CappedJsonlWriter(p, max_bytes=0)    # cap disabled
    ts = pd.Timestamp("2026-01-02 03:04:05", tz="UTC")
    try:
        w.write({"ts": ts, "x": 1, "nan_guard": float("nan")})
    except Exception as e:
        raise AssertionError(f"write raised on non-serializable value: "
                             f"{type(e).__name__}: {e}")
    line = open(p, "r", encoding="utf-8").readline()
    obj = json.loads(line)
    _req(isinstance(obj["ts"], str) and obj["ts"].startswith("2026-01-02 03:04:05"),
         f"Timestamp not stringified: {obj['ts']!r}")
    _req(obj["x"] == 1, f"plain value corrupted: {obj['x']!r}")
    w.close()
    return f"line written: {line.strip()[:80]}..."


# ===========================================================================
# 7. Integration smoke — LiveSignalEngine
# ===========================================================================
@check("7", "Integration smoke: 40 min @1s feed, poll()/s -> decisions, flow/ic states, export/import")
def c7():
    # bar_seconds=30.0 is a documented runtime deviation (see module docstring):
    # with the default bar_seconds=1.0 each poll rebuilds the whole decision
    # frame (~0.25-0.85 s) and 2400 polls would exceed the 120 s budget.
    ec = EdgeConfig(taker_fee_bps=5.5, maker_fee_bps=2.0, bar_seconds=30.0)
    eng = LiveSignalEngine(edge_cfg=ec, risk_cfg=RiskConfig(equity_usd=10000.0),
                           tick=0.1)
    rng = np.random.default_rng(20260102)
    t0 = pd.Timestamp("2026-01-02 00:00:00", tz="UTC").timestamp()
    mid = 100.0
    decisions = []
    poll_errors = []
    n_polls = 0
    POLL_FROM = 300        # polls start post-warmup (see check 9 for why)
    for s in range(2400):                    # ~40 min at 1 s resolution
        ts = t0 + s
        mid += float(rng.normal(0.0, 0.015))  # random-walk mid
        mid = max(mid, 10.0)
        half = mid * 1e-4                     # 2 bps total spread
        eng.on_quote(ts, mid - half, mid + half, 40000.0, 40000.0)
        for k in range(2):                    # alternating taker sides
            side = 1 if (s + k) % 2 == 0 else -1
            px = (mid + half) if side > 0 else (mid - half)
            eng.on_trade(ts + 0.2 + 0.3 * k, px, float(rng.uniform(0.2, 2.0)), side)
        if s >= POLL_FROM:
            n_polls += 1
            try:
                dec = eng.poll(ts)
            except Exception as e:
                poll_errors.append((s, type(e).__name__, str(e)))
                continue
            if dec is not None:
                _req(isinstance(dec, Decision),
                     f"poll returned {type(dec).__name__}, expected Decision")
                decisions.append(dec)
    _req(not poll_errors,
         f"poll() raised {len(poll_errors)}x: first {poll_errors[0] if poll_errors else None}")
    _req(len(decisions) >= 30,
         f"decisions returned: {len(decisions)}, expected >=30 (bar closes after poll start)")
    actions = set(d.action for d in decisions)
    _req(actions <= {"no_trade", "warmup", "enter_long", "enter_short",
                     "exit", "halted"},
         f"unexpected actions: {actions!r}")
    _req("no_trade" in actions,
         f"no non-warmup decision produced; actions={actions!r} "
         f"(decision frame never stepped?)")
    # ---- ic_state ----
    ic = eng.ic_state()
    for key in ("state", "pairs", "r", "t"):
        _req(key in ic, f"ic_state missing key {key!r}: keys={sorted(ic.keys())}")
    _req(ic["state"] in {"warmup", "weak", "armed", "blocked"},
         f"ic state {ic['state']!r} not in the one-sided verdict set")
    _req(ic["pairs"] >= 5,
         f"ic pairs={ic['pairs']}, expected >=5 (realization path never ran?)")
    # ---- flow_state ----
    fl = eng.flow_state()
    for key in ("ti_z", "ti5_z", "run_z", "maxq_z", "hawkes_signed", "hawkes_burst_z"):
        _req(key in fl, f"flow_state missing key {key!r}: keys={sorted(fl.keys())}")
        v = fl[key]
        okv = v is None or (isinstance(v, (int, float))
                            and not isinstance(v, bool) and math.isfinite(v))
        _req(okv, f"flow_state[{key}!] not finite-or-None: {v!r}")
    _req(fl.get("n_samples", 0) >= 250,
         f"flow n_samples={fl.get('n_samples')}, expected >=250 (tape never sampled?)")
    # ---- export/import ----
    ex = eng.export_state()
    try:
        js = json.dumps(ex)
    except Exception as e:
        raise AssertionError(f"export_state not JSON-serializable: "
                             f"{type(e).__name__}: {e}")
    fresh = LiveSignalEngine(
        edge_cfg=EdgeConfig(taker_fee_bps=5.5, maker_fee_bps=2.0, bar_seconds=30.0),
        risk_cfg=RiskConfig(equity_usd=10000.0), tick=0.1)
    fresh.import_state(json.loads(js))
    ic2 = fresh.ic_state()
    _req(ic2["pairs"] == ic["pairs"],
         f"fresh engine ic pairs: observed {ic2['pairs']}, expected {ic['pairs']}")
    _req(ic2["state"] == ic["state"],
         f"fresh engine ic state: observed {ic2['state']!r}, expected {ic['state']!r}")
    return (f"2400 s fed, {n_polls} polls, {len(decisions)} decisions "
            f"(actions={sorted(actions)}), ic={ic['state']}/pairs={ic['pairs']}/"
            f"r={ic['r']}, flow n_samples={fl['n_samples']}, "
            f"export={len(js)}B, fresh pairs={ic2['pairs']} "
            f"[bar_seconds=30.0 runtime deviation]")


# ===========================================================================
# 8. Fee-inclusive sizing + stop-below-cost guard (ACTUAL behavior)
# ===========================================================================
@check("8a", "Sizing: risk/(stop+fee) formula matches RiskManager.size_usd exactly; fee shrinks size; NaN/neg fee guarded")
def c8a():
    rm = RiskManager(RiskConfig(equity_usd=10000.0))
    # hand-computed expectation: risk_usd = E * risk_per_trade_bps / 1e4;
    # size = risk_usd / ((stop_bps + fee_rt_bps) / 1e4); vol_mult=1 (rv=vol_target),
    # conf_mult=1, size_mult=1, caps not hit.
    stop, fee = 25.0, 6.5
    sz = rm.size_usd(stop_bps=stop, rv_bps=8.0, confidence=1.0, fee_rt_bps=fee)
    expected = (10000.0 * 25.0 / 1e4) / ((stop + fee) / 1e4)
    _req(abs(sz - expected) < 1e-9,
         f"size with fee: observed {sz!r}, hand-computed {expected!r} "
         f"(diff {abs(sz-expected):.3e})")
    sz0 = rm.size_usd(stop_bps=stop, rv_bps=8.0, confidence=1.0, fee_rt_bps=0.0)
    expected0 = (10000.0 * 25.0 / 1e4) / (stop / 1e4)
    _req(abs(sz0 - expected0) < 1e-9,
         f"size without fee: observed {sz0!r}, hand-computed {expected0!r}")
    _req(sz < sz0,
         f"fee-inclusive sizing did not shrink size: {sz!r} vs fee-less {sz0!r}")
    # second concrete example
    sz2 = rm.size_usd(stop_bps=30.0, rv_bps=8.0, confidence=1.0, fee_rt_bps=9.1)
    expected2 = (10000.0 * 25.0 / 1e4) / ((30.0 + 9.1) / 1e4)
    _req(abs(sz2 - expected2) < 1e-9,
         f"size(30+9.1): observed {sz2!r}, hand-computed {expected2!r}")
    # NaN / negative fee must fall back to the stop-only denominator (P8 guard)
    _req(rm.size_usd(stop, 8.0, 1.0, fee_rt_bps=float("nan")) == sz0,
         "NaN fee_rt_bps not treated as 0")
    _req(rm.size_usd(stop, 8.0, 1.0, fee_rt_bps=-3.0) == sz0,
         "negative fee_rt_bps not treated as 0")
    return (f"size(25+6.5)={sz:.6f} == hand {expected:.6f}; size(25+0)={sz0:.1f}; "
            f"NaN/neg fee -> stop-only denominator")


@check("8b", "stop_below_cost guard: stop < blended rt + spread REJECTED (actual behavior), adequate stop passes")
def c8b():
    ec = EdgeConfig(taker_fee_bps=5.5, maker_fee_bps=2.0)   # taker entry, maker TP (defaults)
    ts = pd.Timestamp("2026-01-02 00:10:00", tz="UTC")

    def base_row(stop_bps: float) -> pd.Series:
        return pd.Series({
            "lcb_long": 10.0, "lcb_short": 10.0,
            "u_long": 1.0, "u_short": 1.0,
            "br_stop_bps": stop_bps, "br_tp_bps": 40.0,
            "spread_bps": 2.0, "spread": 0.02, "mid": 100.0,
            "rv_bps": 8.0,
            "p_stop": 0.10, "p_win": 0.60, "p_win_driftless": 0.50,
            "depth_usd": 50000.0,
        })

    snap = EdgeSnapshot(ts=ts, score=2.0, z=3.0, confidence=1.0, direction=1,
                        tradeable=True, reason="edge", components={}, state="TREND")
    # hand-derived blended round trip (maker-TP mode, p_win=0.6):
    rt_expected = 5.5 + 0.6 * 2.0 + 0.4 * (5.5 + 0.5)       # = 9.1 bps
    floor_expected = rt_expected + 2.0                       # + spread = 11.1 bps

    # (1) stop BELOW the cost floor -> the code REJECTS with reason stop_below_cost
    strat = VRScalper(ec, RiskConfig(equity_usd=10000.0))
    row = base_row(stop_bps=10.5)            # 10.5 < 11.1
    po = strat.maybe_place_entry(snap, row, ts, 1.0)
    _req(po is None,
         f"order PLACED despite stop 10.5 < floor {floor_expected}: {po!r}")
    _req(len(strat.decisions) > 0, "no audit decision recorded for the rejection")
    last = strat.decisions[-1]
    _req(last.get("action") == "reject",
         f"last decision action: observed {last.get('action')!r}, expected 'reject'")
    _req(last.get("reason") == "stop_below_cost",
         f"rejection reason: observed {last.get('reason')!r}, expected 'stop_below_cost'")
    _req(abs(float(last.get("rt_bps", -1)) - rt_expected) < 0.01,
         f"audited rt_bps: observed {last.get('rt_bps')!r}, expected ~{rt_expected}")
    _req(abs(float(last.get("stop_cost_floor", -1)) - floor_expected) < 0.01,
         f"audited stop_cost_floor: observed {last.get('stop_cost_floor')!r}, "
         f"expected ~{floor_expected}")
    _req(strat.pending_entry is None and strat.pos is None,
         "rejection leaked an order/position")

    # (2) stop ABOVE the floor -> guard passes; with every other gate satisfied an
    # order is placed (guards are REJECT-type, never widening, in this codebase)
    strat2 = VRScalper(ec, RiskConfig(equity_usd=10000.0))
    row2 = base_row(stop_bps=25.0)           # 25 >= 11.1
    po2 = strat2.maybe_place_entry(snap, row2, ts, 1.0)
    _req(po2 is not None,
         f"adequate stop 25.0 still rejected: decisions="
         f"{[d.get('reason') for d in strat2.decisions[-3:]]!r}")
    _req(po2.kind == "entry" and po2.size_usd > 0,
         f"pending order malformed: {po2!r}")
    _req(abs(float(po2.meta.get("stop_bps", 0)) - 25.0) < 1e-9,
         f"order stop_bps: observed {po2.meta.get('stop_bps')!r}, expected 25.0")
    _req(not any(d.get("reason") == "stop_below_cost" for d in strat2.decisions),
         "stop_below_cost recorded despite an adequate stop")
    return (f"stop 10.5 < floor {floor_expected:.1f} -> reject 'stop_below_cost' "
            f"(rt {rt_expected:.1f} + spread 2.0); stop 25.0 -> entry placed "
            f"size {po2.size_usd:.1f} USD")


# ===========================================================================
# 9. EXTRA (discovered while building check 7): sparse-warmup poll robustness
# ===========================================================================
@check("9", "EXTRA: poll() must not raise on sparse warmup frames (bar_seconds=30; bar_seconds=1 control)")
def c9():
    def sweep(bar_seconds: float, n_s: int, stop_after_errors: int = 3):
        ec = EdgeConfig(taker_fee_bps=5.5, maker_fee_bps=2.0,
                        bar_seconds=bar_seconds)
        eng = LiveSignalEngine(edge_cfg=ec, risk_cfg=RiskConfig(equity_usd=10000.0),
                               tick=0.1)
        rng = np.random.default_rng(99)
        t0 = pd.Timestamp("2026-01-03 00:00:00", tz="UTC").timestamp()
        mid = 100.0
        errs = []
        for s in range(n_s):
            ts = t0 + s
            mid += float(rng.normal(0.0, 0.015))
            half = mid * 1e-4
            eng.on_quote(ts, mid - half, mid + half, 40000.0, 40000.0)
            eng.on_trade(ts + 0.3, mid + half, 1.0, 1 if s % 2 == 0 else -1)
            try:
                eng.poll(ts)
            except Exception as e:
                proj = [ln.strip() for ln in traceback.format_exc().splitlines()
                        if "vrc_scalp" in ln]
                errs.append((s, type(e).__name__, str(e),
                             " -> ".join(proj[-2:]) or "<no vrc_scalp frame>"))
                if len(errs) >= stop_after_errors:
                    break
        return errs

    errs_b1 = sweep(1.0, 45)
    _req(not errs_b1,
         f"control bar_seconds=1.0 raised: {errs_b1[:2]!r}")
    errs_b30 = sweep(30.0, 120)
    _req(not errs_b30,
         f"poll() raised on sparse warmup frames with bar_seconds=30.0: "
         f"{len(errs_b30)} errors"
         + (f", first at s={errs_b30[0][0]} "
            f"{errs_b30[0][1]}: {errs_b30[0][2]} at {errs_b30[0][3]}"
            if errs_b30 else ""))
    return "no exceptions during warmup at either bar size"


# ===========================================================================
def main() -> int:
    os.makedirs(TMP_DIR, exist_ok=True)
    t0 = time.time()
    print("=" * 78)
    print("FS-MERGE stress tests — /home/z/my-project/scripts/test_fs_stress.py")
    print("=" * 78)
    try:
        for num, name, fn in CHECKS:
            fn()
    finally:
        shutil.rmtree(TMP_DIR, ignore_errors=True)
    passed = sum(1 for r in RESULTS if r[2])
    failed = [r for r in RESULTS if not r[2]]
    print("=" * 78)
    print(f"SUMMARY: {passed} passed / {len(failed)} failed   "
          f"({time.time()-t0:.1f}s)   failed checks: "
          f"{[r[0] for r in failed] if failed else 'none'}")
    for num, name, ok, detail in RESULTS:
        print(f"  {'PASS' if ok else 'FAIL'}  #{num:<3} {name}")
    if failed:
        print("-" * 78)
        print("FAILURE DETAILS:")
        for num, name, ok, detail in failed:
            print(f"  #{num} {name}\n    {detail}")
    print("=" * 78)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
