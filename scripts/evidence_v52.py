#!/usr/bin/env python3
"""v5.2 pre-flight evidence pack.

Three questions, one compact report:
  1. SOL calibration_death (CoD-191) — what exactly is pinned, for how long,
     and is it a tape-reproducible property (honest silence) or a live-feed
     artifact?  -> live state metrics + v51 replay per-run metrics.
  2. Always-forced brackets — how often does the market's RAW breath fall
     outside the live band, per symbol, on BOTH real windows, and what band
     would the market demand (p10/p50/p90 of raw percentiles)?
  3. Live journals — newest session per symbol: proposals, published
     brackets, forced share, gate rejections by reason, cod_191 certificates.

Read-only. Never touches live.json, state, or ledgers.
"""
from __future__ import annotations

import glob
import hashlib
import json
import math
import os
import time
from pathlib import Path

BASE = Path("/home/z/my-project")
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]

# live.json breath band (READ from the file, not hard-coded assumptions)
LIVE_JSON = BASE / "ennead" / "configs" / "live.json"
_cfg = json.loads(LIVE_JSON.read_text())
B = _cfg.get("breath", {})
BAND = (B.get("min_sl_pct", 0.38), B.get("max_sl_pct", 0.70),
        B.get("min_tp_pct", 0.50), B.get("max_tp_pct", 0.85))
AP, FP = B.get("adverse_p", 88), B.get("favorable_p", 80)
PAD, TRIM = B.get("adverse_pad", 1.05), B.get("favorable_trim", 0.95)
WIN = B.get("window", 40)


def pctl(vals, p):
    if not vals:
        return 0.0
    s = sorted(vals)
    if len(s) == 1:
        return s[0]
    if p <= 0:
        return s[0]
    if p >= 100:
        return s[-1]
    r = (len(s) - 1) * p / 100.0
    lo, hi = int(math.floor(r)), int(math.ceil(r))
    return s[lo] if lo == hi else s[lo] + (s[hi] - s[lo]) * (r - lo)


def r4(x):
    try:
        return round(float(x), 4)
    except Exception:
        return x


print("=" * 78)
print("0) CODE TREE IDENTITY (worktree vs v5.1 release)")
for rel in ["ennead/bots/breath.py", "ennead/bots/fovea.py", "ennead/engine.py"]:
    a = BASE / rel
    b = BASE / "ennead" / "RELEASES" / "ennead-v5.1" / rel.split("ennead/", 1)[1]
    ha = hashlib.sha256(a.read_bytes()).hexdigest()[:12] if a.exists() else "MISSING"
    hb = hashlib.sha256(b.read_bytes()).hexdigest()[:12] if b.exists() else "MISSING"
    print(f"  {rel:34s} worktree={ha} v5.1rel={hb} {'SAME' if ha == hb else 'DIFF'}")

print("=" * 78)
print("1) LIVE ENGINE HEALTH")
try:
    st = json.loads((BASE / "ennead" / "live" / "state.json").read_text())
    age = (time.time() * 1000 - float(st.get("ts", 0))) / 1000.0
    print(f"  status={st.get('engine_status')} pid={st.get('pid')} "
          f"uptime={st.get('uptime_secs')}s state_age={age:.0f}s")
    agg = st.get("aggregate", {})
    print(f"  equity={agg.get('equity')} pnl={agg.get('pnl')} "
          f"trades={agg.get('trades')} (session={agg.get('trades_session')}) "
          f"W/L={agg.get('wins')}/{agg.get('losses')} fees={agg.get('fees_total')}")
except Exception as e:
    print(f"  state read failed: {e}")

print("=" * 78)
print("2) PER-SYMBOL LIVE METRICS (fovea calibration / coroner-191 / breath / gate)")
try:
    ps = st.get("per_symbol", {})
    for sym in SYMBOLS:
        d = ps.get(sym, {}) or {}
        bm = d.get("bot_metrics", {}) or {}
        fov = bm.get("fovea", {}) or {}
        cor = bm.get("coroner", {}) or {}
        brt = bm.get("breath", {}) or {}
        gk = bm.get("gatekeeper", {}) or {}
        mas = bm.get("maestro", {}) or {}
        calkeys = {k: r4(v) for k, v in fov.items()
                   if ("cal" in k.lower() or "scale" in k.lower())
                   and not isinstance(v, (dict, list))}
        learner = fov.get("scale_learner") or {}
        if isinstance(learner, dict):
            learner = {k: r4(v) for k, v in learner.items()
                       if not isinstance(v, (dict, list))}
        c19x = {k: r4(v) for k, v in cor.items() if "190" in k or "191" in k}
        rej = {k: v for k, v in gk.items() if "rejected" in k}
        brt_s = {k: r4(v) for k, v in brt.items()
                 if k in ("forced_brackets", "brackets_live", "sl_hits",
                          "tp_hits", "shocks", "migrations", "provisional_count")}
        print(f"\n  -- {sym}")
        print(f"     fovea cal/scale : {json.dumps(calkeys, default=str)}")
        print(f"     scale_learner   : {json.dumps(learner, default=str)[:260]}")
        print(f"     coroner 190/191 : {json.dumps(c19x, default=str)}")
        print(f"     breath          : {json.dumps(brt_s, default=str)}")
        print(f"     gate rejections : {json.dumps(rej, default=str)}")
        print(f"     maestro         : halted={mas.get('halted')} "
              f"trades={mas.get('trades')} consec={mas.get('consec_losses')} "
              f"patches={mas.get('patches_applied')}/{mas.get('patches_pending')}")
except Exception as e:
    print(f"  per-symbol extraction failed: {e}")

print("=" * 78)
print("3) LIVE JOURNALS — newest session per symbol")
for sym in SYMBOLS:
    try:
        dirs = sorted(d for d in glob.glob(str(BASE / f"runs/live/{sym}/session-*"))
                      if os.path.isdir(d))
        if not dirs:
            print(f"  {sym}: no live session dirs")
            continue
        newest = dirs[-1]
        counts, forced_pub, total_pub, rej_reasons = {}, 0, 0, {}
        for jf in glob.glob(newest + "/journal.jsonl"):
            with open(jf) as fh:
                for line in fh:
                    try:
                        ev = json.loads(line)
                    except Exception:
                        continue
                    topic = ev.get("topic") or ev.get("event") or "?"
                    counts[topic] = counts.get(topic, 0) + 1
                    pl = ev.get("payload") or ev.get("data") or {}
                    if topic == "breath.brackets":
                        total_pub += 1
                        if pl.get("forced"):
                            forced_pub += 1
                    if topic == "gate.rejected":
                        rr = pl.get("reason") or "?"
                        rej_reasons[rr] = rej_reasons.get(rr, 0) + 1
        name = os.path.basename(newest)
        mtime_age = (time.time() - os.path.getmtime(newest)) / 60.0
        print(f"  {sym} [{name}] age={mtime_age:.0f}min: "
              f"proposals={counts.get('trigger.proposal', 0)} "
              f"breath_pub={total_pub} forced={forced_pub} "
              f"opened={counts.get('gate.opened', 0)} "
              f"closed={counts.get('gate.closed', 0)} "
              f"cod={counts.get('coroner.cod', 0)} "
              f"rejections={json.dumps(rej_reasons)}")
    except Exception as e:
        print(f"  {sym}: journal scan failed: {e}")

print("=" * 78)
print("4) MARKET'S DEMANDED BAND — raw breath percentiles on BOTH real windows")
print(f"   (live band: SL[{BAND[0]},{BAND[1]}]% TP[{BAND[2]},{BAND[3]}]% | "
      f"adverse_p={AP} favorable_p={FP} pad={PAD} trim={TRIM} window={WIN})")
WINDOWS = {"v43-charter": BASE / "scripts" / "v43-validation-data",
           "v4-losses": BASE / "scripts" / "v4-validation-data"}
for wname, wdir in WINDOWS.items():
    print(f"\n  window {wname}:")
    for sym in SYMBOLS:
        try:
            rows = [json.loads(x) for x in
                    (wdir / f"{sym}_1m.jsonl").read_text().splitlines() if x.strip()]
        except Exception as e:
            print(f"    {sym}: tape read failed: {e}")
            continue
        raw_sls, raw_tps = [], []
        for i in range(WIN, len(rows)):
            win = rows[i - WIN:i]
            cl = [float(r["close"]) for r in win]
            # pool BOTH side conventions (long: close-low / short: high-close)
            adv = [(c - float(r["low"])) / c * 100.0 for c, r in zip(cl, win)]
            adv += [(float(r["high"]) - c) / c * 100.0 for c, r in zip(cl, win)]
            fav = [(float(r["high"]) - c) / c * 100.0 for c, r in zip(cl, win)]
            fav += [(c - float(r["low"])) / c * 100.0 for c, r in zip(cl, win)]
            raw_sls.append(pctl(adv, AP) * PAD)
            raw_tps.append(pctl(fav, FP) * TRIM)
        if not raw_sls:
            continue
        out_sl = 100.0 * sum(1 for v in raw_sls if v < BAND[0] or v > BAND[1]) / len(raw_sls)
        out_tp = 100.0 * sum(1 for v in raw_tps if v < BAND[2] or v > BAND[3]) / len(raw_tps)
        below_sl = 100.0 * sum(1 for v in raw_sls if v < BAND[0]) / len(raw_sls)
        above_sl = 100.0 * sum(1 for v in raw_sls if v > BAND[1]) / len(raw_sls)
        below_tp = 100.0 * sum(1 for v in raw_tps if v < BAND[2]) / len(raw_tps)
        above_tp = 100.0 * sum(1 for v in raw_tps if v > BAND[3]) / len(raw_tps)
        print(f"    {sym:8s} rawSL p10/50/90 = "
              f"{pctl(raw_sls,10):.3f}/{pctl(raw_sls,50):.3f}/{pctl(raw_sls,90):.3f}% "
              f"(out {out_sl:.0f}%: <min {below_sl:.0f}% >max {above_sl:.0f}%) | "
              f"rawTP p10/50/90 = "
              f"{pctl(raw_tps,10):.3f}/{pctl(raw_tps,50):.3f}/{pctl(raw_tps,90):.3f}% "
              f"(out {out_tp:.0f}%: <min {below_tp:.0f}% >max {above_tp:.0f}%)")

print("=" * 78)
print("5) v51 REPLAY PER-RUN — SOL (is calibration_death tape-reproducible?)")
try:
    v51 = json.loads((BASE / "scripts" / "v51-validation-results.json").read_text())
    for window in ["per_run", "supplementary_v4_window"]:
        block = v51.get(window) or {}
        for arm in ["A0", "B0"]:
            run = (block.get(arm) or {}).get("SOLUSDT") or {}
            if run:
                print(f"  {window:26s} {arm}: trades={run.get('trades')} "
                      f"net={run.get('net_pnl')} det={run.get('detections')} "
                      f"icBlk={run.get('blocked_ic_dishonest')} "
                      f"cod190={run.get('cod_190')} cod191={run.get('cod_191')} "
                      f"rescales={run.get('scale_rescales')} "
                      f"scale_end={run.get('scale_eff_bps_end')}")
except Exception as e:
    print(f"  v51 results read failed: {e}")

print("=" * 78)
print("6) SIX-LOSSES AUTOPSY RECAP (live ledger, Dec 10-11)")
try:
    aud = json.loads((BASE / "download" / "ENNEAD-six-losses-autopsy.json").read_text())
    s = aud.get("stats", {})
    print(f"  n={s.get('n')} losses={s.get('losses')} wins={s.get('wins')} "
          f"net={s.get('net_pnl')} avg_loss_r={s.get('avg_loss_r')} "
          f"tp_hits={s.get('tp_hits')} forced_brackets={s.get('forced_brackets')}")
    print(f"  primary CoD: {s.get('primary_cod_counts')} | "
          f"all CoD: {s.get('all_cod_counts')}")
except Exception as e:
    print(f"  autopsy read failed: {e}")
print("=" * 78)
print("evidence pack complete")
