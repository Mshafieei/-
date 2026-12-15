#!/usr/bin/env python3
"""
journal_validator.py — Trading Journal Validator

Validates a trading journal entry (JSON or YAML) against the Trader's Journal Schema
defined in references/08-decision-frameworks.md §4.

Required fields (pre-trade):
  trade_id, timestamp_entry, ticker, exchange, side, entry_price, stop_price,
  target_price, position_size, position_notional, leverage, risk_amount, risk_percent,
  r_multiple_target, thesis, setup_type, regime, timeframe, pre_trade_checklist_passed

Required fields (post-trade):
  timestamp_exit, exit_price, exit_reason, pnl_dollars, pnl_percent, r_multiple,
  fees_paid, funding_paid, duration_minutes, mistakes, lessons

Usage:
  python journal_validator.py --entry journal_entry.json
  python journal_validator.py --entry journal_entry.json --strict  # treat warnings as errors
"""
import argparse
import json
import sys
import re
from typing import Dict, List, Tuple


# Required pre-trade fields
REQUIRED_PRE_TRADE = {
    "trade_id": str,
    "timestamp_entry": str,
    "ticker": str,
    "exchange": str,
    "side": str,  # 'long' or 'short'
    "entry_price": (int, float),
    "stop_price": (int, float),
    "target_price": (int, float),
    "position_size": (int, float),
    "position_notional": (int, float),
    "leverage": (int, float),
    "risk_amount": (int, float),
    "risk_percent": (int, float),
    "r_multiple_target": (int, float),
    "thesis": str,
    "setup_type": str,
    "regime": str,
    "timeframe": str,
    "pre_trade_checklist_passed": bool,
}

# Required post-trade fields
REQUIRED_POST_TRADE = {
    "timestamp_exit": str,
    "exit_price": (int, float),
    "exit_reason": str,
    "pnl_dollars": (int, float),
    "pnl_percent": (int, float),
    "r_multiple": (int, float),
    "fees_paid": (int, float),
    "funding_paid": (int, float),
    "duration_minutes": (int, float),
    "mistakes": list,
    "lessons": str,
}

# Optional fields (warned if missing)
OPTIONAL_FIELDS = [
    "funding_rate_at_entry",
    "oi_at_entry",
    "catalysts_next_24h",
    "mood",
    "sleep_hours_last_night",
    "news_events",
    "emotions_during_trade",
    "what_would_you_do_differently",
    "did_you_follow_process",
]

VALID_SIDES = {"long", "short"}
VALID_EXCHANGES = {"binance", "bybit", "okx", "hyperliquid"}
VALID_EXIT_REASONS = {"stop", "target", "manual", "trailing", "liquidation", "other"}

# Common mistakes from references/07-catastrophic-mistakes.md
KNOWN_MISTAKES = {
    "leverage_first_sizing", "no_stop_loss", "averaging_down", "moving_stop",
    "cutting_winners_early", "funding_rate_blindness", "liquidation_cascade_ignorance",
    "correlated_positions", "exchange_risk_concentration", "withdrawal_neglect",
    "identity_attached", "drawdown_denial", "strategy_hopping", "revenge_trading",
    "fomo_entries", "no_journal", "overtrading", "no_catalyst_filter",
    "trading_illiquid_alts", "trading_on_tips", "inadequate_capitalization",
    "no_stop_trading_trigger", "no_mechanics_understanding", "trading_through_exchange_issues",
    "backtest_confusion", "no_trading_plan", "neglecting_self_care",
    "activity_confused_with_productivity", "trading_others_money", "not_quitting",
}


def validate_entry(entry: Dict) -> Tuple[List[str], List[str]]:
    """
    Validate a journal entry.

    Returns:
        (errors, warnings) — list of error messages and warning messages
    """
    errors = []
    warnings = []

    if not isinstance(entry, dict):
        errors.append("Journal entry must be a JSON object")
        return errors, warnings

    # Check if entry has post-trade data (i.e., trade is closed)
    is_closed = "timestamp_exit" in entry

    # Check pre-trade required fields
    for field, expected_type in REQUIRED_PRE_TRADE.items():
        if field not in entry:
            errors.append(f"Missing required pre-trade field: {field}")
        elif not isinstance(entry[field], expected_type):
            actual_type = type(entry[field]).__name__
            expected_type_name = (
                expected_type.__name__ if isinstance(expected_type, type)
                else " or ".join(t.__name__ for t in expected_type)
            )
            errors.append(
                f"Field '{field}' has wrong type: expected {expected_type_name}, got {actual_type}"
            )

    # Check post-trade required fields (only if trade is closed)
    if is_closed:
        for field, expected_type in REQUIRED_POST_TRADE.items():
            if field not in entry:
                errors.append(f"Missing required post-trade field: {field}")
            elif not isinstance(entry[field], expected_type):
                actual_type = type(entry[field]).__name__
                expected_type_name = (
                    expected_type.__name__ if isinstance(expected_type, type)
                    else " or ".join(t.__name__ for t in expected_type)
                )
                errors.append(
                    f"Field '{field}' has wrong type: expected {expected_type_name}, got {actual_type}"
                )

    # Check optional fields
    for field in OPTIONAL_FIELDS:
        if field not in entry:
            warnings.append(f"Missing optional field: {field} (recommended for richer analysis)")

    # Validate specific values
    if "side" in entry and isinstance(entry["side"], str):
        if entry["side"].lower() not in VALID_SIDES:
            errors.append(f"Invalid side: {entry['side']}. Must be one of {VALID_SIDES}")

    if "exchange" in entry and isinstance(entry["exchange"], str):
        if entry["exchange"].lower() not in VALID_EXCHANGES:
            warnings.append(
                f"Unrecognized exchange: {entry['exchange']}. "
                f"Known exchanges: {VALID_EXCHANGES}. "
                f"(May be a valid exchange not in the standard list.)"
            )

    if is_closed and "exit_reason" in entry and isinstance(entry["exit_reason"], str):
        if entry["exit_reason"].lower() not in VALID_EXIT_REASONS:
            errors.append(
                f"Invalid exit_reason: {entry['exit_reason']}. "
                f"Must be one of {VALID_EXIT_REASONS}"
            )

    # Validate mistakes list contains known values
    if "mistakes" in entry and isinstance(entry["mistakes"], list):
        for mistake in entry["mistakes"]:
            if isinstance(mistake, str):
                # Allow either snake_case identifier or free-text description
                snake_case = mistake.lower().replace(" ", "_")
                if snake_case not in KNOWN_MISTAKES and mistake not in KNOWN_MISTAKES:
                    warnings.append(
                        f"Unrecognized mistake identifier: '{mistake}'. "
                        f"See references/07-catastrophic-mistakes.md for known mistakes. "
                        f"(Free-text descriptions are allowed but flagged for review.)"
                    )

    # Cross-field validations
    if is_closed:
        # Check that PnL sign matches R-multiple sign
        if all(f in entry for f in ["pnl_dollars", "r_multiple"]):
            pnl = entry["pnl_dollars"]
            r = entry["r_multiple"]
            if (pnl > 0 and r < 0) or (pnl < 0 and r > 0):
                errors.append(
                    f"Inconsistency: pnl_dollars={pnl} and r_multiple={r} have opposite signs"
                )

        # Check that exit price is on the correct side of entry
        if all(f in entry for f in ["entry_price", "exit_price", "side"]):
            entry_p = entry["entry_price"]
            exit_p = entry["exit_price"]
            side = entry["side"].lower()
            if side == "long" and exit_p < entry_p and entry.get("pnl_dollars", 0) > 0:
                errors.append(
                    f"Inconsistency: long trade with exit ({exit_p}) < entry ({entry_p}) "
                    f"but pnl is positive"
                )
            if side == "short" and exit_p > entry_p and entry.get("pnl_dollars", 0) > 0:
                errors.append(
                    f"Inconsistency: short trade with exit ({exit_p}) > entry ({entry_p}) "
                    f"but pnl is positive"
                )

        # Check that risk percent is reasonable
        if "risk_percent" in entry:
            rp = entry["risk_percent"]
            if rp > 5:
                warnings.append(
                    f"Risk percent {rp}% is high. Standard guideline is 0.5-2%."
                )
            if rp > 10:
                errors.append(
                    f"Risk percent {rp}% is dangerously high. "
                    f"This exceeds prudent limits."
                )

        # Check thesis length
        if "thesis" in entry and isinstance(entry["thesis"], str):
            if len(entry["thesis"]) < 20:
                warnings.append(
                    f"Thesis is very short ({len(entry['thesis'])} chars). "
                    f"A good thesis is at least one full sentence."
                )

        # Check lessons length
        if "lessons" in entry and isinstance(entry["lessons"], str):
            if len(entry["lessons"]) < 10:
                warnings.append(
                    f"Lesson is very short ({len(entry['lessons'])} chars). "
                    f"Take time to articulate what you learned."
                )

    # Validate timestamp format (basic check)
    for ts_field in ["timestamp_entry", "timestamp_exit"]:
        if ts_field in entry and isinstance(entry[ts_field], str):
            # Accept ISO 8601 format
            ts = entry[ts_field]
            if not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", ts):
                warnings.append(
                    f"{ts_field} does not match ISO 8601 format (expected YYYY-MM-DDTHH:MM:SSZ)"
                )

    return errors, warnings


def format_report(entry: Dict, errors: List[str], warnings: List[str]) -> str:
    """Format validation report for human-readable output."""
    trade_id = entry.get("trade_id", "(unknown)")
    is_closed = "timestamp_exit" in entry

    lines = [
        "=== JOURNAL ENTRY VALIDATION REPORT ===",
        "",
        f"Trade ID:    {trade_id}",
        f"Status:      {'CLOSED (post-trade data present)' if is_closed else 'OPEN (pre-trade data only)'}",
        "",
    ]

    if errors:
        lines.append(f"❌ ERRORS ({len(errors)}):")
        for e in errors:
            lines.append(f"   - {e}")
        lines.append("")

    if warnings:
        lines.append(f"⚠️  WARNINGS ({len(warnings)}):")
        for w in warnings:
            lines.append(f"   - {w}")
        lines.append("")

    if not errors and not warnings:
        lines.append("✓ All checks passed. Entry is valid and complete.")
    elif not errors:
        lines.append("✓ No errors. Entry is valid (with optional field warnings).")
    else:
        lines.append("❌ Entry has ERRORS that must be fixed before journaling.")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Validate a trading journal entry against the schema."
    )
    parser.add_argument("--entry", type=str, required=True,
                        help="Path to JSON file with journal entry")
    parser.add_argument("--strict", action="store_true",
                        help="Treat warnings as errors (exit code 1 if any warnings)")
    parser.add_argument("--json", action="store_true",
                        help="Output as JSON instead of human-readable")
    args = parser.parse_args()

    try:
        with open(args.entry, "r") as f:
            entry = json.load(f)
    except (IOError, json.JSONDecodeError) as e:
        print(f"ERROR: Could not load entry: {e}", file=sys.stderr)
        sys.exit(1)

    errors, warnings = validate_entry(entry)

    if args.json:
        output = {
            "trade_id": entry.get("trade_id"),
            "is_closed": "timestamp_exit" in entry,
            "errors": errors,
            "warnings": warnings,
            "valid": len(errors) == 0,
        }
        print(json.dumps(output, indent=2))
    else:
        print(format_report(entry, errors, warnings))

    # Exit code: 0 if valid (no errors), 1 if errors (or warnings in strict mode)
    if errors or (args.strict and warnings):
        sys.exit(1)


if __name__ == "__main__":
    main()
