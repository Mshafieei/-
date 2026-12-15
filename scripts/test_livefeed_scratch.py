"""Smoke-test the live feed: warm-up burst + one live poll cycle per symbol."""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ennead.data.livefeed import LiveFeed, interval_ms

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]


def drain(feed: LiveFeed, seconds: float) -> int:
    """Iterate the generator for `seconds` wall-clock, then stop it."""
    stop_local = threading.Event()

    def watcher():
        time.sleep(seconds)
        stop_local.set()
        feed.stop_event.set()

    threading.Thread(target=watcher, daemon=True).start()
    n = 0
    try:
        for _candle in feed:
            n += 1
    except StopIteration:
        pass
    return n


def main() -> int:
    for sym in SYMBOLS:
        feed = LiveFeed(sym, warmup=350, poll_secs=3.0)
        t0 = time.time()
        # warm-up only: stop immediately after first burst — poll a tiny bit
        stop_local = threading.Event()

        class _EarlyStop:
            """Wrap the feed so we stop after warm-up + ~8s of live polling."""

        n = drain(feed, 8.0)
        st = feed.stats()
        rows = feed.window_candles(3)
        dt = time.time() - t0
        print(
            f"{sym:9s} bars={st['bars_yielded']:4d} (warmup={st['warmup_bars']}) "
            f"src={st['source']:15s} gaps={st['gaps']} errs={st['fetch_errors']} "
            f"last_close={st['last_close']:.4f} took={dt:.1f}s"
        )
        for r in rows:
            # sanity: OHLC valid + ts on a minute boundary + taker_buy <= volume
            ts, o, h, l, c, v, tb, tr = r
            assert ts % interval_ms("1m") == 0, f"{sym}: ts not on minute boundary: {ts}"
            assert h >= max(o, c) and l <= min(o, c), f"{sym}: invalid OHLC {r}"
            assert 0.0 <= tb <= v + 1e-9, f"{sym}: taker_buy out of range {r}"
            assert v > 0, f"{sym}: zero volume {r}"
        # validate contiguity of yielded idx over the whole window
        hist = feed._history  # noqa: SLF001 — test only
        idxs = [c.idx for c in hist]
        assert idxs == list(range(len(idxs))), f"{sym}: idx not contiguous"
        tss = [c.ts for c in hist]
        assert tss == sorted(tss), f"{sym}: ts not monotonic"
        assert len(set(tss)) == len(tss), f"{sym}: duplicate ts"
    print("\nOK — live feed smoke test passed for all symbols")
    return 0


if __name__ == "__main__":
    sys.exit(main())
