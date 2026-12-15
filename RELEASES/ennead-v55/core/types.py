"""ENNEAD — shared vocabulary (the contract).

Every message that crosses a bot boundary is defined HERE and only here.
Bots must never invent private payload shapes — if a message needs to travel
on the Bus, its dataclass lives in this module.

ENNEAD is a nine-bot crypto-futures-scalping engine:
  Fovea      — detection core (information focus; replaces the concept of "edge")
  Trigger    — entry desire (Schmitt gating)
  Echo       — exit on thesis-decay (information fade, not price levels)
  Breath     — SL/TP brackets from the market's own breathing (ratcheting)
  Gatekeeper — position lifecycle state machine (two-key rule)
  Coroner    — cause-of-death forensics for losing trades
  Immune     — engine health patrol (pathogens / antibodies / inoculation)
  Maestro    — session policy conductor (halts, tilt-guard, patch authority)
  Scribe     — immutable journal of everything (tap on the Bus)
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

# Canonical sides.
LONG = "long"
SHORT = "short"


def now_ms() -> int:
    return int(time.time() * 1000)


# ---------------------------------------------------------------------------
# Market data
# ---------------------------------------------------------------------------

@dataclass
class Candle:
    """One closed bar. `idx` is the deterministic bar index (0-based)."""
    idx: int
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    taker_buy: float = 0.0   # taker buy volume (order-flow proxy)
    trades: int = 0

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Fovea — detection events (the edge-replacement layer)
# ---------------------------------------------------------------------------

@dataclass
class Detection:
    """A moment of focused information. Perishable by design (`expires_idx`)."""
    id: str
    ts: int
    idx: int
    side: str                      # LONG / SHORT
    focus: float                   # coherence x clarity in [0, 1]
    coherence: float               # geometric mean of evidence streams
    clarity: float                 # 1 - normalized Bernoulli entropy of leans
    streams: Dict[str, float]      # evidence strengths per stream, each in [0, 1]
    leans: Dict[str, int]          # per-stream signed lean in {-1, 0, +1}
    expires_idx: int               # TTL in bars; after this the detection is stale

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Trigger — entry desire
# ---------------------------------------------------------------------------

@dataclass
class TriggerProposal:
    """A gated entry desire. Not an order — Gatekeeper decides."""
    ts: int
    idx: int
    side: str
    desirability: float                    # accumulated desire at fire time
    detection_ids: List[str]              # the ammunition that built this desire
    evidence_snapshot: Dict[str, float]   # Fovea streams at fire time

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Echo — exit desire
# ---------------------------------------------------------------------------

@dataclass
class ExitProposal:
    """A qualified exit suggestion. Reason is one of:
    thesis_decay | opposing_focus | silence_timeout"""
    ts: int
    idx: int
    position_id: str
    reason: str
    support: float        # thesis support in [0, 1] at proposal time
    bars_below: int = 0   # TOTAL bars spent below the support threshold
    # v3.0 (AUDIT-4a F5): the deciding bar's close — lets Gatekeeper price
    # the exit at the CURRENT bar instead of its pre-cycle cached close.
    close: Optional[float] = None

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Breath — SL/TP brackets
# ---------------------------------------------------------------------------

@dataclass
class Brackets:
    """Respiratory bracket for one position (or one candidate)."""
    ts: int
    idx: int
    position_id: str
    side: str
    entry: float          # reference price brackets were computed from
    sl: float
    tp: float
    sl_pct: float
    tp_pct: float
    forced: bool = False  # True if clamped to the min/max band
    migrations: int = 0   # ratchet migration count

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BracketHit:
    ts: int
    idx: int
    position_id: str
    kind: str             # "sl" | "tp"
    price: float

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Lifecycle + health
# ---------------------------------------------------------------------------

@dataclass
class Heartbeat:
    bot: str
    ts: int
    idx: int
    status: str                       # "ok" | "degraded" | "halted"
    note: str = ""
    metrics: Dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PositionRecord:
    """Full economics of one position, from open to close."""
    id: str
    side: str
    entry_idx: int
    entry_price: float
    qty: float
    opened_ts: int
    risk_amount: float = 0.0
    thesis_snapshot: Dict[str, float] = field(default_factory=dict)
    brackets: Dict[str, float] = field(default_factory=dict)
    exit_idx: Optional[int] = None
    exit_price: Optional[float] = None
    fees: float = 0.0
    slippage_cost: float = 0.0
    pnl: Optional[float] = None
    pnl_r: Optional[float] = None
    exit_reason: Optional[str] = None   # thesis_decay|opposing_focus|silence_timeout|sl|tp|shock|maestro_force
    exit_detail: Dict[str, Any] = field(default_factory=dict)
    cod: List[str] = field(default_factory=list)
    closed_ts: Optional[int] = None

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class HealthAlert:
    source: str
    ts: int
    idx: int
    pathogen: str
    severity: int                      # 1 (low) .. 5 (critical)
    detail: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Antibody:
    """A proposed (not necessarily applied) fix for a detected pathogen."""
    ts: int
    idx: int
    pathogen: str
    recipe_id: str
    patches: Dict[str, Any] = field(default_factory=dict)   # config path -> value
    rationale: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)
