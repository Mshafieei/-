#!/usr/bin/env python3
"""Inject daily (Tehran) stats into the staged boot-state.json so a cold-start
cloud instance also renders the daily-PnL card before the first live push."""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "state_pusher", "/home/z/my-project/scripts/state-pusher.py")
sp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sp)

p = Path("/home/z/my-project/.zcode-site/stage/boot-state.json")
st = json.loads(p.read_text(encoding="utf-8"))
if isinstance(st.get("aggregate"), dict):
    stats = sp.day_stats()
    st["aggregate"].update(stats)
    p.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    print("boot-state enriched:", json.dumps(stats))
else:
    raise SystemExit("stage boot-state.json has no aggregate — rebuild stage first")
