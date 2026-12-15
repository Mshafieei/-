#!/usr/bin/env python3
"""ENNEAD v4.3 arm-D test — same patched engine on REAL 5m candles.

Rationale: on 1m candles the market's natural breathing (P97 adverse ~0.12%)
is THINNER than the 13 bps round-trip toll, so every bracket is forced and
the TP floor is unreachable inside echo's 30-bar hold. On 5m candles the
natural breathing widens ~sqrt(5)x, aligning the bracket band with the
market's real geometry. This script replays the 5m feed through the same
v4.3 engine and compares with the 1m arms from ennead_v43_validation.py.
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List

BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE))

import importlib.util
_spec = importlib.util.spec_from_file_location("v43", BASE / "scripts" / "ennead_v43_validation.py")
_v43 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_v43)  # reuse fetch machinery (page fetcher is generic)

from ennead.core.config import Config  # noqa: E402
from ennead.engine import EnneadEngine  # noqa: E402

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
BARS = 2000
WARMUP = 350
DATA_DIR = BASE / "scripts" / "v43-validation-data"
OUT = BASE / "runs" / "autopsy" / "v43_armD_5m.json"


def fetch_5m(symbol: str, total: int = BARS) -> List:
    cache = DATA_DIR / f"{symbol}_5m.jsonl"
    now = int(time.time() * 1000)
    if cache.exists() and now - int(cache.stat().st_mtime * 1000) < 30 * 60 * 1000:
        rows = [json.loads(x) for x in cache.read_text().splitlines() if x.strip()]
        if len(rows) >= total:
            return _v43._rows_to_candles(rows[-total:])
    rows: List[dict] = []
    end_ms = None
    while len(rows) < total:
        page = _v43._fetch_page(symbol, "5m", 1000, end_ms)
        if not page:
            break
        page = [r for r in page if int(r["ts"]) + 300_000 <= now]
        if not page:
            break
        rows = page + rows
        end_ms = int(page[0]["ts"]) - 300_000
    rows = rows[-total:]
    cache.write_text("\n".join(json.dumps(r) for r in rows))
    return _v43._rows_to_candles(rows)


def replay(symbol: str, candles) -> Dict[str, Any]:
    cfg = json.loads((BASE / "ennead" / "configs" / "live.json").read_text())
    cfg["engine"]["warmup_bars"] = WARMUP
    tf = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(cfg, tf)
    tf.close()
    config = Config.load(Path(tf.name))
    config.set("scribe.journal_dir", f"runs/v43-validation/{symbol}-D_v43_5m")
    eng = EnneadEngine(config, iter(candles), log_tag=f"v43D:{symbol}")
    report = eng.run()
    trades = report["trades"]
    wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
    live_bars = max(1, len(candles) - WARMUP)
    hours = live_bars / 12.0  # 5m bars -> hours
    acc = report["account"]
    gk = report["bots"]["gatekeeper"].get("metrics", {})
    Path(tf.name).unlink()
    pnls = [(t.get("pnl") or 0.0) for t in trades]
    reasons: Dict[str, List] = {}
    for t in trades:
        r = reasons.setdefault(t["exit_reason"], [0, 0.0, 0])
        r[0] += 1
        r[1] += t.get("pnl") or 0.0
        r[2] += 1 if (t.get("pnl") or 0) > 0 else 0
    return {
        "symbol": symbol, "trades": len(trades), "wins": wins,
        "wr": (wins / len(trades)) if trades else None,
        "net": acc["session_pnl"], "fees": acc["fees_total"],
        "worst": min(pnls) if pnls else 0.0,
        "avg_r": (sum((t.get("pnl_r") or 0) for t in trades) / len(trades)) if trades else None,
        "tph": len(trades) / hours,
        "hours": hours,
        "vetoed_cost": int(gk.get("rejected_cost_dominant_bracket", 0.0)),
        "by_reason": {k: {"n": v[0], "pnl": round(v[1], 2), "wins": v[2]}
                      for k, v in sorted(reasons.items())},
    }


def main() -> int:
    results = {}
    for sym in SYMBOLS:
        candles = fetch_5m(sym)
        print(f"[{sym}] {len(candles)} 5m bars "
              f"({time.strftime('%m-%d %H:%M', time.gmtime(candles[0].ts/1000))} -> "
              f"{time.strftime('%m-%d %H:%M', time.gmtime(candles[-1].ts/1000))} UTC)")
        r = replay(sym, candles)
        results[sym] = r
        wr = f"{r['wr']*100:.0f}%" if r["wr"] is not None else "—"
        print(f"   trades={r['trades']} WR={wr} net={r['net']:+.2f} fees={r['fees']:.2f} "
              f"worst={r['worst']:.2f} t/h={r['tph']:.2f} veto={r['vetoed_cost']}")
    tt = sum(r["trades"] for r in results.values())
    tw = sum(r["wins"] for r in results.values())
    tn = sum(r["net"] for r in results.values())
    tf_ = sum(r["fees"] for r in results.values())
    twr = tw / tt * 100 if tt else 0
    print(f"\nTOTAL D_v43_5m  trades={tt}  WR={twr:.1f}%  net=${tn:+,.2f}  fees=${tf_:,.2f}")
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    print(f"saved: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
