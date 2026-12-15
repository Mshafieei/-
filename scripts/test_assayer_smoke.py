#!/usr/bin/env python3
"""Assayer unit smoke — property checks for the tenth faculty (no files kept).

Covers:
  1. wiring: the engine instantiates 10 bots and the lens topic exists
  2. markout math: a +1% move after a LONG detection yields ~+100bps − cost
  3. multiplier bounds: never outside [0.30, 1.35]; neutral before min_samples
  4. feast/fasting direction: paying history raises the multiplier, leaking
     history lowers it below 1.0
  5. trigger integration: desire credit is scaled by the lens (0.15..1.6)
  6. determinism: two identical replays produce identical lens sequences
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

BASE = Path("/home/z/my-project")
sys.path.insert(0, str(BASE))

from ennead.bots.assayer import AssayerBot  # noqa: E402
from ennead.core.config import Config  # noqa: E402
from ennead.core.events import TOPICS, Bus  # noqa: E402
from ennead.core.types import LONG, SHORT, Candle, now_ms  # noqa: E402
from ennead.engine import EnneadEngine  # noqa: E402

PASS = 0
FAIL = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def det(bus: Bus, idx: int, side: str, focus: float, leans: dict | None = None):
    if leans is None:
        leans = {"micro": 1 if side == LONG else -1, "flow": 0, "xtf": 0}
    bus.publish(TOPICS.FOVEA_DETECTION, {
        "id": f"fov-{idx:06d}-{side}", "ts": now_ms(), "idx": idx, "side": side,
        "focus": focus, "coherence": focus, "clarity": 1.0,
        "streams": {"micro": 0.9, "vol": 0.6, "flow": 0.5, "liq": 0.6, "xtf": 0.4},
        "leans": leans, "expires_idx": idx + 6,
    })


def candle(bus: Bus, idx: int, close: float) -> None:
    bus.publish(TOPICS.CANDLE, Candle(
        idx=idx, ts=idx * 60_000, open=close, high=close * 1.001,
        low=close * 0.999, close=close, volume=100.0, taker_buy=50.0, trades=9,
    ))


def main() -> int:
    print("== 1. engine wiring ==")
    cfg = Config.load(str(BASE / "ennead" / "configs" / "live.json"))
    cfg.set("scribe.journal_dir", "/tmp/assayer-smoke-journal")
    feed = iter([Candle(idx=i, ts=i * 60_000, open=100.0, high=100.5, low=99.5,
                        close=100.0, volume=10.0, taker_buy=5.0, trades=5)
                 for i in range(1)])
    eng = EnneadEngine(cfg, feed)
    eng.run()
    check("ten bots wired", len(eng.bots) == 10, f"got {len(eng.bots)}")
    check("assayer in roster", eng.bots[2].name == "assayer")

    print("== 2. markout math ==")
    bus = Bus()
    asr = AssayerBot(bus, Config({}))
    for i in range(10):
        candle(bus, i, 100.0)
    det(bus, 9, LONG, 0.5)                     # detection at bar 9, price 100
    H = 8                                       # horizon default
    for i in range(10, 9 + H + 1):
        candle(bus, i, 101.0 if i >= 9 + H else 100.0)  # +1% at maturity
    asr._mature(9 + H)
    m = list(asr._markouts)
    check("one matured sample", len(m) == 1, f"got {len(m)}")
    expected = (101.0 / 100.0 - 1.0) * 1e4 - 2.0 * (5.0 + 1.5)
    check("markout = +100bps − 13bps cost", m and abs(m[0][0] - expected) < 1e-6,
          f"got {m[0][0] if m else None}, want {expected}")

    print("== 3. multiplier bounds + neutrality ==")
    bus2 = Bus()
    asr2 = AssayerBot(bus2, Config({}))
    for i in range(5):
        candle(bus2, i, 100.0)
    lens = asr2.lens_snapshot()
    check("neutral before min_samples", lens["value_multiplier"] == 1.0,
          f"got {lens['value_multiplier']}")
    # force extreme samples
    asr2._markouts.extend([(500.0, 0.9, LONG, 3)] * 40)
    asr2._trade_rs.extend([3.0] * 20)
    lens = asr2.lens_snapshot()
    check("feast capped at 1.35", lens["value_multiplier"] == 1.35,
          f"got {lens['value_multiplier']}")
    asr2._markouts.clear()
    asr2._markouts.extend([(-500.0, 0.9, LONG, 3)] * 40)
    asr2._trade_rs.clear()
    asr2._trade_rs.extend([-3.0] * 20)
    lens = asr2.lens_snapshot()
    check("fasting floored at 0.30", lens["value_multiplier"] == 0.30,
          f"got {lens['value_multiplier']}")
    check("verdict reflects multiplier", lens["verdict"] == "fasting",
          f"got {lens['verdict']}")

    print("== 4. feast/fasting direction ==")
    asr2._markouts.clear()
    asr2._trade_rs.clear()
    asr2._markouts.extend([(20.0, 0.6, LONG, 3)] * 30)
    asr2._trade_rs.extend([0.4] * 10)
    lens_pay = asr2.lens_snapshot()["value_multiplier"]
    asr2._markouts.clear()
    asr2._trade_rs.clear()
    asr2._markouts.extend([(-20.0, 0.6, LONG, 3)] * 30)
    asr2._trade_rs.extend([-0.4] * 10)
    lens_lose = asr2.lens_snapshot()["value_multiplier"]
    check("paying > 1.0 > leaking", lens_pay > 1.0 > lens_lose,
          f"pay={lens_pay} lose={lens_lose}")

    print("== 5. trigger integration ==")
    from ennead.bots.trigger import TriggerBot
    from ennead.core.types import Detection
    bus3 = Bus()
    cfg3 = Config({"trigger": {"theta_hi": 0.38, "theta_lo": 0.12,
                               "refractory_bars": 2, "decay": 0.88}})
    trig = TriggerBot(bus3, cfg3)
    asr3 = AssayerBot(bus3, Config({}))  # noqa: F841 (wiring side-effect)
    # publish a lens manually, then a detection; the credit must be scaled
    bus3.publish(TOPICS.ASSAYER_LENS, {
        "idx": 5, "value_multiplier": 0.5, "long_mult": 0.8, "short_mult": 1.2,
    })
    bus3.publish(TOPICS.CANDLE, Candle(idx=6, ts=6 * 60_000, open=100, high=100,
                                       low=100, close=100, volume=1, taker_buy=0.5, trades=1))
    trig._idx = 6
    trig._last_processed_idx = 5
    # Trigger only accepts Detection DATACLASS payloads (the bus contract).
    bus3.publish(TOPICS.FOVEA_DETECTION, Detection(
        id="fov-000006-long", ts=now_ms(), idx=6, side=LONG, focus=0.40,
        coherence=0.40, clarity=1.0,
        streams={"micro": 0.9, "vol": 0.6, "flow": 0.5, "liq": 0.6, "xtf": 0.4},
        leans={"micro": 1, "flow": 0, "xtf": 0}, expires_idx=12,
    ))
    d = trig.desire_snapshot()["long"]
    expected_credit = 0.40 * 1.0 * 0.5 * 0.8
    check("desire credit scaled by lens", abs(d - expected_credit) < 1e-9,
          f"got {d}, want {expected_credit}")

    print("== 6. determinism ==")
    def replay_lens() -> list:
        cfg = Config.load(str(BASE / "ennead" / "configs" / "live.json"))
        cfg.set("scribe.journal_dir", "/tmp/assayer-smoke-journal2")
        candles = []
        price = 100.0
        import random
        rng = random.Random(42)
        for i in range(400):
            price *= 1.0 + rng.gauss(0, 0.0012)
            candles.append(Candle(idx=i, ts=i * 60_000, open=price,
                                  high=price * 1.0008, low=price * 0.9992,
                                  close=price, volume=100 + rng.uniform(0, 50),
                                  taker_buy=50 + rng.uniform(-10, 10), trades=12))
        eng = EnneadEngine(cfg, iter(candles))
        eng.run()
        return [(r[3]["idx"], r[3]["value_multiplier"]) for r in eng.bus.history(TOPICS.ASSAYER_LENS)]
    seq1 = replay_lens()
    seq2 = replay_lens()
    check("identical replays -> identical lenses", seq1 == seq2,
          f"{len(seq1)} vs {len(seq2)} lens records")

    print(f"\n{'ALL PASS' if FAIL == 0 else 'FAILURES'}: {PASS} passed, {FAIL} failed")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
