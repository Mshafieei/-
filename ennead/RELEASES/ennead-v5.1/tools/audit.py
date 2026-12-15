"""ENNEAD live-readiness audit — the full double-check suite.

Precision pass over the whole engine before dry-live:
  A. structure   — imports, contract (no bot imports a bot), config sanity,
                   core-file integrity against the v1.0 hash registry
  B. determinism — same seed => identical decisions; journal is a faithful
                   replay source (replay == original, trade for trade)
  C. no-lookahead— truncating the future must not change ANY past bus event
  D. money       — cash conservation, fee/slippage accounting, lifecycle
                   uniqueness, hit causality (no same-bar entry hit)
  E. live path   — LiveFeed parsing rules (closed-only, dedupe, gaps,
                   failover), supervisor smoke run on real candles, and
                   state.json schema conformance

Every check prints PASS/FAIL; the run exits non-zero if anything failed.
PAPER ONLY — no orders, public data only, stdlib only.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ennead.bots import breath as breath_mod
from ennead.bots import coroner as coroner_mod
from ennead.bots import echo as echo_mod
from ennead.bots import fovea as fovea_mod
from ennead.bots import gatekeeper as gatekeeper_mod
from ennead.bots import immune as immune_mod
from ennead.bots import maestro as maestro_mod
from ennead.bots import scribe as scribe_mod
from ennead.bots import trigger as trigger_mod
from ennead.core.config import Config
from ennead.core.events import TOPICS
from ennead.data import livefeed as livefeed_mod
from ennead.data.feed import ReplayFeed, SyntheticFeed
from ennead.engine import EnneadEngine

BASE = Path(__file__).resolve().parents[2]
RESULTS: List[Dict[str, Any]] = []


def check(name: str, fn) -> None:
    t0 = time.time()
    try:
        detail = fn()
        RESULTS.append({"name": name, "ok": True, "detail": detail or "",
                        "secs": round(time.time() - t0, 2)})
        print(f"  PASS  {name}" + (f"  — {detail}" if detail else ""))
    except AssertionError as exc:
        RESULTS.append({"name": name, "ok": False, "detail": str(exc),
                        "secs": round(time.time() - t0, 2)})
        print(f"  FAIL  {name}  — {exc}")
    except Exception as exc:  # noqa: BLE001 — audit must capture everything
        RESULTS.append({"name": name, "ok": False, "detail": f"{type(exc).__name__}: {exc}",
                        "secs": round(time.time() - t0, 2)})
        print(f"  ERROR {name}  — {type(exc).__name__}: {exc}")


def _cfg(profile: str = "live.json", journal_dir: str = "runs/audit") -> Config:
    config = Config.load(BASE / "ennead" / "configs" / profile)
    config.set("scribe.journal_dir", journal_dir)
    return config


def _strip_volatile(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Remove wall-clock fields so two runs of the same decisions compare equal."""
    if not isinstance(payload, dict):
        return payload
    volatile = ("ts", "started_ts", "journal_path", "opened_ts", "closed_ts")
    return {k: _strip_volatile(v) if isinstance(v, dict) else v
            for k, v in payload.items() if k not in volatile}


def _occurrence_idx(tname: str, payload: Dict[str, Any]):
    """The bar an event OCCURRED at (its own bar, for the truncation test)."""
    if not isinstance(payload, dict):
        return None
    if tname == TOPICS.GATE_OPENED:
        return payload.get("entry_idx")
    if tname == TOPICS.GATE_CLOSED:
        return payload.get("exit_idx", payload.get("entry_idx"))
    raw = payload.get("idx")
    return raw if isinstance(raw, int) else None


def _bus_events(engine: EnneadEngine, upto_idx: int) -> List[tuple]:
    """All bus records whose OWN bar is <= upto_idx (volatile fields stripped)."""
    out = []
    for topic in [t for t in dir(TOPICS) if not t.startswith("_")]:
        for seq, _ts, tname, payload in engine.bus.history(getattr(TOPICS, topic)):
            idx = _occurrence_idx(tname, payload)
            if isinstance(idx, int) and idx <= upto_idx:
                out.append((tname, json.dumps(_strip_volatile(payload), sort_keys=True, default=str)))
    return sorted(out)


# --------------------------------------------------------------------------- #
# A. structure
# --------------------------------------------------------------------------- #

def a1_imports_and_contract() -> str:
    bots = [fovea_mod, trigger_mod, echo_mod, breath_mod, gatekeeper_mod,
            coroner_mod, immune_mod, maestro_mod, scribe_mod]
    names = {m.__name__.rsplit(".", 1)[-1] for m in bots}
    assert len(names) == 9, f"expected 9 bots, got {names}"
    for m in bots:
        src = Path(m.__file__).read_text(encoding="utf-8")
        for other in names - {m.__name__.rsplit(".", 1)[-1]}:
            assert f"bots.{other}" not in src and f"from .{other}" not in src, \
                f"{m.__name__} imports bot {other} (contract violation)"
    return "9 bots, zero cross-bot imports"


def a2_config_sanity() -> str:
    cfg = _cfg()
    for section in ("engine", "account", "fovea", "assayer", "trigger", "echo", "breath",
                    "gatekeeper", "coroner", "immune", "maestro", "scribe"):
        assert isinstance(cfg.get(section), dict), f"missing config section {section}"
    d1 = cfg.digest()
    assert d1 == cfg.digest(), "digest not stable"
    # v4.4 live profile (VRC-CORE): focus_threshold 0.20 (≈P75 of the REAL
    # VRC-core focus distribution, calibrated 2026-12-11 on 5×2000 fresh 1m
    # bars — runs/vrc/probe2_results.json) with theta_hi 0.26 (≈P95+), so a
    # single very strong detection can fire and a 2-detection cluster
    # (thr + thr*decay = 0.376) clears it comfortably. The probe block must
    # exist and keep the deadlock-escape property: two stacked detections
    # at the fovea threshold, probe-lifted, must still clear the cadence
    # theta floor within the probe window.
    thr = cfg.get("fovea.focus_threshold")
    theta_hi = cfg.get("trigger.theta_hi")
    decay = cfg.get("trigger.decay", 0.88)
    assert thr == 0.20, f"live profile focus_threshold drift: {thr} (expected 0.20)"
    assert thr < theta_hi <= thr * (1.0 + decay), (
        f"theta_hi {theta_hi} must sit in (focus_threshold, focus_threshold*(1+decay)] "
        f"— singles above P95 fire, clusters of two at the threshold must clear it"
    )
    probe = cfg.get("assayer.probe") or {}
    assert isinstance(probe, dict) and probe.get("enabled") is True, "probe block missing/disabled"
    assert probe.get("max_per_session", 0) >= 1, "probe budget must be >= 1"
    floor = cfg.get("maestro.cadence.theta_floor", 0.22)
    lift = probe.get("lift", 1.0)
    assert thr * (1.0 + decay) * lift >= floor - 1e-9, (
        f"probe lift {lift} too weak: two stacked detections at the fovea "
        f"threshold ({thr}*(1+{decay})*{lift}) must stay fireable at the "
        f"theta floor {floor}"
    )
    assert cfg.get("breath.min_tp_pct") >= cfg.get("breath.min_sl_pct", 0.2) * 1.2, \
        "TP floor does not clear 1.2x the SL floor (fee-aware geometry)"
    return f"12 sections, digest {d1}, fee-aware geometry + probe sanity hold"


def a3_core_integrity() -> str:
    reg = {}
    for line in (BASE / "scripts" / "ennead-core-hash.txt").read_text().splitlines():
        if line.strip():
            digest, rel = line.split()
            reg[BASE / rel] = digest
    for path, digest in reg.items():
        got = hashlib.md5(path.read_bytes()).hexdigest()
        assert got == digest, f"{path.name} drifted from the v1.0 registry"
    return f"{len(reg)} registered core files byte-identical to v1.0"


# --------------------------------------------------------------------------- #
# B. determinism + replay fidelity
# --------------------------------------------------------------------------- #

def b1_determinism() -> str:
    def one_full():
        engine = EnneadEngine(_cfg(), SyntheticFeed(bars=400, seed=7))
        rep = engine.run()
        return engine, rep

    e1, r1 = one_full()
    e2, r2 = one_full()
    t1 = [(t["id"], t["side"], round(t["pnl"], 6), t["exit_reason"]) for t in r1["trades"]]
    t2 = [(t["id"], t["side"], round(t["pnl"], 6), t["exit_reason"]) for t in r2["trades"]]
    assert t1 == t2, f"trades diverged between identical runs: {t1} vs {t2}"
    assert r1["ledger"] == r2["ledger"], "coroner ledger diverged"
    m1 = {b.name: {k: v for k, v in b.metrics().items() if isinstance(v, (int, float))}
          for b in e1.bots}
    m2 = {b.name: {k: v for k, v in b.metrics().items() if isinstance(v, (int, float))}
          for b in e2.bots}
    assert m1 == m2, "bot metrics diverged between identical runs"
    return f"two seed-7 runs identical ({len(t1)} trades, all 9 bots' metrics equal)"


def b2_replay_fidelity() -> str:
    # run once on real candles, then replay that run's journal and compare
    feed = livefeed_mod.LiveFeed("BTCUSDT", warmup=600)
    candles, _src = feed._fetch(600)  # noqa: SLF001 — audit harness
    assert len(candles) >= 300, f"only {len(candles)} real bars fetched"
    from ennead.core.types import Candle

    rows = [Candle(idx=i, ts=c.ts, open=c.open, high=c.high, low=c.low, close=c.close,
                   volume=c.volume, taker_buy=c.taker_buy, trades=c.trades)
            for i, c in enumerate(candles)]
    engine = EnneadEngine(_cfg(), iter(rows))
    rep = engine.run()
    journal = Path(engine.scribe.journal_path())

    # rebuild a ReplayFeed-compatible JSONL from the journal's candle records
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as tmp:
        for line in journal.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            if rec.get("topic") == TOPICS.CANDLE:
                p = rec["payload"]
                tmp.write(json.dumps({k: p[k] for k in
                                      ("ts", "open", "high", "low", "close",
                                       "volume", "taker_buy", "trades")}) + "\n")
        tmp_path = tmp.name
    engine2 = EnneadEngine(_cfg(journal_dir="runs/audit"), ReplayFeed(tmp_path))
    rep2 = engine2.run()

    def shape(r):
        return [(t["id"], t["side"], round(t["entry_price"], 6), round(t["exit_price"], 6),
                 round(t["pnl"], 6), t["exit_reason"]) for t in r["trades"]]

    assert shape(rep) == shape(rep2), \
        f"replay diverged:\n{shape(rep)}\nvs\n{shape(rep2)}"
    assert rep["ledger"] == rep2["ledger"], "replay ledger diverged"
    return f"journal replay reproduces all {len(shape(rep))} trades bit-for-bit"


# --------------------------------------------------------------------------- #
# C. no-lookahead (truncation equivalence)
# --------------------------------------------------------------------------- #

def c1_truncation_equivalence() -> str:
    K = 240
    candles = list(SyntheticFeed(bars=400, seed=11))
    full = EnneadEngine(_cfg(), iter(candles))
    full.run()
    trunc = EnneadEngine(_cfg(), iter(candles[: K + 1]))
    trunc.run()
    ev_full = _bus_events(full, K)
    ev_trunc = _bus_events(trunc, K)
    assert len(ev_full) == len(ev_trunc), \
        f"event count diverged: full={len(ev_full)} trunc={len(ev_trunc)}"
    for a, b in zip(ev_full, ev_trunc):
        assert a == b, f"event diverged around {a[0]}: {a[1][:120]} vs {b[1][:120]}"
    return f"{len(ev_full)} events up to bar {K} identical when the future is erased"


# --------------------------------------------------------------------------- #
# D. money + lifecycle invariants
# --------------------------------------------------------------------------- #

def _run_real(sym: str, bars: int = 600):
    feed = livefeed_mod.LiveFeed(sym, warmup=bars)
    candles, _src = feed._fetch(bars)  # noqa: SLF001 — audit harness
    from ennead.core.types import Candle

    rows = [Candle(idx=i, ts=c.ts, open=c.open, high=c.high, low=c.low, close=c.close,
                   volume=c.volume, taker_buy=c.taker_buy, trades=c.trades)
            for i, c in enumerate(candles)]
    engine = EnneadEngine(_cfg(), iter(rows))
    rep = engine.run()
    return engine, rep


def d1_money_conservation() -> str:
    engine, rep = _run_real("BTCUSDT", 600)
    acc = engine.account
    trades = rep["trades"]
    pnl_sum = round(sum(t["pnl"] for t in trades), 6)
    assert round(acc.cash - acc.initial_equity, 6) == pnl_sum, \
        f"cash drift: cash-init={acc.cash - acc.initial_equity:.6f} vs sum(pnl)={pnl_sum:.6f}"
    fees = round(sum(t["fees"] for t in trades), 6)
    assert math.isclose(acc.fees_total, fees, abs_tol=1e-6), "fee accounting drifted"
    slip = round(sum(t["slippage_cost"] for t in trades), 6)
    assert math.isclose(acc.slippage_total, slip, abs_tol=1e-6), "slippage accounting drifted"
    assert acc.cash > 0, "account went negative"
    assert len({t["id"] for t in trades}) == len(trades), "duplicate position ids"
    return (f"{len(trades)} trades: cash==init+Σpnl, fees={fees:.2f}, "
            f"slip={slip:.2f}, ids unique")


def d2_hit_causality_and_coroner() -> str:
    engine, rep = _run_real("ETHUSDT", 600)
    trades = rep["trades"]
    for t in trades:
        if t["exit_reason"] in ("sl", "tp"):
            assert t["exit_idx"] > t["entry_idx"], \
                f"{t['id']}: bracket hit on/before the entry bar (causality break)"
        if (t.get("pnl") or 0) <= 0 and t["exit_reason"] not in ("tp",):
            pass  # losers are certified below
    losers = [t for t in trades if (t.get("pnl") or 0) <= 0]
    certs = engine.coroner.certificates()
    assert len(certs) == len(losers), \
        f"coroner certified {len(certs)} of {len(losers)} losers"
    for cert in certs:
        assert cert["codes"], f"certificate without any CoD code: {cert}"
    opens = engine.bus.counts().get(TOPICS.GATE_OPENED, 0)
    closes = engine.bus.counts().get(TOPICS.GATE_CLOSED, 0)
    # v4.2: a run may legitimately END holding one position (the live
    # supervisor persists it and settles mark-to-market on restore — E6).
    # A REAL leak is opens > closes + (1 if still holding).
    still_open = 1 if engine.account.position is not None else 0
    assert opens == closes + still_open, \
        f"opened={opens} vs closed={closes} + still_open={still_open} (leak)"
    return (f"hits strictly after entry; {len(certs)}/{len(losers)} losers certified "
            f"with codes; opens==closes+open=={opens}=={closes}+{still_open}")


def d3_no_nan_metrics() -> str:
    engine, rep = _run_real("SOLUSDT", 500)
    for bot in engine.bots:
        for key, val in bot.metrics().items():
            if isinstance(val, float):
                assert not math.isnan(val), f"{bot.name}.{key} is NaN"
                assert not math.isinf(val), f"{bot.name}.{key} is inf"
    health = engine.immune.health_report()
    assert not (health.get("alerts") or {}), f"immune alerts on a healthy run: {health['alerts']}"
    return "all 9 bots' float metrics finite; immune alerts empty on healthy run"


# --------------------------------------------------------------------------- #
# E. live path
# --------------------------------------------------------------------------- #

def e1_livefeed_rules() -> str:
    now_ms = int(time.time() * 1000)
    minute = 60_000

    def row(ts, o=100.0, closed_past=True):
        return [ts, str(o), str(o + 1), str(o - 1), str(o), "10", 
                ts + minute - 1 if closed_past else ts + minute + 60_000,
                "0", 5, "6.0", "0", "0"]

    doc = [  # oldest first; 3rd row is still OPEN (future close), 2nd dup of 1st ts
        row(now_ms - 5 * minute),
        row(now_ms - 5 * minute),                      # duplicate open-time
        row(now_ms - 1 * minute, closed_past=False),   # in-progress bar
        row(now_ms - 3 * minute),
    ]
    orig = livefeed_mod._http_get_json
    livefeed_mod._http_get_json = lambda url, timeout: doc  # noqa: E731
    try:
        feed = livefeed_mod.LiveFeed("TESTUSDT", warmup=10)
        candles, src = feed._fetch(10)
    finally:
        livefeed_mod._http_get_json = orig
    # the guarantee lives on the iteration path: _new_closed dedupes both
    # against previously yielded bars AND within the batch
    fresh = feed._new_closed(candles)
    ts_list = [c.ts for c in fresh]
    assert ts_list == sorted(set(ts_list)), f"dedupe/sort failed: {ts_list}"
    assert len(ts_list) == len(set(ts_list)), f"within-batch duplicate leaked: {ts_list}"
    assert all(c.ts + minute <= now_ms + 250 for c in fresh), "an OPEN bar leaked through"
    assert (now_ms - 1 * minute) // minute * minute not in ts_list, "in-progress bar leaked"
    # contiguous idx + gap counting through the emit path
    f2 = livefeed_mod.LiveFeed("TESTUSDT")
    c1 = f2._emit(livefeed_mod.Candle(idx=0, ts=now_ms - 3 * minute, open=1, high=1,
                                      low=1, close=1, volume=1))
    c2 = f2._emit(livefeed_mod.Candle(idx=0, ts=now_ms - minute, open=1, high=1,
                                      low=1, close=1, volume=1))
    assert (c1.idx, c2.idx) == (0, 1), "idx not contiguous"
    assert f2.stats()["gaps"] == 1, f"gap not counted: {f2.stats()}"
    return "closed-only, dedupe, sort, contiguous idx, gap counting all hold"


def e2_supervisor_smoke() -> str:
    state = BASE / "ennead" / "live" / "state-smoke.json"
    if state.exists():
        state.unlink()
    proc = subprocess.run(
        [sys.executable, "-m", "ennead.tools.run_live",
         "--symbols", "BTCUSDT,ETHUSDT", "--warmup", "80",
         "--max-run-secs", "30", "--write-every", "2", "--poll", "5",
         "--state", str(state)],
        cwd=BASE, capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, f"supervisor exited {proc.returncode}: {proc.stderr[-600:]}"
    data = json.loads(state.read_text(encoding="utf-8"))
    assert data["mode"] == "dry-live" and data["symbols"] == ["BTCUSDT", "ETHUSDT"]
    for sym in ("BTCUSDT", "ETHUSDT"):
        blk = data["per_symbol"][sym]
        # warmup N -> N-1..N+ live bars (the newest requested kline may be
        # the still-open bar and is correctly dropped)
        assert blk["bars"] >= 78, f"{sym}: only {blk['bars']} bars"
        assert len(blk["candles"]) >= 78, f"{sym}: candles missing in state"
        assert blk["error"] is None, f"{sym}: runner error {blk['error']}"
        assert blk["alive"] is False, f"{sym}: still marked alive after clean stop"
        assert blk["session_dir"], f"{sym}: no session dir"
        report = Path(blk["session_dir"]) / "report.json"
        assert report.exists(), f"{sym}: session report not written"
    return "2 symbols, warm-up + live bars, clean stop, reports written, state valid"


def e3_state_schema() -> str:
    data = json.loads((BASE / "ennead" / "live" / "state-smoke.json").read_text())
    need_top = {"ts", "mode", "pid", "symbols", "engine_status", "bots",
                "aggregate", "per_symbol", "interval"}
    missing = need_top - set(data)
    assert not missing, f"missing top-level keys: {missing}"
    # v4.0+: the tenth faculty (Assayer) sits in the roster — 10 cards.
    assert len(data["bots"]) == 10, f"bot roster must have 10 cards (got {len(data['bots'])})"
    for sym, blk in data["per_symbol"].items():
        need = {"symbol", "alive", "candles", "account", "position", "gate",
                "fovea", "assayer", "desire", "echo", "ledger", "certificates", "health",
                "signals", "trades", "scribe", "bus_counts", "feed", "session_dir"}
        missing = need - set(blk)
        assert not missing, f"{sym}: missing {missing}"
        for row in blk["candles"]:
            assert len(row) == 8 and row[4] > 0, f"{sym}: bad candle row {row}"
        if blk["position"] is not None:
            for k in ("side", "qty", "entry_price", "mark", "uPnL", "brackets"):
                assert k in blk["position"], f"{sym}: position missing {k}"
    agg = data["aggregate"]
    # v4.2: the fixture mirrors the 5-symbol live fleet ($50k aggregate);
    # assert internal consistency, not a hardcoded fleet size.
    assert agg["symbols_total"] == len(data["symbols"]), \
        f"symbols_total {agg['symbols_total']} != roster {len(data['symbols'])}"
    assert agg["initial_equity"] > 0, f"aggregate wrong: {agg}"
    assert "trades_session" in agg and "trades" in agg, \
        "v4.2 cumulative/session trade tallies missing from aggregate"
    return "state.json conforms to the v4.2 dashboard contract"


# --------------------------------------------------------------------------- #

def main() -> int:
    print("═" * 72)
    print("ENNEAD live-readiness audit — full double-check (paper only)")
    print("═" * 72)
    print("\n[A] structure & integrity")
    check("A1 bot imports + no cross-bot imports", a1_imports_and_contract)
    check("A2 config sanity (live profile)", a2_config_sanity)
    check("A3 core files vs v1.0 hash registry", a3_core_integrity)
    print("\n[B] determinism & replay fidelity")
    check("B1 same-seed determinism (all 9 bots)", b1_determinism)
    check("B2 journal replay reproduces the run", b2_replay_fidelity)
    print("\n[C] no-lookahead")
    check("C1 truncation equivalence (future erased)", c1_truncation_equivalence)
    print("\n[D] money & lifecycle invariants")
    check("D1 cash conservation + fee/slip accounting", d1_money_conservation)
    check("D2 hit causality + coroner certification", d2_hit_causality_and_coroner)
    check("D3 no NaN/inf metrics, immune silent on health", d3_no_nan_metrics)
    print("\n[E] live path")
    check("E1 LiveFeed parsing rules", e1_livefeed_rules)
    check("E2 supervisor smoke (real candles, 30s)", e2_supervisor_smoke)
    check("E3 state.json schema conformance", e3_state_schema)

    failed = [r for r in RESULTS if not r["ok"]]
    print("\n" + "═" * 72)
    print(f"RESULT: {len(RESULTS) - len(failed)}/{len(RESULTS)} passed"
          + (f" — {len(failed)} FAILED" if failed else " — ALL GREEN"))
    for r in failed:
        print(f"  ✗ {r['name']}: {r['detail']}")
    audit_path = BASE / "ennead" / "live" / "audit-report.json"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(json.dumps(
        {"ts": int(time.time() * 1000), "passed": len(RESULTS) - len(failed),
         "total": len(RESULTS), "checks": RESULTS}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(f"audit report: {audit_path}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
