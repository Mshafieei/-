#!/usr/bin/env python3
"""B4 verification (ENNEAD v5.1) — replay smoke on REAL data.

Per symbol (DOGEUSDT, SOLUSDT — the shock-exit symbols), live.json config,
~500 bars (plus one full 1999-bar SOL run):
  1. no exceptions / bus handler errors during the run;
  2. heartbeats carry the new keys (breath: bracket_learner, shock_mult_eff;
     gatekeeper: risk_multiplier, value_mult_applied);
  3. cold behavior: shock_mult_eff == config 3.0 (direction-aware exits are
     adverse-only, so the learner never raises it);
  4. if any shock exit occurs, the learner received it (alarm count ==
     learner observation count);
  5. GK1/GK2 full wiring: every gate.opened risk_amount equals
     cash_before x base_pct x sizer_mult(labels so far) x value_mult(latest
     fresh lens before the open) — recomputed independently from bus history;
  6. the first open (labels=0, warming lens) sizes at exactly equity x 0.1%.
"""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE))

from ennead.ai.agents import RiskSizer  # independent replayer for the label stream
from ennead.core.config import Config
from ennead.core.types import Candle
from ennead.engine import EnneadEngine

DATA = BASE / "scripts" / "v43-validation-data"
LIVE = json.loads((BASE / "ennead" / "configs" / "live.json").read_text())

FAILURES: List[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    if not cond:
        FAILURES.append(name)


def load(symbol: str, n: int) -> List[Candle]:
    rows = [json.loads(x) for x in (DATA / f"{symbol}_1m.jsonl").read_text().splitlines() if x.strip()]
    rows = rows[-n:]
    return [Candle(idx=i, ts=int(r["ts"]), open=float(r["open"]), high=float(r["high"]),
                   low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]),
                   taker_buy=float(r.get("taker_buy", 0.0)), trades=int(r.get("trades", 0)))
            for i, r in enumerate(rows)]


def replay(symbol: str, bars: int, cfg_overrides: Optional[Dict[str, Any]] = None, tag: str = ""):
    cfg = json.loads(json.dumps(LIVE))
    if cfg_overrides:
        for section, kv in cfg_overrides.items():
            cfg.setdefault(section, {}).update(kv)
    config = Config(cfg)
    config.set("scribe.journal_dir", f"/tmp/b4_runs/{symbol}{tag}")
    candles = load(symbol, bars)

    def feed():
        yield from candles

    err = io.StringIO()
    with redirect_stderr(err):
        eng = EnneadEngine(config, feed(), log_tag=f"b4:{symbol}{tag}")
        report = eng.run()
    return eng, report, err.getvalue()


def verify_symbol(symbol: str, bars: int) -> None:
    print(f"\n=== {symbol} — {bars} real 1m bars, live.json (warmup 350) ===")
    eng, report, errs = replay(symbol, bars)

    # 1) no errors — real crash signatures only. (Log-sink lines like
    # "[tag:maestro] error: cadence pinned..." are OPERATIONAL error-LEVEL
    # logs from other bots, not exceptions.)
    crash_sigs = ("traceback", "[ennead:bus] error", "on_candle error", "uncaught")
    err_lines = [ln for ln in errs.splitlines()
                 if any(sig in ln.lower() for sig in crash_sigs)]
    check(f"{symbol}: no exceptions/handler errors", not err_lines, "; ".join(err_lines[:3]))

    # 2) heartbeat keys
    hbs = eng.bus.history("heartbeat")
    last_breath = next((r[3]["metrics"] for r in reversed(hbs) if r[3].get("bot") == "breath"), None)
    last_gk = next((r[3]["metrics"] for r in reversed(hbs) if r[3].get("bot") == "gatekeeper"), None)
    check(f"{symbol}: breath heartbeat carries bracket_learner",
          last_breath is not None and "bracket_learner" in last_breath,
          "" if last_breath is None else json.dumps(last_breath.get("bracket_learner")))
    check(f"{symbol}: breath heartbeat carries shock_mult_eff",
          last_breath is not None and "shock_mult_eff" in last_breath,
          "" if last_breath is None else str(last_breath.get("shock_mult_eff")))
    check(f"{symbol}: bracket_learner metric is the state dict",
          isinstance((last_breath or {}).get("bracket_learner"), dict),
          json.dumps((last_breath or {}).get("bracket_learner")))
    check(f"{symbol}: gatekeeper heartbeat carries risk_multiplier",
          last_gk is not None and "risk_multiplier" in last_gk,
          "" if last_gk is None else json.dumps(last_gk.get("risk_multiplier")))
    check(f"{symbol}: gatekeeper heartbeat carries value_mult_applied",
          last_gk is not None and "value_mult_applied" in last_gk,
          "" if last_gk is None else str(last_gk.get("value_mult_applied")))

    # 3) cold shock multiplier
    if last_breath is not None:
        eff = last_breath.get("shock_mult_eff")
        check(f"{symbol}: cold shock_mult_eff == config 3.0", eff == 3.0, str(eff))
        st = last_breath.get("bracket_learner") or {}
        ok_keys = isinstance(st, dict) and set(st.keys()) >= {
            "adverse_p88_ewma", "favorable_p80_ewma",
            "shock_on_favorable_rate", "shock_mult_suggested"}
        check(f"{symbol}: learner state keys", ok_keys, json.dumps(st))

    # 4) shock exits -> learner received them
    alarms = [r[3] for r in eng.bus.history("breath.alarm")]
    learner = eng.breath._bracket_learner
    shock_obs = learner._shock_on_favorable.n if learner is not None else -1
    check(f"{symbol}: shock exits ({len(alarms)}) == learner observations ({shock_obs})",
          shock_obs == len(alarms), f"alarms={len(alarms)} learner_n={shock_obs}")

    # BR1 percentile observations — one per bracket cut (proposal / bind /
    # migration). Quiet windows (no proposals) have nothing to observe.
    pct_obs = learner._adverse.n if learner is not None else -1
    n_proposals = len(eng.bus.history("trigger.proposal"))
    if n_proposals == 0:
        check(f"{symbol}: no proposals in window — percentile feed N/A (0 cuts)", True)
    else:
        check(f"{symbol}: learner observed raw percentiles ({pct_obs} cuts, "
              f"{n_proposals} proposals)", pct_obs > 0,
              f"adverse_ewma={learner._adverse.value if learner else None}")
    if pct_obs >= 80:
        st = (last_breath or {}).get("bracket_learner") or {}
        check(f"{symbol}: adverse_p88_ewma warmed (non-None)",
              st.get("adverse_p88_ewma") is not None, json.dumps(st))

    # 5/6) sizing wiring: recompute every open's risk_amount independently
    base_pct = LIVE["gatekeeper"]["risk_per_trade_pct"]
    opens = [(r[0], r[3]) for r in eng.bus.history("gate.opened")]
    closes = [r[3] for r in eng.bus.history("gate.closed")]
    lens_recs = [(r[0], r[3]) for r in eng.bus.history("assayer.lens")]
    sizer = RiskSizer()  # replay the same label stream
    cash = 10000.0
    labels_seen = 0
    first_cold_checked = False
    bad: List[str] = []
    for seq, op in opens:
        vm, lens_idx = 1.0, None
        for lseq, lp in lens_recs:
            if lseq < seq:
                vm, lens_idx = float(lp.get("value_multiplier", 1.0)), int(lp.get("idx", -1))
        if lens_idx is not None and op["entry_idx"] - lens_idx > 60:
            vm = 1.0  # stale lens -> neutral
        mult = sizer.multiplier()  # after labels_seen observations
        expected = cash * (base_pct * mult * min(1.35, max(0.30, vm))) / 100.0
        got = float(op["risk_amount"])
        if abs(expected - got) > 1e-6 * max(1.0, abs(expected)):
            bad.append(f"{op['position_id']}: expected {expected:.6f} got {got:.6f} "
                       f"(mult={mult:.3f} vm={vm:.3f} cash={cash:.2f})")
        if not first_cold_checked and labels_seen == 0 and vm == 1.0:
            check(f"{symbol}: FIRST open cold sizing == equity x {base_pct}% ({expected:.4f})",
                  abs(got - 10000.0 * base_pct / 100.0) < 1e-9,
                  f"risk_amount={got:.6f}")
            first_cold_checked = True
        if labels_seen < len(closes):
            c = closes[labels_seen]
            pnl_r = float(c.get("pnl_r") or 0.0)
            sizer.observe(0 if abs(pnl_r) < 0.05 else (1 if pnl_r > 0 else -1))
            labels_seen += 1
            cash += float(c.get("pnl") or 0.0)
    check(f"{symbol}: every open's risk_amount == cash x pct x sizer_mult x lens_mult",
          not bad, "; ".join(bad[:3]) if bad else f"{len(opens)} opens verified")

    # end-to-end label feed: sizer label count == closed trades
    sizer_labels = eng.gatekeeper._risk_sizer.state()["labels"] if eng.gatekeeper._risk_sizer else -1
    check(f"{symbol}: risk sizer labels ({sizer_labels}) == closed trades ({len(closes)})",
          sizer_labels == len(closes), f"labels={sizer_labels} closes={len(closes)}")

    acc = report["account"]
    print(f"    -> bars={report['session']['bars']} trades={len(report['trades'])} "
          f"shocks={int((last_breath or {}).get('shocks', 0))} "
          f"favorable_shocks={int((last_breath or {}).get('favorable_shocks', 0))} "
          f"pnl={acc['session_pnl']:+.2f} "
          f"risk_multiplier={json.dumps((last_gk or {}).get('risk_multiplier'))}")


verify_symbol("DOGEUSDT", 500)
verify_symbol("SOLUSDT", 500)
verify_symbol("SOLUSDT", 1999)  # longer run: give shock exits a real chance

print("\n" + ("ALL CHECKS PASSED" if not FAILURES else f"FAILURES: {FAILURES}"))
sys.exit(1 if FAILURES else 0)
