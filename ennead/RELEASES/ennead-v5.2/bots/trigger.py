"""ENNEAD Trigger bot — accumulated entry desire behind a Schmitt gate.

Fovea detects moments; Trigger decides when the accumulated DESIRE for a
side justifies *proposing* an entry. A proposal is not an order — the
Gatekeeper decides that. Trigger only speaks when desire is both strong
and fresh.

Core invention — hysteresis with a deadband (borrowed from the electronic
Schmitt trigger): a side fires only when its desire crosses the HIGH
threshold (``theta_hi``) and cannot fire again until it has BOTH cooled
below the LOW threshold (``theta_lo``) AND waited out the refractory
period (``refractory_bars``). Two thresholds plus a cooldown kill the
whipsaw re-entry pathology of a single threshold, which chatters whenever
desire hovers around the line.

Perishable ammunition: every Fovea detection that feeds desire also
deposits a round of ammunition carrying the detection's own expiry
(``expires_idx``). Ammunition that expires unused is counted as
``stale_ammunition`` — desire may briefly outlive its evidence, but the
proposal will then carry an empty detection list and the Gatekeeper is
free to reject it. Detections that arrive already stale are
``late_arrivals`` and never touch desire.

Anti-spam: a side will not fire while an UNCONSUMED proposal of the same
side younger than ``refractory_bars`` sits in the bus history. A proposal
counts as consumed once the Gatekeeper has answered it — a ``gate.opened``
record whose ``entry_idx`` equals the proposal's ``idx``, or a
``gate.rejected`` record for it.

Wiring (subscriptions follow engine construction order, Scribe first):
  * ``candle``          -> bar bookkeeping (defensive; ``on_candle`` is the
                           primary driver — both paths are exactly-once
                           per bar index)
  * ``fovea.detection`` -> desire credit + ammunition deposit
  * ``fovea.conflict``  -> both desires dampened
  * ``gate.closed``     -> v5.1 (T2): outcome labels for the desire optimizer
  * ``trigger.proposal``-> the ONLY published output

v5.1 (T2 — adaptive theta): the fire threshold is no longer a static
constant. Every closed trade labels the desire optimizer (+1 win / -1
loss / 0 scratch) and the multiplier it learns rescales theta_hi at the
next fire decision: theta_eff = theta_hi * multiplier, clamped to
[0.8, 1.25]. Cold = 1.0 = exactly the config value, so a cold optimizer
is invisible. The post-fire spend uses the SAME theta_eff the fire was
judged against — the deadband and the spend can never disagree.

v5.1 (T1 — quality floor): crossing theta_eff is no longer enough. The
live ammunition must carry TOTAL focus >= theta_eff * 1.2 (hot-read
``trigger.quality_floor_ratio``), so a single marginal detection whose
focus barely clears theta_eff can never open a full-risk position on
its own — either one strong detection or a same-side cluster. Vetoed
fires are counted in ``blocked_quality_floor`` and retry later.

HOT-READ RULE: every tunable is read at USE time via
``self.config.get("trigger.<key>", default)`` — never cached in ``__init__``
— so a Maestro patch takes effect on the very next update.

Deterministic, single-threaded, stdlib-only, paper-only.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Set

from ..core.config import Config
from ..core.events import TOPICS, Bus
from ..core.types import (
    Candle,
    Detection,
    LONG,
    SHORT,
    TriggerProposal,
    now_ms,
)
from .base import BotBase

# v5.1 (T2): the AI layer is never load-bearing (constitution). A missing
# or broken layer degrades to the config constants: theta_eff = theta_hi.
try:
    from ..ai.agents import DesireOptimizer
    from ..ai.adaptive import safe_call
except Exception:  # pragma: no cover — ai layer missing/broken
    DesireOptimizer = None
    safe_call = None


class TriggerBot(BotBase):
    """Entry-desire engine: accumulates Fovea's focus into per-side desire
    and proposes entries through a Schmitt-style hysteresis gate.

    Trigger never places anything anywhere — it publishes
    :class:`TriggerProposal` records and the Gatekeeper alone decides
    whether a position opens.
    """

    name = "trigger"

    # ------------------------------------------------------------------ setup

    def __init__(self, bus: Bus, config: Config) -> None:
        super().__init__(bus, config)

        # Per-side accumulated desire (the "D" of the Schmitt trigger).
        self._desire: Dict[str, float] = {LONG: 0.0, SHORT: 0.0}

        # Live ammunition per side: [{"id": str, "expires_idx": int,
        # "focus": float}, ...] kept in credit (arrival) order — the last
        # entry is the newest. v5.1: each round carries the focus it was
        # credited with — the quality floor at fire time sums the focus
        # of the live magazine.
        self._ammo: Dict[str, List[Dict[str, Any]]] = {LONG: [], SHORT: []}

        # Evidence streams per credited detection id, per side. A dict
        # preserves credit order, so its last key is the newest live
        # detection of that side (used for evidence_snapshot at fire time).
        self._evidence: Dict[str, Dict[str, Dict[str, float]]] = {
            LONG: {},
            SHORT: {},
        }

        # Refractory bookkeeping per side. ``refractory_until_ok`` is True
        # while the side may NOT fire again (it stays refractory "until
        # OK": both the cooldown elapsed and desire cooled below theta_lo).
        # ``fire_idx`` is the bar of the last fire (-1 = never fired).
        self._refractory: Dict[str, Dict[str, Any]] = {
            LONG: {"refractory_until_ok": False, "fire_idx": -1},
            SHORT: {"refractory_until_ok": False, "fire_idx": -1},
        }

        # Every detection id ever credited — dedupe across the whole
        # lifecycle (live OR spent), so a re-published detection can never
        # inflate desire twice.
        self._seen_ids: Set[str] = set()

        # Bar bookkeeping. ``_idx`` is the newest bar index observed by any
        # path; ``_last_processed_idx`` guards exactly-once per-bar logic.
        self._idx: int = -1
        self._last_processed_idx: int = -1

        # v5.1 (T2): the desire optimizer — theta_hi learns from the
        # outcomes of the trades its proposals became. Cold multiplier
        # 1.0 = the config theta exactly; the band [0.8, 1.25] is
        # enforced inside the optimizer and re-clamped at use time.
        self._desire_optimizer = None
        if DesireOptimizer is not None:
            try:
                self._desire_optimizer = DesireOptimizer()
            except Exception:
                self._desire_optimizer = None

        # Make every contracted metric present from the first heartbeat.
        for key in (
            "desire_long",
            "desire_short",
            "proposals_long",
            "proposals_short",
            "stale_ammunition",
            "conflicts_heard",
            "late_arrivals",
            "refractory_long",
            "refractory_short",
            "blocked_quality_floor",
        ):
            self.record_metric(key, 0.0)
        # v5.1: the optimizer state rides every heartbeat as a dict-valued
        # metric (immune's NaN patrol only inspects floats — patrol-safe).
        try:
            self.record_metric(
                "theta_multiplier",
                self._desire_optimizer.state() if self._desire_optimizer is not None else 0.0,
            )
        except Exception:
            self.record_metric("theta_multiplier", 0.0)

        # Wiring. Subscribing here (not in start()) keeps the documented
        # construction-order semantics of the bus.
        self.subscribe(TOPICS.CANDLE, self._on_candle_event)
        self.subscribe(TOPICS.FOVEA_DETECTION, self._on_detection)
        self.subscribe(TOPICS.FOVEA_CONFLICT, self._on_conflict)
        self.subscribe(TOPICS.GATE_CLOSED, self._on_gate_closed)

    def start(self) -> None:
        super().start()
        self.log("trigger online: desire accumulator armed behind the Schmitt gate")

    # --------------------------------------------------------- public surface

    def on_candle(self, candle: Candle) -> None:
        """Per closed candle: decay desire first, then expire ammunition."""
        self._process_bar(candle.idx)

    def desire_snapshot(self) -> Dict[str, Any]:
        """Current desire / ammunition / refractory state (for inspection)."""
        return {
            "long": self._desire[LONG],
            "short": self._desire[SHORT],
            "ammunition": {
                "long": [entry["id"] for entry in self._ammo[LONG]],
                "short": [entry["id"] for entry in self._ammo[SHORT]],
            },
            "refractory": {
                "long": dict(self._refractory[LONG]),
                "short": dict(self._refractory[SHORT]),
            },
            "config": {
                "theta_hi": self._cfg_float("trigger.theta_hi", 0.75),
                "theta_lo": self._cfg_float("trigger.theta_lo", 0.25),
                "refractory_bars": self._cfg_int("trigger.refractory_bars", 12),
            },
        }

    def summary(self) -> Dict[str, Any]:
        out: Dict[str, Any] = super().summary()
        out["desire"] = self.desire_snapshot()
        return out

    # ----------------------------------------------------------- candle path

    def _on_candle_event(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Bar bookkeeping via the bus. Defensive: if the engine publishes
        candles on the bus AND calls on_candle(), the exactly-once guard in
        _process_bar makes this path harmless; if it only publishes, this
        path keeps the per-bar logic alive."""
        idx: int = -1
        if isinstance(payload, Candle):
            idx = payload.idx
        elif isinstance(payload, dict):
            raw = payload.get("idx", -1)
            if isinstance(raw, int):
                idx = raw
        if idx >= 0:
            self._process_bar(idx)

    def _process_bar(self, idx: int) -> None:
        """Exactly-once per-bar maintenance: decay, then expiry, then a
        fire check (an anti-spam block may lift at bar close)."""
        if idx <= self._last_processed_idx:
            return  # already processed this bar (dual wiring / replay)
        self._idx = idx
        self._last_processed_idx = idx

        # 1. decay first (both sides; hot-read at use time).
        decay = self._cfg_float("trigger.decay", 0.88)
        self._desire[LONG] *= decay
        self._desire[SHORT] *= decay

        # 2. expire ammunition that reached its TTL on this bar.
        self._expire_ammunition(idx)

        self._record_desire()
        self._post_update(idx)

    # -------------------------------------------------------- fovea handlers

    def _on_detection(self, payload: Any, meta: Dict[str, Any]) -> None:
        """Credit one Fovea detection: raise desire on its side, deposit a
        round of ammunition, and dampen the opposing side."""
        if not isinstance(payload, Detection):
            return
        p: Detection = payload

        # The current bar is at least the detection's own bar — a detection
        # never references the future, so max() is lookahead-safe and
        # robust to wiring order (Fovea may publish before our on_candle).
        cur = p.idx if p.idx > self._idx else self._idx
        self._idx = cur

        # Stale on arrival: its TTL already elapsed relative to this bar.
        if p.expires_idx <= cur:
            self.inc_metric("late_arrivals")
            self.log(
                f"late arrival ignored: id={p.id} expires_idx={p.expires_idx} cur={cur}",
                "debug",
            )
            return

        # Already credited at some point of its lifecycle — never twice.
        if p.id in self._seen_ids:
            self.log(f"duplicate detection ignored: id={p.id}", "debug")
            return

        side = p.side
        if side not in (LONG, SHORT):
            self.log(f"unknown side ignored: id={p.id} side={side!r}", "debug")
            return
        opp = SHORT if side == LONG else LONG

        w_fresh = self._cfg_float("trigger.w_fresh", 1.0)
        opp_penalty = self._cfg_float("trigger.opp_penalty", 0.5)

        self._seen_ids.add(p.id)
        # v4.0 (DEBUG-W1): the Assayer's value lens prices this credit —
        # desire grows with focus × the market's recently REALIZED payback
        # for our information (feast when it pays, fast when it leaks).
        # Neutral 1.0 until the assayer has enough matured samples, so the
        # pre-assayer behaviour is the exact fallback.
        lens_mult = self._assayer_credit_multiplier(side)
        self._desire[side] += p.focus * w_fresh * lens_mult
        # Ammunition is credited with the detection's own expiry (v5.1:
        # and its focus — the quality floor at fire time needs the total
        # focus of the live magazine).
        self._ammo[side].append({
            "id": p.id, "expires_idx": p.expires_idx, "focus": float(p.focus)})
        # Keep the evidence streams for the fire-time snapshot.
        self._evidence[side][p.id] = dict(p.streams)
        # The market just argued against the opposite side.
        self._desire[opp] *= opp_penalty

        self._record_desire()
        self.log(
            f"detection credited: side={side} id={p.id} focus={p.focus:.3f} "
            f"lens_mult={lens_mult:.3f} "
            f"D_{side}={self._desire[side]:.3f} D_{opp}={self._desire[opp]:.3f}",
            "debug",
        )
        self._post_update(cur)

    def _on_conflict(self, payload: Any, meta: Dict[str, Any]) -> None:
        """A Fovea conflict dampens BOTH sides — the evidence disagreed."""
        cur = self._idx
        if isinstance(payload, dict):
            raw = payload.get("idx")
            if isinstance(raw, int) and raw > cur:
                cur = raw

        conflict_penalty = self._cfg_float("trigger.conflict_penalty", 0.4)
        self._desire[LONG] *= conflict_penalty
        self._desire[SHORT] *= conflict_penalty
        self.inc_metric("conflicts_heard")
        self._record_desire()
        self.log(
            f"conflict heard: both desires dampened x{conflict_penalty:.2f} at idx={cur}",
            "debug",
        )
        self._post_update(cur)

    # ---------------------------------------------------- desire maintenance

    def _post_update(self, idx: int) -> None:
        """Common tail of every desire update: keep ammunition live, then
        give each side (fixed order — determinism) a chance to fire."""
        self._expire_ammunition(idx)
        for side in (LONG, SHORT):
            self._maybe_fire(side, idx)

    def _expire_ammunition(self, idx: int) -> None:
        """Drop ammunition whose TTL elapsed (expires_idx <= idx). Ids that
        were never used in any proposal count as stale_ammunition."""
        for side in (LONG, SHORT):
            ammo = self._ammo[side]
            dropped = [a for a in ammo if a["expires_idx"] <= idx]
            if not dropped:
                continue
            self._ammo[side] = [a for a in ammo if a["expires_idx"] > idx]
            used = self._spent_ids()
            stale = 0
            for entry in dropped:
                self._evidence[side].pop(entry["id"], None)
                if entry["id"] not in used:
                    stale += 1
            if stale:
                self.inc_metric("stale_ammunition", stale)
            self.log(
                f"ammunition expired: side={side} dropped={len(dropped)} "
                f"stale={stale} idx={idx}",
                "debug",
            )

    def _spent_ids(self) -> Set[str]:
        """All detection ids that ever appeared in a published proposal
        (per the contract: read from bus history, not local caches)."""
        used: Set[str] = set()
        for _seq, _ts, _topic, pl in self.bus.history(TOPICS.TRIGGER_PROPOSAL):
            if not isinstance(pl, dict):
                continue
            ids = pl.get("detection_ids")
            if ids:
                used.update(ids)
        return used

    # ------------------------------------------------------- fire machinery

    def _maybe_fire(self, side: str, idx: int) -> None:
        """Fire when desire crossed the EFFECTIVE threshold (theta_eff =
        config theta_hi × the desire optimizer's learned multiplier, cold
        = 1.0), the side is out of its refractory hold, anti-spam does not
        suppress it, and — v5.0 (AI-T1) — there is at least one live
        detection in the magazine.

        The old code could fire with an EMPTY magazine: desire outlived
        its ammunition (decay 0.88/bar vs ttl 8), the proposal carried an
        empty evidence_snapshot, Gatekeeper opened on it anyway and Echo
        force-killed the thesis-less trade 1-2 bars later at ~-1R each
        (14 real trades in the journal).

        v5.1 (T1 — quality floor): crossing theta_eff is no longer
        enough. The live ammunition must carry TOTAL focus >=
        theta_eff × ``trigger.quality_floor_ratio`` (1.2): a single
        marginal detection whose focus barely clears theta_eff must not
        open a full-risk position on its own — either one strong
        detection or a same-side cluster. Vetoed fires are counted
        (``blocked_quality_floor``) and retry on the next update."""
        self._update_refractory_release(side, idx)
        if self._refractory[side]["refractory_until_ok"]:
            return
        theta_eff = self._theta_eff()
        if self._desire[side] < theta_eff:
            return
        min_ammo = max(0, self._cfg_int("trigger.min_ammo_to_fire", 1))
        if len(self._ammo[side]) < max(1, min_ammo):
            self.inc_metric("fires_blocked_no_ammo")
            return  # a desire with no living detection is nostalgia, not a thesis
        # v5.1 (T1): the quality floor — the total focus of the live
        # magazine must clear theta_eff × ratio. Hot-read so a Maestro
        # patch takes effect on the very next update.
        focus_ratio = max(0.0, self._cfg_float("trigger.quality_floor_ratio", 1.2))
        focus_floor = theta_eff * focus_ratio
        if focus_floor > 0.0:
            live_focus = self._live_focus(side)
            if live_focus < focus_floor:
                self.inc_metric("blocked_quality_floor")
                self.log(
                    f"fire blocked by quality floor: side={side} idx={idx} "
                    f"live_focus={live_focus:.3f} ammo={len(self._ammo[side])} "
                    f"floor={focus_floor:.3f} (theta_eff={theta_eff:.3f})",
                    "debug",
                )
                return  # desire without evidence quality is noise, not a thesis
        if self._spam_blocked(side, idx):
            self.log(f"fire suppressed by anti-spam: side={side} idx={idx}", "debug")
            return  # desire stays armed; it retries on the next update
        self._fire(side, idx, theta_eff)

    def _update_refractory_release(self, side: str, idx: int) -> None:
        """Release the refractory hold only when BOTH hold: the cooldown
        elapsed (idx - fire_idx >= refractory_bars) AND desire cooled back
        below theta_lo (the Schmitt deadband — no whipsaw re-entry)."""
        state = self._refractory[side]
        if not state["refractory_until_ok"]:
            return
        refractory_bars = self._cfg_int("trigger.refractory_bars", 12)
        theta_lo = self._cfg_float("trigger.theta_lo", 0.25)
        aged = (idx - state["fire_idx"]) >= refractory_bars
        cooled = self._desire[side] < theta_lo
        if aged and cooled:
            state["refractory_until_ok"] = False
            self.record_metric(f"refractory_{side}", 0.0)
            self.log(
                f"refractory released: side={side} idx={idx} "
                f"fire_idx={state['fire_idx']}"
            )

    def _spam_blocked(self, side: str, idx: int) -> bool:
        """True when an unconsumed proposal of the same side younger than
        the anti-spam window already exists in the bus history.

        v5.0 (AI-T3): the window is now 2x refractory_bars (floor 4), not
        refractory_bars itself — the old window forgot a 2-bar-old
        unanswered proposal, so with the post-fire desire reset the same
        side could re-propose every ~3 bars."""
        refractory_bars = self._cfg_int("trigger.refractory_bars", 12)
        forget_bars = max(4, 2 * max(1, refractory_bars))
        if forget_bars <= 0:
            return False
        consumed = self._consumed_proposal_idxs()
        for _seq, _ts, _topic, pl in self.bus.history(TOPICS.TRIGGER_PROPOSAL):
            if not isinstance(pl, dict) or pl.get("side") != side:
                continue
            p_idx = pl.get("idx")
            if not isinstance(p_idx, int):
                continue
            if idx - p_idx >= refractory_bars:
                continue  # old enough to be forgotten
            if p_idx in consumed:
                continue  # the Gate already answered this proposal
            return True  # young, unanswered, same side -> suppress
        return False

    def _consumed_proposal_idxs(self) -> Set[int]:
        """Proposal bar-indexes the Gatekeeper already answered. The
        contract says to match gate.opened / gate.rejected records on
        ``entry_idx == proposal.idx``; ``proposal_idx`` / ``idx`` are
        accepted as defensive fallbacks because the gate.rejected payload
        is owned by another bot."""
        consumed: Set[int] = set()
        for topic in (TOPICS.GATE_OPENED, TOPICS.GATE_REJECTED):
            for _seq, _ts, _topic, pl in self.bus.history(topic):
                if not isinstance(pl, dict):
                    continue
                for key in ("entry_idx", "proposal_idx", "idx"):
                    if key in pl:
                        raw = pl[key]
                        if isinstance(raw, int):
                            consumed.add(raw)
                        break
        return consumed

    def _fire(self, side: str, idx: int, theta_eff: Optional[float] = None) -> None:
        """Publish the TriggerProposal, then spend everything: desire
        resets, ammunition is cleared (spent), the side goes refractory.

        ``theta_eff`` is the threshold the fire was judged against; the
        post-fire spend uses the SAME value, so the deadband and the
        spend can never disagree (v5.1 T2)."""
        desirability = self._desire[side]
        ammo = self._ammo[side]
        detection_ids: List[str] = [entry["id"] for entry in ammo]

        # Evidence snapshot: the streams of the NEWEST live detection of
        # this side (ammunition is kept in credit order).
        evidence: Dict[str, float] = {}
        if ammo:
            streams = self._evidence[side].get(ammo[-1]["id"])
            if streams:
                evidence = dict(streams)

        proposal = TriggerProposal(
            ts=now_ms(),
            idx=idx,
            side=side,
            desirability=desirability,
            detection_ids=detection_ids,
            evidence_snapshot=evidence,
        )
        self.bus.publish(TOPICS.TRIGGER_PROPOSAL, proposal)

        # Post-fire state (v5.0 AI-T2): spend theta_hi worth of desire —
        # NOT the whole account. The old hard zero meant `cooled` was
        # instantly true after every fire, the Schmitt deadband never
        # bound, and the same side could re-fire every ~3 bars. A strong
        # over-threshold desire now leaves a remainder that must itself
        # cool below theta_lo before the refractory releases.
        # v5.1 (T2): the spend is theta_eff — the SAME value the fire
        # comparison used (passed in by _maybe_fire; recomputed only if
        # a caller omitted it).
        theta_here = theta_eff if theta_eff is not None else self._theta_eff()
        self._desire[side] = max(0.0, desirability - theta_here)
        self._ammo[side].clear()
        self._evidence[side].clear()
        self._refractory[side]["refractory_until_ok"] = True
        self._refractory[side]["fire_idx"] = idx
        self.inc_metric(f"proposals_{side}")
        self.record_metric(f"refractory_{side}", 1.0)
        self._record_desire()
        self.log(
            f"PROPOSAL fired: side={side} idx={idx} "
            f"desirability={desirability:.3f} ammo={len(detection_ids)} "
            f"evidence_streams={sorted(evidence)}"
        )

    # ------------------------------------------------------------- helpers

    def _theta_eff(self) -> float:
        """v5.1 (T2): the effective fire threshold = config theta_hi × the
        desire optimizer's learned multiplier.

        Cold = 1.0 → exactly the config value; the band [0.8, 1.25] is
        enforced inside the optimizer and re-clamped here so a buggy
        learner can never escape it. AI-layer failure (or a cold
        optimizer) falls back to the config constant — the AI layer is
        never load-bearing."""
        theta_hi = self._cfg_float("trigger.theta_hi", 0.75)
        if self._desire_optimizer is None:
            return theta_hi
        if safe_call is not None:
            mult = safe_call(lambda: self._desire_optimizer.multiplier(), 1.0)
        else:  # pragma: no cover — safe_call exists whenever the optimizer does
            try:
                mult = float(self._desire_optimizer.multiplier())
            except Exception:
                mult = 1.0
        return theta_hi * max(0.80, min(1.25, float(mult)))

    def _live_focus(self, side: str) -> float:
        """Total focus of the side's live ammunition — the detections
        currently feeding desire. Each round carries the focus it was
        credited with at deposit time (v5.1 quality floor input)."""
        total = 0.0
        for entry in self._ammo[side]:
            try:
                total += float(entry.get("focus", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
        return total

    def _on_gate_closed(self, payload: Any, meta: Dict[str, Any]) -> None:
        """v5.1 (T2): a closed trade is a graded exam for theta. Label the
        outcome (+1 win / -1 loss / 0 scratch, |pnl_r| < 0.05R) and feed
        the desire optimizer; the multiplier it learns rescales theta_hi
        at the NEXT fire decision (cold = 1.0, so a cold optimizer
        changes nothing).

        Guard: only trades opened from Trigger proposals are labeled. In
        this engine every position originates from a TriggerProposal the
        Gatekeeper accepted (the two-key rule), so no extra filtering is
        required — a pnl_r-bearing gate.closed record IS one of ours."""
        if self._desire_optimizer is None:
            return
        raw = (payload.get("pnl_r") if isinstance(payload, dict)
               else getattr(payload, "pnl_r", None))
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return
        pnl_r = float(raw)
        if not math.isfinite(pnl_r):
            return
        label = 0 if abs(pnl_r) < 0.05 else (1 if pnl_r > 0.0 else -1)
        try:
            self._desire_optimizer.observe(label)
            self.record_metric("theta_multiplier", self._desire_optimizer.state())
            self.log(
                f"trade outcome labeled for theta: pnl_r={pnl_r:+.2f} "
                f"label={label:+d} multiplier={self._desire_optimizer.multiplier():.3f}",
                "debug",
            )
        except Exception:
            pass  # the AI layer never breaks the close path

    def _assayer_credit_multiplier(self, side: str) -> float:
        """Value-lens scaling for a desire credit (hot-read from the bus
        history at USE time — deterministic, zero lookahead).

        Reads the LATEST ``assayer.lens`` record. The lens is published on
        the candle chain (the Assayer subscribes to ``candle`` before this
        bot's candle handler) and after every gate.closed — never inside a
        detection publish — so a credit is always priced with a lens from a
        strictly earlier publish chain. No lens yet (engine younger than
        the first cadence tick) → 1.0: exactly the pre-assayer behaviour.
        """
        try:
            rec = self.bus.last(TOPICS.ASSAYER_LENS)
        except Exception:
            return 1.0
        if not rec or not isinstance(rec[3], dict):
            return 1.0
        lens = rec[3]

        def _as_float(v: Any) -> float:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                return 1.0
            return float(v)

        vm = _as_float(lens.get("value_multiplier"))
        sm = _as_float(lens.get(f"{side}_mult"))
        mult = vm * sm
        # v4.1: the clip floor dropped 0.25 -> 0.15 — at the assayer's hard
        # fasting floor (0.30) a cluster of 2-3 detections could still sum
        # past theta_hi and keep bleeding a losing symbol (BTC kept 11
        # losing trades at x0.30 in the 2026-12-10 replay). 0.15 lets a
        # fasting lens actually starve the engine of desire.
        if mult < 0.15:
            return 0.15
        if mult > 1.6:
            return 1.6
        return mult

    def _record_desire(self) -> None:
        """Desire metrics follow every change (contract)."""
        self.record_metric("desire_long", self._desire[LONG])
        self.record_metric("desire_short", self._desire[SHORT])

    def _cfg_float(self, path: str, default: float) -> float:
        """Hot-read a float tunable; fall back to the default on a bad
        patch so one malformed value cannot crash the engine."""
        raw = self.config.get(path, default)
        try:
            return float(raw)
        except (TypeError, ValueError):
            return default

    def _cfg_int(self, path: str, default: int) -> int:
        """Hot-read an int tunable with the same defensive fallback."""
        raw = self.config.get(path, default)
        try:
            return int(raw)
        except (TypeError, ValueError):
            return default
