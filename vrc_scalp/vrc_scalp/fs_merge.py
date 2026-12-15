"""FS-MERGE (v1.9.3): evidence-proven components ported from the fs engine.

Merged 2026-12-07 from the user's uploaded fs-engine bundle
(fs-engine-complete-2026-12-07.zip) into VRC-SCALP.  Every port carries its
upstream evidence; the ports the fs audit measured ANTI-PREDICTIVE on real
data (sim-native decoders, Hurst confidence gating, VPIN flow_z veto) are
deliberately NOT ported.

  1. ``Ring``               — O(1) incremental-stat ring (fs util/ring.py)
  2. ``HawkesIntensity``    — bivariate exp-kernel Hawkes on trade arrivals
                              (fs features/hawkes.py).  Evidence: hawkes_signed
                              IC +0.032/+0.023/+0.017 at 15/30/60 s, 100%
                              sign-consistent over 7/7 real Binance days;
                              live gauntlet hawkes_sig +0.15 (p=1e-4).
  3. ``FlowTape``           — the v8 real-data taker-flow family (fs
                              features/flow.py): ti_z / ti5_z / run_z / maxq_z
                              sampled on a closed-wall-second grid, z-scored
                              over trailing 300 s.  Evidence: trade_imb IC
                              +34/+25/+20 x1e-3 at 15/30/60 s, run_z
                              +28/+18/+12, maxq_z +19/+13/+13 — 7/7 days same
                              sign, the strongest real-tape numbers in the fs
                              repo (stronger than every sim-native agent).
  4. ``RollingCorr``        — overlap-adjusted Pearson r / OLS beta (fs
                              util/stats.py): n_eff = n * cadence / horizon so
                              a 0.05 r-threshold on overlapping 1 s labels
                              can no longer pass on noise (fs hardening-v4).
  5. ``SignalIC``           — the honest-IC measurement stack around
                              RollingCorr (fs engine._edge_evidence pattern):
                              predictor-side selection, cold-sigma poison
                              guard, one-sided states (warmup / weak / armed /
                              blocked) and the evidence-based size multiplier.
                              r <= 0 with enough pairs = BLOCKED: the fs gate
                              that correctly refused to trade while its
                              ensemble measured IC -0.19 on real data.
  6. ``CappedJsonlWriter``  — in-place size-capped JSONL writer (fs
                              util/state_io.py, fs v20): measured 73 MB in
                              2.7 h live before the cap; keeps the inode (no
                              "not alive" blip for tailers), re-emits a header
                              line after truncation.

All classes are stdlib-only and rate-invariant (wall-time semantics), so the
same code runs identically on any feed rate.
"""
from __future__ import annotations

import json
import math
from collections import deque

__all__ = ["Ring", "HawkesIntensity", "FlowTape", "RollingCorr", "SignalIC",
           "CappedJsonlWriter"]


# --------------------------------------------------------------------- ring
class Ring:
    """Fixed-capacity numeric ring with O(1) incremental mean/var/z."""

    __slots__ = ("cap", "buf", "sum", "sumsq")

    def __init__(self, cap: int):
        self.cap = int(cap)
        self.buf: deque = deque()
        self.sum = 0.0
        self.sumsq = 0.0

    def push(self, x: float) -> None:
        self.buf.append(x)
        self.sum += x
        self.sumsq += x * x
        if len(self.buf) > self.cap:
            y = self.buf.popleft()
            self.sum -= y
            self.sumsq -= y * y

    def __len__(self) -> int:
        return len(self.buf)

    @property
    def mean(self) -> float:
        n = len(self.buf)
        return self.sum / n if n else 0.0

    @property
    def var(self) -> float:
        n = len(self.buf)
        if n < 2:
            return 0.0
        m = self.sum / n
        return max(self.sumsq / n - m * m, 0.0)

    @property
    def std(self) -> float:
        return math.sqrt(self.var)

    def z(self, x: float) -> float:
        s = self.std
        return (x - self.mean) / s if s > 1e-12 else 0.0

    def last(self, default: float = 0.0) -> float:
        return self.buf[-1] if self.buf else default

    def clear(self) -> None:
        self.buf.clear()
        self.sum = 0.0
        self.sumsq = 0.0


# ------------------------------------------------------------------ hawkes
class HawkesIntensity:
    """Bivariate exponential-kernel Hawkes on trade arrivals, per side.

    Recursion (continuous time, per side):
        R(t) = exp(-beta * dt) * R(t_prev) + alpha    on every event
        lambda(t) = mu + R(t)
        signed = (lam_bid - lam_ask) / (lam_bid + lam_ask)
        burst_z = (lam_bid + lam_ask - baseline) / sqrt(baseline_var)

    Constants (mu=0.02, alpha=0.35, beta=0.9) mirror the fs engine's live
    profile.  Baseline decays are dt-scaled and anchored to a 10 Hz call
    rate so any feed rate converges on the same time semantics (fs v9 fix —
    measured ~5x fewer spurious bursts on live before it).

    ``side`` is the TAKER side: +1 buy-taker (lifts the ask), -1 sell-taker.
    signed > 0 = aggressive buying clustering; burst_z > 0 = arrival
    intensity above its own trailing baseline.
    """

    STATE_ANCHOR_HZ = 10.0
    BASE_ALPHA_PER_S = 1.0 - (1.0 - 0.02) ** STATE_ANCHOR_HZ    # ~0.1829
    VAR_ALPHA_PER_S = 1.0 - (1.0 - 0.005) ** STATE_ANCHOR_HZ     # ~0.0489

    def __init__(self, mu: float = 0.02, alpha: float = 0.35, beta: float = 0.9):
        self.mu = float(mu)
        self.alpha = float(alpha)
        self.beta = float(beta)
        self.r_buy = 0.0
        self.r_sell = 0.0
        self.last_ts = 0.0
        self.base = float(mu)
        self.base_var = 1e-6
        self._last_state_ts: float | None = None

    def _decay(self, ts: float) -> None:
        dt = max(0.0, ts - self.last_ts)
        f = math.exp(-self.beta * dt)
        self.r_buy *= f
        self.r_sell *= f
        self.last_ts = ts

    def add(self, ts: float, side: int) -> None:
        self._decay(ts)
        if side > 0:
            self.r_buy += self.alpha
        else:
            self.r_sell += self.alpha

    def state(self, ts: float) -> dict:
        self._decay(ts)
        lb = self.mu + self.r_buy
        la = self.mu + self.r_sell
        tot = lb + la
        signed = (lb - la) / tot if tot > 1e-12 else 0.0
        if self._last_state_ts is not None:
            dt = max(0.0, ts - self._last_state_ts)
        else:
            dt = 1.0 / self.STATE_ANCHOR_HZ
        self._last_state_ts = ts
        a_base = 1.0 - (1.0 - self.BASE_ALPHA_PER_S) ** dt
        a_var = 1.0 - (1.0 - self.VAR_ALPHA_PER_S) ** dt
        mean = self.base + a_base * (tot - self.base)
        self.base = mean
        self.base_var = ((1.0 - a_var) * self.base_var
                         + a_var * (tot - mean) ** 2)
        # v1.9.4 (SUBAGENT-REVIEW L-4): VARIANCE FLOOR at the mu scale.
        # base_var starts at 1e-6 and a short first dt absorbs almost
        # nothing, so the first quiet reads after every boot computed
        # burst_z ~ 11-14 (quiet tot ~ 2*mu = 0.04 vs sd ~ 1.7e-3) — a
        # bogus arrival_chaos veto for any consumer reading before the
        # 120 s boot warm-up elapses (subagent stress: z = 11.5 at t=0.1
        # at ANY feed rate).  A Poisson-ish arrival process has an
        # irreducible baseline fluctuation of the mu scale: flooring the
        # sd at mu keeps quiet reads |z| < 2 while a REAL arrival
        # explosion (tot >> base) still reads z >> 8 (stress 2b: z=14).
        self.base_var = max(self.base_var, self.mu * self.mu)
        sd = math.sqrt(max(self.base_var, 1e-9))
        return {"signed": signed, "burst_z": (tot - mean) / sd,
                "lam_bid": lb, "lam_ask": la}


# ---------------------------------------------------------------- flowtape
class FlowTape:
    """The fs v8 real-data taker-flow family on a 1-second wall grid.

    ti / ti5   — EWMA signed-volume imbalance over half-lives 1 s and 5 s
    run        — signed length of the current same-aggressor trade streak
    maxq       — signed largest single aggressive print inside the finished
                 second (0.0 for a quiet second — never a stale repeat)

    Each closed wall-second pushes one sample per feature into a 300-sample
    ring; z-scores are read against those rings.  The sampling clock is the
    TRADE SEQUENCE (whoever sees a new wall-second first closes the finished
    one, gap-tolerant: a jump of N seconds pushes N samples) — the sample
    stream never depends on the state() call rate.
    """

    def __init__(self, window: int = 300, hl1: float = 1.0, hl5: float = 5.0):
        w = max(30, int(window))
        self.hl1, self.hl5 = max(hl1, 0.05), max(hl5, hl1)
        self.ti_ring = Ring(w)
        self.ti5_ring = Ring(w)
        self.run_ring = Ring(w)
        self.maxq_ring = Ring(w)
        self.e_s1 = 0.0
        self.e_a1 = 0.0
        self.e_s5 = 0.0
        self.e_a5 = 0.0
        self._last_flow_ts: float | None = None
        self._run_sign = 0.0
        self._run_len = 0
        self._cur_sec = -1
        self._sec_maxq = 0.0
        self._sec_maxq_sign = 0.0
        self._sampled_sec: int | None = None
        self._ti = 0.0
        self._ti5 = 0.0
        self._run = 0.0
        self._maxq = 0.0
        self.bad_trades = 0

    # -- trade feed ---------------------------------------------------------
    def add(self, ts_s: float, qty: float, side: int) -> None:
        if not (math.isfinite(ts_s) and math.isfinite(qty) and qty > 0.0):
            self.bad_trades += 1
            return
        # v1.9.4 (SUBAGENT-REVIEW L-3): out-of-order tape guard.  A trade
        # can arrive in a LATER poll batch than an already-processed newer
        # print (Bybit recent-trade window overflows past 200 trades/s);
        # letting it through resets _cur_sec BACKWARDS so the finished
        # second no longer matches `boundary - 1` — that second's maxq is
        # lost (false-quiet maxq_z readings that suppress a legitimate
        # flow veto) and the EWMA/Hawkes decays double-count the gap.
        if self._last_flow_ts is not None and ts_s < self._last_flow_ts:
            self.bad_trades += 1
            return
        # close finished seconds BEFORE this trade updates any feature: the
        # sample for second S contains exactly the trades of [S, S+1).
        self._advance_clock(int(ts_s))
        if self._last_flow_ts is not None:
            dt = max(0.0, ts_s - self._last_flow_ts)
            f1 = 2.0 ** (-dt / self.hl1)
            f5 = 2.0 ** (-dt / self.hl5)
            self.e_s1 *= f1
            self.e_a1 *= f1
            self.e_s5 *= f5
            self.e_a5 *= f5
        sgn = 1.0 if side > 0 else -1.0
        self.e_s1 += sgn * qty
        self.e_a1 += qty
        self.e_s5 += sgn * qty
        self.e_a5 += qty
        self._last_flow_ts = ts_s
        # taker run length: consecutive same-aggressor trades
        if sgn == self._run_sign:
            self._run_len += 1
        else:
            self._run_sign, self._run_len = sgn, 1
        # largest aggressive print inside the current wall-second, signed
        sec = int(ts_s)
        if sec != self._cur_sec:
            self._cur_sec = sec
            self._sec_maxq, self._sec_maxq_sign = qty, sgn
        elif qty > self._sec_maxq:
            self._sec_maxq, self._sec_maxq_sign = qty, sgn

    # -- clock ---------------------------------------------------------------
    def _advance_clock(self, sec: int) -> None:
        if self._sampled_sec is None:
            self._sampled_sec = sec
            return
        nxt = self._sampled_sec + 1
        while nxt <= sec:
            self._sample_second(nxt)
            self._sampled_sec = nxt
            nxt += 1

    def _sample_second(self, boundary: int) -> None:
        if self._last_flow_ts is not None:
            dt = max(0.0, float(boundary) - self._last_flow_ts)
            f1 = 2.0 ** (-dt / self.hl1)
            f5 = 2.0 ** (-dt / self.hl5)
            self._ti = _safe_div(self.e_s1 * f1, self.e_a1 * f1 + 1e-12)
            self._ti5 = _safe_div(self.e_s5 * f5, self.e_a5 * f5 + 1e-12)
        else:
            self._ti = 0.0
            self._ti5 = 0.0
        self._run = self._run_sign * float(self._run_len) \
            if self._run_sign else 0.0
        finished = boundary - 1
        if self._cur_sec == finished:
            self._maxq = self._sec_maxq_sign * self._sec_maxq
        else:
            self._maxq = 0.0
        self.ti_ring.push(self._ti)
        self.ti5_ring.push(self._ti5)
        self.run_ring.push(self._run)
        self.maxq_ring.push(self._maxq)

    # -- read ----------------------------------------------------------------
    def state(self, now_s: float) -> dict:
        """Close any finished wall-second the trades have not already closed
        (quiet seconds / sparse feeds), then read the z-scores."""
        if math.isfinite(now_s):
            self._advance_clock(int(now_s))
        return {
            "ti_z": self.ti_ring.z(self._ti),
            "ti5_z": self.ti5_ring.z(self._ti5),
            "run_z": self.run_ring.z(self._run),
            "maxq_z": self.maxq_ring.z(self._maxq),
            "n_samples": len(self.ti_ring),
        }


def _safe_div(a: float, b: float, default: float = 0.0) -> float:
    return a / b if abs(b) > 1e-12 else default


# ------------------------------------------------------------- rolling corr
class RollingCorr:
    """Rolling Pearson r and OLS beta over the last ``window`` pairs.

    Overlap honesty: pairs sampled every ``cadence_s`` with a ``horizon_s``
    label have n_eff = n * cadence / horizon independent observations; the
    t-stat uses n_eff (fs hardening-v4: a 0.05 r-threshold with n=300
    overlapping 1 s pairs was ~8.9x below the noise floor).
    """

    __slots__ = ("window", "xs", "ys", "horizon_s", "cadence_s",
                 "_ver", "_stats_cache", "_t_cache")

    def __init__(self, window: int = 120, horizon_s: float = 30.0,
                 cadence_s: float = 15.0):
        self.window = max(10, int(window))
        self.xs: list[float] = []
        self.ys: list[float] = []
        self.horizon_s = max(1.0, float(horizon_s))
        self.cadence_s = max(0.0, float(cadence_s))
        self._ver = 0
        self._stats_cache = (-1, (0.0, 0.0))
        self._t_cache = (-1, 0.0)

    def push(self, x: float, y: float) -> None:
        self.xs.append(float(x))
        self.ys.append(float(y))
        excess = len(self.xs) - self.window
        if excess > 0:
            del self.xs[:excess]
            del self.ys[:excess]
        self._ver += 1

    def __len__(self) -> int:
        return len(self.xs)

    def n_eff(self) -> float:
        n = len(self.xs)
        if n <= 0:
            return 0.0
        if self.cadence_s <= 0.0:
            return float(n)
        return max(1.0, min(float(n), n * self.cadence_s / self.horizon_s))

    def stats(self) -> tuple[float, float]:
        if self._stats_cache[0] == self._ver:
            return self._stats_cache[1]
        n = len(self.xs)
        if n < 3:
            out = (0.0, 0.0)
        else:
            mx = sum(self.xs) / n
            my = sum(self.ys) / n
            sxy = sum((x - mx) * (y - my) for x, y in zip(self.xs, self.ys))
            sxx = sum((x - mx) ** 2 for x in self.xs)
            syy = sum((y - my) ** 2 for y in self.ys)
            if sxx <= 1e-18 or syy <= 1e-18:
                out = (0.0, 0.0)
            else:
                r = sxy / math.sqrt(sxx * syy)
                beta = sxy / sxx
                out = (_clamp(r, -1.0, 1.0), _clamp(beta, -8.0, 8.0))
        self._stats_cache = (self._ver, out)
        return out

    def tstat(self) -> float:
        if self._t_cache[0] == self._ver:
            return self._t_cache[1]
        r, _ = self.stats()
        ne = self.n_eff()
        if ne < 3.0 or abs(r) >= 1.0:
            t = 0.0
        else:
            t = r * math.sqrt(max(ne - 2.0, 1.0)) / \
                math.sqrt(max(1.0 - r * r, 1e-12))
        self._t_cache = (self._ver, t)
        return t

    def export_pairs(self) -> list[list[float]]:
        return [[x, y] for x, y in zip(self.xs, self.ys)]

    def import_pairs(self, pairs) -> None:
        for p in pairs or []:
            try:
                x, y = float(p[0]), float(p[1])
            except (TypeError, ValueError, IndexError):
                continue
            if math.isfinite(x) and math.isfinite(y):
                self.push(x, y)


def _clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


# ---------------------------------------------------------------- signal ic
class SignalIC:
    """The honest-IC stack around RollingCorr (fs engine._edge_evidence).

    Measures the engine's own composite score against realized forward
    returns (in sigma-of-horizon units) and exposes a one-sided verdict:

      warmup  — fewer than ``min_pairs`` realized pairs (no opinion)
      blocked — r <= 0 with enough pairs: the signal is measured
                ANTI-PREDICTIVE on the live tape; standing down is CORRECT
                (the fs gate that refused to trade while its ensemble held
                IC -0.19 on real BTC — 62,808 ic_sign blocks, zero trades)
      weak    — 0 < r < min_r: not yet proven, size haircut
      armed   — r >= min_r: size scales with the t-stat evidence
                (0.25 + 0.75 * min(|t| / t_ref, 1); fs EVIDENCE_FLOOR 0.25)

    Poison guards (fs): a pending mark only becomes a pair when its forward
    window fully elapsed inside the buffer; |fwd| > ``cold_sigma`` sigmas is
    skipped (cold-vol warmup spikes); ``min_abs_pred`` implements
    predictor-side selection (measuring only where the model dared to speak
    — grading on quiet bars inflates r with the dead zone).
    """

    def __init__(self, horizon_bars: int = 30, cadence_bars: int = 15,
                 window: int = 120, min_pairs: int = 30, min_r: float = 0.03,
                 min_abs_pred: float = 0.30, cold_sigma: float = 10.0,
                 t_ref: float = 2.0):
        self.horizon_bars = max(1, int(horizon_bars))
        self.cadence_bars = max(1, int(cadence_bars))
        self.rc = RollingCorr(window=window,
                              horizon_s=float(self.horizon_bars),
                              cadence_s=float(self.cadence_bars))
        self.min_pairs = int(min_pairs)
        self.min_r = float(min_r)
        self.min_abs_pred = float(min_abs_pred)
        self.cold_sigma = float(cold_sigma)
        self.t_ref = float(t_ref)
        # pending marks: (ts_epoch_s, score, mid, sigma_h)
        self.pending: deque = deque()
        self.n_pushed = 0
        self.n_skipped_cold = 0
        self.n_realized = 0

    # -- feeding ------------------------------------------------------------
    def schedule(self, ts_s: float, score: float, mid: float,
                 sigma_h: float, cadence_slot: int | None = None) -> None:
        """Offer a completed-bar observation.  Pushes a pending mark only on
        a cadence slot (slot = bar index mod cadence, or the caller's
        explicit slot) with predictor-side selection |score| >= min_abs_pred.
        Realization happens later, once the horizon elapsed."""
        if not (math.isfinite(ts_s) and math.isfinite(score)
                and math.isfinite(mid) and mid > 0.0
                and math.isfinite(sigma_h) and sigma_h > 1e-9):
            return
        if cadence_slot is None or int(cadence_slot) == 0:
            if abs(score) >= self.min_abs_pred:
                self.pending.append((ts_s, score, mid, sigma_h))
                self.n_pushed += 1
        # bound the pending deque (a stalled feed must not grow it forever)
        while len(self.pending) > 512:
            self.pending.popleft()

    def realize(self, now_s: float, mid_at) -> None:
        """Resolve every pending mark whose horizon elapsed.  ``mid_at`` is
        a callable ts_s -> mid (or None when the frame no longer covers it).
        """
        H = float(self.horizon_bars)
        while self.pending and self.pending[0][0] + H <= now_s:
            ts0, score, m0, sig = self.pending.popleft()
            m1 = mid_at(ts0 + H)
            if m1 is None or not math.isfinite(m1) or m1 <= 0:
                continue
            fwd = (m1 / m0 - 1.0) * 1e4 / sig
            if not math.isfinite(fwd):
                continue
            if abs(fwd) > self.cold_sigma:
                self.n_skipped_cold += 1
                continue
            self.rc.push(score, fwd)
            self.n_realized += 1

    # -- verdict --------------------------------------------------------------
    def snapshot(self) -> dict:
        n = len(self.rc)
        r, beta = self.rc.stats()
        t = self.rc.tstat()
        if n < self.min_pairs:
            state, mult = "warmup", 1.0
        elif r <= 0.0:
            state, mult = "blocked", 0.0
        elif r < self.min_r:
            state, mult = "weak", 0.8
        else:
            state = "armed"
            mult = 0.25 + 0.75 * min(abs(t) / self.t_ref, 1.0)
        return {"state": state, "pairs": n, "r": round(r, 4),
                "t": round(t, 3), "n_eff": round(self.rc.n_eff(), 1),
                "beta": round(beta, 4), "evidence_mult": round(mult, 4),
                "pending": len(self.pending),
                "realized_total": self.n_realized}

    def export(self) -> dict:
        return {"pairs": self.rc.export_pairs()}

    def import_state(self, d: dict | None) -> None:
        if not isinstance(d, dict):
            return
        self.rc = RollingCorr(window=self.rc.window,
                              horizon_s=self.rc.horizon_s,
                              cadence_s=self.rc.cadence_s)
        self.rc.import_pairs((d.get("pairs") or [])[-self.rc.window:])
        self.pending.clear()


# ------------------------------------------------------------ capped writer
class CappedJsonlWriter:
    """Append-only JSONL writer with an in-place size cap (fs v20).

    Truncates the stream IN PLACE when it crosses max_bytes (keeps the
    inode — tailers never see a vanished path) and re-emits the header via
    ``header_fn`` so the fresh file stays self-describing.  max_bytes <= 0
    disables the cap.  ``default=str`` mirrors VRC's existing log encoding
    (Timestamps, NaN-safe fallbacks).

    No external trim helper exists by design: outside truncation either
    orphans the writer's fd (tmp+rename) or NUL-pads the file (offset past
    EOF) — the only safe cap is writer-internal.
    """

    def __init__(self, path: str, max_bytes: int, header_fn=None,
                 append: bool = True):
        self.path = path
        self.max_bytes = int(max_bytes)
        self.header_fn = header_fn
        self.rotations = 0
        self.written = 0
        if self.max_bytes > 0 and append and self._existing_size():
            # resume an existing capped stream: start counting from its size
            # so a long-lived file caps at the next crossing
            try:
                import os
                self.written = os.path.getsize(path)
            except OSError:
                self.written = 0
        self.fh = open(path, "a", encoding="utf-8", buffering=1)

    def _existing_size(self) -> bool:
        import os
        return os.path.exists(self.path)

    def write(self, obj: dict) -> None:
        line = json.dumps(obj, default=str) + "\n"
        try:
            self.fh.write(line)
            self.fh.flush()
        except Exception:                                   # noqa: BLE001
            # reopen-on-error, mirroring the runner's existing log hardening
            try:
                self.fh = open(self.path, "a", encoding="utf-8", buffering=1)
                self.fh.write(line)
                self.fh.flush()
            except Exception:                               # noqa: BLE001
                return
        self.written += len(line)
        if 0 < self.max_bytes <= self.written:
            self._rotate()

    def _rotate(self) -> None:
        try:
            self.fh.flush()
            self.fh.seek(0)
            self.fh.truncate()
            self.fh.flush()
        except Exception:                                   # noqa: BLE001
            return
        self.written = 0
        self.rotations += 1
        if self.header_fn is not None:
            header = self.header_fn()
            if header is not None:
                line = json.dumps(header, default=str) + "\n"
                self.fh.write(line)
                self.fh.flush()
                self.written += len(line)

    def close(self) -> None:
        try:
            self.fh.flush()
        except Exception:                                   # noqa: BLE001
            pass
        try:
            self.fh.close()
        except Exception:                                   # noqa: BLE001
            pass
