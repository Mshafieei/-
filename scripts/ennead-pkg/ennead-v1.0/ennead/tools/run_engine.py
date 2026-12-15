"""ENNEAD CLI — run the paper engine from the command line.

Usage (from /home/z/my-project):
  python3 -m ennead.tools.run_engine --bars 800 --seed 7
  python3 -m ennead.tools.run_engine --feed replay --path ennead/runs/xxx/journal.jsonl
Options:
  --config PATH      config file (default: ennead/configs/default.json)
  --feed KIND        synthetic | replay          (default: synthetic)
  --bars N           synthetic feed length        (default: 800)
  --seed N           synthetic seed               (default: 7)
  --path PATH        replay JSONL file (required with --feed replay)
  --max-bars N       stop early after N bars
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..core.config import Config
from ..data.feed import build_feed
from ..engine import EnneadEngine, render_report_fa


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ennead", description="ENNEAD paper scalping engine")
    parser.add_argument("--config", default="ennead/configs/default.json")
    parser.add_argument("--feed", choices=["synthetic", "replay"], default="synthetic")
    parser.add_argument("--bars", type=int, default=800)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--path", default=None, help="replay JSONL path (with --feed replay)")
    parser.add_argument("--max-bars", type=int, default=None)
    args = parser.parse_args(argv)

    config = Config.load(args.config)
    if args.feed == "replay":
        if not args.path:
            parser.error("--feed replay requires --path")
        feed = build_feed("replay", path=args.path)
    else:
        feed = build_feed("synthetic", bars=args.bars, seed=args.seed)

    engine = EnneadEngine(config, feed)
    report = engine.run(max_bars=args.max_bars)
    print(render_report_fa(report))
    journal = report.get("journal") or {}
    print(f"\nگزارش کامل: {journal.get('path', '-')}/../report.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
