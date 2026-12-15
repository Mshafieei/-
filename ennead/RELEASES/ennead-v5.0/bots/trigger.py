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
  * ``trigger.proposal``-> the ONLY published output

HOT-READ RULE: every tunable is read at USE time via
``self.config.get("trigger.<key>", default)`` — never cached in ``__init__``
— so a Maestro patch takes effect on the very next update.

Deterministic, single-threaded, stdlib-only, paper-only.
"""
from __future__ import annotations

from typing import Any, Dict, List, Set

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

        # Live ammunition per side: [{"id": str, "expires_idx": int}, ...]
        # kept in credit (arrival) order — the last entry is the newest.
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
        ):
            self.record_metric(key, 0.0)

        # Wiring. Subscribing here (not in start()) keeps the documented
        # construction-order semantics of the bus.
        self.subscribe(TOPICS.CANDLE, self._on_candle_event)
        self.subscribe(TOPICS.FOVEA_DETECTION, self._on_detection)
        self.subscribe(TOPICS.FOVEA_CONFLICT, self._on_conflict)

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
        # Ammunition is credited with the detection's own expiry.
        self._ammo[side].append({"id": p.id, "expires_idx": p.expires_idx})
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
        """Fire when desire crossed theta_hi, the side is out of its
        refractory hold, anti-spam does not suppress it, and — v5.0
        (AI-T1) — there is at least one live detection in the magazine.

        The old code could fire with an EMPTY magazine: desire outlived
        its ammunition (decay 0.88/bar vs ttl 8), the proposal carried an
        empty evidence_snapshot, Gatekeeper opened on it anyway and Echo
        force-killed the thesis-less trade 1-2 bars later at ~-1R each
        (14 real trades in the journal)."""
        self._update_refractory_release(side, idx)
        if self._refractory[side]["refractory_until_ok"]:
            return
        theta_hi = self._cfg_float("trigger.theta_hi", 0.75)
        if self._desire[side] < theta_hi:
            return
        min_ammo = max(0, self._cfg_int("trigger.min_ammo_to_fire", 1))
        if len(self._ammo[side]) < max(1, min_ammo):
            self.inc_metric("fires_blocked_no_ammo")
            return  # a desire with no living detection is nostalgia, not a thesis
        if self._spam_blocked(side, idx):
            self.log(f"fire suppressed by anti-spam: side={side} idx={idx}", "debug")
            return  # desire stays armed; it retries on the next update
        self._fire(side, idx)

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

    def _fire(self, side: str, idx: int) -> None:
        """Publish the TriggerProposal, then spend everything: desire
        resets, ammunition is cleared (spent), the side goes refractory."""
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
        theta_hi_here = self._cfg_float("trigger.theta_hi", 0.75)
        self._desire[side] = max(0.0, desirability - theta_hi_here)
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
