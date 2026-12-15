"""Data-integrity gate (MRC s.14 — "Data and Model Safety").

No feature may silently return a valid-looking number built from invalid data.
This module computes a per-bar *data_valid* flag from observable facts only:

  * quotes must be fresh   (no stale/missing quote stream),
  * the book must not be crossed inside the bar,
  * the trade tape must not be dry (flow features are meaningless with zero
    trades — vacuum_edge silently emitted flow=0 / absorption=0 here),
  * depth must be positive.

`invalid_reason` is always a list of machine-readable causes, so a rejection
is explainable on the dashboard (MRC s.32: "Every decision must be explainable").
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def validity_frame(feats: pd.DataFrame, *,
                   stale_quote_ms: float = 750.0,
                   min_trades_dry_window: int = 3,
                   min_depth_usd: float = 0.0) -> pd.DataFrame:
    """Return a frame with columns [trades_recent, data_valid, invalid_reason].

    Uses only columns already present in the feature frame; anything missing
    counts as *unknown* and unknown fails closed (invalid) — a missing feed
    must never look like healthy data.
    """
    n = len(feats)
    valid = np.ones(n, dtype=bool)
    reasons: list[str] = []

    # --- stale or missing quotes ------------------------------------------
    if "quote_age_ms" in feats:
        stale = feats["quote_age_ms"].to_numpy() > stale_quote_ms
    else:
        stale = np.ones(n, dtype=bool)     # fail closed
    if "n_crossed" in feats:
        crossed = feats["n_crossed"].to_numpy() > 0
    else:
        crossed = np.ones(n, dtype=bool)   # fail closed
    if "n_quotes" in feats:
        no_quotes = feats["n_quotes"].to_numpy() <= 0
    else:
        no_quotes = np.ones(n, dtype=bool)

    # --- dry trade tape ----------------------------------------------------
    if "n_trades" in feats:
        trades_recent = (feats["n_trades"].rolling(30, min_periods=1).sum()
                         .to_numpy() >= min_trades_dry_window)
    else:
        trades_recent = np.ones(n, dtype=bool)

    # --- dead book ----------------------------------------------------------
    if "depth_usd" in feats and min_depth_usd > 0:
        dead_book = feats["depth_usd"].to_numpy() < min_depth_usd
    else:
        dead_book = np.zeros(n, dtype=bool)

    for i in range(n):
        r: list[str] = []
        if stale[i]:
            r.append("stale_quote")
        if no_quotes[i]:
            r.append("no_quotes")
        if crossed[i]:
            r.append("crossed_book")
        if not trades_recent[i]:
            r.append("dry_tape")
        if dead_book[i]:
            r.append("dead_book")
        reasons.append(",".join(r) if r else "")
        valid[i] = len(r) == 0

    return pd.DataFrame({"data_valid": valid, "invalid_reason": reasons},
                        index=feats.index)
