"""ENNEAD — a nine-bot crypto-futures-scalping engine.

Single-threaded deterministic event bus, stdlib-only, paper account only.
See README.md for the full map.
"""

__version__ = "1.0.0"

from .core.config import Config  # noqa: F401
from .core.events import Bus, TOPICS  # noqa: F401
from .core.types import (  # noqa: F401
    Antibody, Brackets, BracketHit, Candle, Detection, ExitProposal,
    HealthAlert, Heartbeat, LONG, PositionRecord, SHORT, TriggerProposal,
)
