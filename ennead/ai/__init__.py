"""ENNEAD AI layer — compact online-learning primitives (v5.0).

Public surface: EWMA, AdaptiveBand, RingSignificance, safe_call.
See adaptive.py for the design notes. Bots import lazily and always fall
back to config constants when the layer is cold or fails.
"""
from .adaptive import EWMA, AdaptiveBand, RingSignificance, safe_call

__all__ = ["EWMA", "AdaptiveBand", "RingSignificance", "safe_call"]
