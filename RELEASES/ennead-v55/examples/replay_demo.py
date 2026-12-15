"""Demo: 800 synthetic bars through the full nine-bot pipeline.

Run from /home/z/my-project:
    python3 ennead/examples/replay_demo.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ennead.core.config import Config
from ennead.data.feed import build_feed
from ennead.engine import EnneadEngine, render_report_fa


def main() -> int:
    config = Config.load(Path(__file__).resolve().parents[1] / "configs" / "default.json")
    feed = build_feed("synthetic", bars=800, seed=7)
    engine = EnneadEngine(config, feed)
    report = engine.run()
    print(render_report_fa(report))
    print("\n─ دفتر نشتی‌ها ─")
    print(report.get("ledger_summary_fa", ""))
    print("\n─ گزارش سلامت ایمنی ─")
    print(report.get("health_summary_fa", ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
