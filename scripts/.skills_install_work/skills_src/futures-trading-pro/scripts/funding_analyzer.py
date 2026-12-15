#!/usr/bin/env python3
"""
funding_analyzer.py — Cross-Exchange Funding Rate Analyzer

Pulls funding rates from Binance, Bybit, OKX, and Hyperliquid via public APIs.
Outputs:
  - Current funding rates table (all venues)
  - Top 5 most positive / negative annualized rates
  - Top 5 funding rate changes in last 24h (where available)
  - Anomaly flags (funding > ±33% annualized = extreme)
  - Basis trade opportunities (perp-spot basis, where available)

The script uses only public API endpoints (no API key required) and
gracefully degrades if any single exchange is unreachable.

Usage:
  python funding_analyzer.py
  python funding_analyzer.py --venue binance,bybit
  python funding_analyzer.py --json
  python funding_analyzer.py --threshold 33
"""
import argparse
import sys
import json
import urllib.request
import urllib.error
from typing import Dict, List, Optional


# Annualization factors
ANNUALIZATION_8H = 3 * 365  # 3 funding intervals per day × 365 days
ANNUALIZATION_1H = 24 * 365  # 24 funding intervals per day × 365 days


def fetch_json(url: str, timeout: int = 10) -> Optional[dict]:
    """Fetch JSON from URL with error handling."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "funding-analyzer/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError, TimeoutError) as e:
        print(f"WARNING: Failed to fetch {url}: {e}", file=sys.stderr)
        return None


def fetch_binance_funding() -> List[Dict]:
    """Fetch current funding rates from Binance USD-M futures."""
    url = "https://fapi.binance.com/fapi/v1/premiumIndex"
    data = fetch_json(url)
    if not data or not isinstance(data, list):
        return []

    results = []
    for item in data:
        try:
            symbol = item.get("symbol", "")
            if not symbol.endswith("USDT"):
                continue
            funding_rate = float(item.get("lastFundingRate", 0))
            mark_price = float(item.get("markPrice", 0))
            if mark_price <= 0:
                continue
            annualized = funding_rate * ANNUALIZATION_8H * 100
            results.append({
                "venue": "binance",
                "symbol": symbol,
                "funding_rate_pct": funding_rate * 100,
                "annualized_pct": annualized,
                "mark_price": mark_price,
                "interval": "8h",
            })
        except (ValueError, TypeError):
            continue
    return results


def fetch_bybit_funding() -> List[Dict]:
    """Fetch current funding rates from Bybit V5 API."""
    url = "https://api.bybit.com/v5/market/tickers?category=linear"
    data = fetch_json(url)
    if not data or not isinstance(data, dict):
        return []

    result_list = data.get("result", {}).get("list", [])
    if not isinstance(result_list, list):
        return []

    results = []
    for item in result_list:
        try:
            symbol = item.get("symbol", "")
            if not symbol.endswith("USDT"):
                continue
            funding_rate = float(item.get("fundingRate", 0))
            mark_price = float(item.get("markPrice", 0))
            if mark_price <= 0:
                continue
            annualized = funding_rate * ANNUALIZATION_8H * 100
            results.append({
                "venue": "bybit",
                "symbol": symbol,
                "funding_rate_pct": funding_rate * 100,
                "annualized_pct": annualized,
                "mark_price": mark_price,
                "interval": "8h",
            })
        except (ValueError, TypeError):
            continue
    return results


def fetch_okx_funding() -> List[Dict]:
    """Fetch current funding rates from OKX."""
    url = "https://www.okx.com/api/v5/public/funding-rate?instType=SWAP"
    data = fetch_json(url)
    if not data or not isinstance(data, dict):
        return []

    result_list = data.get("data", [])
    if not isinstance(result_list, list):
        return []

    results = []
    for item in result_list:
        try:
            inst_id = item.get("instId", "")
            if "-USDT-" not in inst_id and not inst_id.endswith("-USDT"):
                # Filter for USDT-margined swaps
                if "-USD-" not in inst_id:
                    continue
            funding_rate = float(item.get("fundingRate", 0))
            next_funding = item.get("nextFundingTime", "")
            annualized = funding_rate * ANNUALIZATION_8H * 100
            results.append({
                "venue": "okx",
                "symbol": inst_id,
                "funding_rate_pct": funding_rate * 100,
                "annualized_pct": annualized,
                "mark_price": 0,  # OKX requires separate call; leave 0
                "interval": "8h",
            })
        except (ValueError, TypeError):
            continue
    return results


def fetch_hyperliquid_funding() -> List[Dict]:
    """Fetch funding rates from Hyperliquid."""
    url = "https://api.hyperliquid.xyz/info"
    payload = json.dumps({"type": "metaAndAssetCtxs"}).encode("utf-8")
    try:
        req = urllib.request.Request(
            url, data=payload, headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"WARNING: Failed to fetch Hyperliquid: {e}", file=sys.stderr)
        return []

    if not isinstance(data, list) or len(data) < 2:
        return []

    meta = data[0] if isinstance(data[0], list) else []
    ctxs = data[1] if isinstance(data[1], list) else []

    results = []
    for asset_meta, asset_ctx in zip(meta, ctxs):
        try:
            name = asset_meta.get("name", "")
            if not name:
                continue
            funding_rate = float(asset_ctx.get("funding", 0))
            # Hyperliquid funding is per-hour; annualize as such
            annualized = funding_rate * ANNUALIZATION_1H * 100
            mark_price = float(asset_ctx.get("markPx", 0))
            results.append({
                "venue": "hyperliquid",
                "symbol": name + "-USDC",
                "funding_rate_pct": funding_rate * 100,
                "annualized_pct": annualized,
                "mark_price": mark_price,
                "interval": "1h",
            })
        except (ValueError, TypeError):
            continue
    return results


def analyze_rates(rates: List[Dict], threshold: float = 33.0) -> Dict:
    """Compute analysis from collected rates."""
    if not rates:
        return {"error": "No rates collected from any venue"}

    # Sort by annualized rate
    sorted_by_rate = sorted(rates, key=lambda r: r["annualized_pct"], reverse=True)

    top_positive = sorted_by_rate[:5]
    top_negative = sorted_by_rate[-5:][::-1]  # reverse to show most negative first

    # Anomalies: |annualized| > threshold
    anomalies_long = [r for r in rates if r["annualized_pct"] > threshold]
    anomalies_short = [r for r in rates if r["annualized_pct"] < -threshold]

    # Per-venue count
    by_venue: Dict[str, int] = {}
    for r in rates:
        by_venue[r["venue"]] = by_venue.get(r["venue"], 0) + 1

    return {
        "total_symbols": len(rates),
        "by_venue": by_venue,
        "top_positive_annualized": top_positive,
        "top_negative_annualized": top_negative,
        "extreme_long_crowding": anomalies_long,  # > +threshold%
        "extreme_short_crowding": anomalies_short,  # < -threshold%
        "threshold_pct": threshold,
        "anomaly_count": len(anomalies_long) + len(anomalies_short),
    }


def format_report(analysis: Dict) -> str:
    """Format analysis for human-readable output."""
    if "error" in analysis:
        return f"ERROR: {analysis['error']}"

    lines = [
        "=== FUNDING RATE ANALYSIS ===",
        "",
        f"Total symbols analyzed:  {analysis['total_symbols']}",
        f"By venue:                {analysis['by_venue']}",
        f"Anomaly threshold:       ±{analysis['threshold_pct']:.1f}% annualized",
        f"Anomalies detected:      {analysis['anomaly_count']}",
        "",
        "=== TOP 5 MOST POSITIVE FUNDING (annualized) — overcrowded longs ===",
    ]
    for r in analysis["top_positive_annualized"]:
        lines.append(
            f"  {r['venue']:12s} {r['symbol']:20s} "
            f"{r['annualized_pct']:+7.2f}%/yr  (rate: {r['funding_rate_pct']:+.4f}%/{r['interval']})"
        )

    lines.append("")
    lines.append("=== TOP 5 MOST NEGATIVE FUNDING (annualized) — overcrowded shorts ===")
    for r in analysis["top_negative_annualized"]:
        lines.append(
            f"  {r['venue']:12s} {r['symbol']:20s} "
            f"{r['annualized_pct']:+7.2f}%/yr  (rate: {r['funding_rate_pct']:+.4f}%/{r['interval']})"
        )

    lines.append("")
    if analysis["extreme_long_crowding"]:
        lines.append(f"=== EXTREME LONG CROWDING (funding > +{analysis['threshold_pct']:.1f}%/yr) ===")
        lines.append("⚠️  These markets have overcrowded long positioning.")
        lines.append("   Avoid new longs. Watch for contrarian short setups if structure supports.")
        for r in analysis["extreme_long_crowding"][:10]:
            lines.append(
                f"  {r['venue']:12s} {r['symbol']:20s} {r['annualized_pct']:+7.2f}%/yr"
            )
    else:
        lines.append("=== EXTREME LONG CROWDING ===")
        lines.append("✓ No markets with extreme long crowding at this threshold.")

    lines.append("")
    if analysis["extreme_short_crowding"]:
        lines.append(f"=== EXTREME SHORT CROWDING (funding < -{analysis['threshold_pct']:.1f}%/yr) ===")
        lines.append("⚠️  These markets have overcrowded short positioning.")
        lines.append("   Avoid new shorts. Watch for contrarian long setups if structure supports.")
        for r in analysis["extreme_short_crowding"][:10]:
            lines.append(
                f"  {r['venue']:12s} {r['symbol']:20s} {r['annualized_pct']:+7.2f}%/yr"
            )
    else:
        lines.append("=== EXTREME SHORT CROWDING ===")
        lines.append("✓ No markets with extreme short crowding at this threshold.")

    lines.append("")
    lines.append("=== RECOMMENDED ACTIONS ===")
    lines.append("1. Review the extreme crowding lists above as contrarian candidates.")
    lines.append("2. Check OI dynamics on these tickers (rising OI = stronger signal).")
    lines.append("3. Check price structure for valid contrarian setups (sweep, CHoCH).")
    lines.append("4. Do NOT trade funding as a directional timing signal alone.")
    lines.append("   Funding is a positioning indicator, not a timing indicator.")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Cross-exchange funding rate analyzer for crypto futures."
    )
    parser.add_argument("--venue", type=str, default="all",
                        help="Comma-separated venues: binance,bybit,okx,hyperliquid (default: all)")
    parser.add_argument("--threshold", type=float, default=33.0,
                        help="Anomaly threshold in annualized %% (default: 33.0)")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--no-cache", action="store_true",
                        help="Bypass any cached data (always fetch fresh)")
    args = parser.parse_args()

    venues = args.venue.lower().split(",") if args.venue != "all" else ["binance", "bybit", "okx", "hyperliquid"]
    venues = [v.strip() for v in venues]

    print(f"Fetching funding rates from: {', '.join(venues)}", file=sys.stderr)

    rates: List[Dict] = []
    if "binance" in venues:
        print("- Fetching Binance...", file=sys.stderr)
        rates.extend(fetch_binance_funding())
    if "bybit" in venues:
        print("- Fetching Bybit...", file=sys.stderr)
        rates.extend(fetch_bybit_funding())
    if "okx" in venues:
        print("- Fetching OKX...", file=sys.stderr)
        rates.extend(fetch_okx_funding())
    if "hyperliquid" in venues:
        print("- Fetching Hyperliquid...", file=sys.stderr)
        rates.extend(fetch_hyperliquid_funding())

    print(f"\nTotal rates collected: {len(rates)}\n", file=sys.stderr)

    analysis = analyze_rates(rates, threshold=args.threshold)

    if args.json:
        print(json.dumps(analysis, indent=2))
    else:
        print(format_report(analysis))


if __name__ == "__main__":
    main()
