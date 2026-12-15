#!/usr/bin/env python3
"""ENNEAD v54 PROBE-PATH validation — honest offline A/B on REAL 1m candles.

Question this harness answers (task 2-c, release v54):
  does the DESIGNED assayer probe path (a) arm at all, (b) arm early enough
  to matter, and (c) convert into entries — under the three gate profiles?

Arms (same engine code; the ONLY difference is the config profile):

  A_v53_probe_starved — live.json.v53-backup verbatim: probe.after_bars=50,
     trigger.theta_hi=0.26 (pin precondition: cadence must step it to the
     0.20 floor first), cadence ON, focus 0.20, z 1.5, edge 0.10, toll 13bps.
     This is the profile that produced the historical probes_used=0 evidence.
  B_v54_br2           — live.json.v54-backup verbatim (the applied v54/BR2):
     probe.after_bars=20, theta_hi=0.10, cadence OFF, focus 0.08, z 0.8,
     edge 0.06, toll 4bps (fee 2 + slip 0, maker), breath 0.12-0.35.
  C_v56_current       — live.json verbatim (v56 = v54 + v55 + v56 tuning):
     probe.after_bars=8 (= horizon_bars = duration_bars), breath floor 0.12,
     the profile running live right now.

Purity: immune.catalog neutralized in every arm (no auto-patches — same
convention as scripts/ennead_v45_validation.py). Journals are written to a
TEMP directory (this harness never touches runs/**). PAPER ONLY, OFFLINE
(cached candles from scripts/v43-validation-data — no network).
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

from ennead.core.config import Config  # noqa: E402
from ennead.core.types import Candle  # noqa: E402
from ennead.engine import EnneadEngine  # noqa: E402

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
BARS = 2000
WARMUP = 350
DATA_DIR = BASE / "scripts" / "v43-validation-data"
OUT = BASE / "RELEASES" / "v54" / "ab_v54_probe.json"
WORK = Path(tempfile.mkdtemp(prefix="ab-v54-probe-"))  # outside runs/**

ARMS = {
    "A_v53_probe_starved": BASE / "ennead" / "configs" / "live.json.v53-backup",
    "B_v54_br2": BASE / "ennead" / "configs" / "live.json.v54-backup",
    "C_v56_current": BASE / "ennead" / "configs" / "live.json",
}


def load_candles(symbol: str) -> List[Candle]:
    cache = DATA_DIR / f"{symbol}_1m.jsonl"
    rows = [json.loads(x) for x in cache.read_text().splitlines() if x.strip()]
    rows = rows[-BARS:]
    return [Candle(idx=i, ts=int(r["ts"]), open=float(r["open"]), high=float(r["high"]),
                   low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]),
                   taker_buy=float(r.get("taker_buy", 0.0)), trades=int(r.get("trades", 0)))
            for i, r in enumerate(rows)]


def replay(symbol: str, candles: List[Candle], arm: str, cfg_path: Path) -> Dict[str, Any]:
    cfg = json.loads(cfg_path.read_text())
    cfg["engine"]["warmup_bars"] = WARMUP
    cfg["immune"]["catalog"] = {}  # A/B purity: no auto-patches in any arm
    jdir = WORK / f"{symbol}-{arm}"
    tf = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(cfg, tf)
    tf.close()
    config = Config.load(Path(tf.name))
    config.set("scribe.journal_dir", str(jdir))
    Path(tf.name).unlink()

    def feed() -> Iterator[Candle]:
        yield from candles

    eng = EnneadEngine(config, feed(), log_tag=f"v54ab:{symbol}:{arm}")
    report = eng.run()
    trades = report["trades"]
    wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
    live_bars = max(1, len(candles) - WARMUP)
    acc = report["account"]
    bots = report["bots"]
    fov_m = bots.get("fovea", {}).get("metrics", {})
    trg_m = bots.get("trigger", {}).get("metrics", {})
    ass_m = bots.get("assayer", {}).get("metrics", {})
    # first probe bar + verdicts from the temp journal (assayer.lens records).
    # the scribe nests journals under session-* subdirectories — glob for them
    first_probe_idx = None
    probe_reasons: List[str] = []
    last_verdict = None
    for jp in sorted(jdir.glob("**/journal.jsonl")):
        with open(jp, errors="replace") as f:
            for line in f:
                if '"assayer.lens"' not in line:
                    continue
                try:
                    p = json.loads(line).get("payload") or {}
                except Exception:
                    continue
                last_verdict = p.get("verdict")
                if p.get("probe"):
                    if first_probe_idx is None:
                        first_probe_idx = p.get("idx")
                    if p.get("probe_reason"):
                        probe_reasons.append(str(p["probe_reason"]))
    pnls = [(t.get("pnl") or 0.0) for t in trades]
    from collections import Counter
    reasons = Counter((t.get("exit_reason") or "?") for t in trades)
    return {
        "symbol": symbol,
        "trades": len(trades),
        "wins": wins,
        "wr": (wins / len(trades)) if trades else None,
        "net": acc["session_pnl"],
        "fees": acc["fees_total"],
        "worst": min(pnls) if pnls else 0.0,
        "best": max(pnls) if pnls else 0.0,
        "avg_r": (sum((t.get("pnl_r") or 0) for t in trades) / len(trades)) if trades else None,
        "tph": len(trades) / (live_bars / 60.0),
        "exit_reasons": dict(reasons),
        "probe": {
            "probes_used": int(ass_m.get("probes_used", 0) or 0),
            "probes_armed_warming": int(ass_m.get("probes_armed_warming", 0) or 0),
            "first_probe_idx": first_probe_idx,
            "first_probe_live_bar": (first_probe_idx - WARMUP) if isinstance(first_probe_idx, int) else None,
            "probe_reasons": sorted(set(probe_reasons)),
            "last_verdict": last_verdict,
        },
        "fovea": {
            "detections": int(fov_m.get("events_long", 0) + fov_m.get("events_short", 0)),
            "vrc_candidates": int(fov_m.get("vrc_candidates", 0)),
            "blocked_cost": int(fov_m.get("vrc_blocked_cost", 0)),
            "blocked_z": int(fov_m.get("vrc_blocked_z", 0)),
            "blocked_edge": int(fov_m.get("vrc_blocked_edge", 0)),
            "blocked_ic": int(fov_m.get("vrc_blocked_ic_dishonest", 0)),
            "shadows_published": int(fov_m.get("shadow_published", 0)),
        },
        "trigger": {
            "proposals": int(trg_m.get("proposals_long", 0) + trg_m.get("proposals_short", 0)),
            "blocked_quality_floor": int(trg_m.get("blocked_quality_floor", 0)),
        },
    }


def main() -> int:
    print(f"ENNEAD v54 PROBE-PATH validation — {BARS} real 1m bars/symbol, "
          f"warmup {WARMUP}, journals -> {WORK}\n")
    results: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for sym in SYMBOLS:
        candles = load_candles(sym)
        print(f"[{sym}] {len(candles)} bars "
              f"({time.strftime('%m-%d %H:%M', time.gmtime(candles[0].ts/1000))} -> "
              f"{time.strftime('%m-%d %H:%M', time.gmtime(candles[-1].ts/1000))} UTC)")
        results[sym] = {arm: replay(sym, candles, arm, path)
                        for arm, path in ARMS.items()}

    print()
    hdr = (f"{'arm/symbol':34s} {'tr':>3} {'WR':>6} {'net$':>9} {'avgR':>7} "
           f"{'det':>4} {'prop':>4} {'probes':>6} {'1stProbe@':>9} {'verdict':>8}")
    print(hdr)
    totals = {arm: {"tr": 0, "wins": 0, "net": 0.0, "fees": 0.0, "det": 0,
                    "prop": 0, "probes": 0, "first": []}
              for arm in ARMS}
    for sym in SYMBOLS:
        for arm in ARMS:
            r = results[sym][arm]
            wr = f"{r['wr']*100:.0f}%" if r["wr"] is not None else "—"
            ar = f"{r['avg_r']:+.2f}" if r["avg_r"] is not None else "—"
            fp = r["probe"]["first_probe_live_bar"]
            fp_s = f"L{fp}" if isinstance(fp, int) else "—"
            print(f"{arm + ' ' + sym:34s} {r['trades']:>3} {wr:>6} {r['net']:>+9.2f} "
                  f"{ar:>7} {r['fovea']['detections']:>4} {r['trigger']['proposals']:>4} "
                  f"{r['probe']['probes_used']:>6} {fp_s:>9} {str(r['probe']['last_verdict']):>8}")
            t = totals[arm]
            t["tr"] += r["trades"]; t["wins"] += r["wins"]; t["net"] += r["net"]
            t["fees"] += r["fees"]; t["det"] += r["fovea"]["detections"]
            t["prop"] += r["trigger"]["proposals"]; t["probes"] += r["probe"]["probes_used"]
            if isinstance(fp, int):
                t["first"].append(fp)
    print()
    for arm, t in totals.items():
        wr = (t["wins"] / t["tr"] * 100) if t["tr"] else 0.0
        first = f"min first-probe at live-bar {min(t['first'])}" if t["first"] else "probes never armed"
        print(f"TOTAL {arm:26s} trades={t['tr']:>3}  WR={wr:5.1f}%  net=${t['net']:+,.2f}  "
              f"fees=${t['fees']:,.2f}  detections={t['det']}  proposals={t['prop']}  "
              f"probes={t['probes']}  ({first})")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    print(f"\nsaved: {OUT}")
    print(f"temp journals (safe to delete): {WORK}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
