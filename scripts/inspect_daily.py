#!/usr/bin/env python3
"""Find day/daily-related fields anywhere in the live engine state (for a real
'daily PnL' card) + inspect maestro/persist blocks per symbol."""
import json
import urllib.request

URL = "https://ennead-engine-stdz.zai-ai.site/api/state"

st = json.loads(urllib.request.urlopen(URL, timeout=15).read().decode("utf-8"))

day_hits = []

def walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            p = f"{path}.{k}" if path else k
            kl = str(k).lower()
            if any(x in kl for x in ("day", "today", "daily", "midnight", "anchor")):
                day_hits.append((p, v if not isinstance(v, (dict, list)) else json.dumps(v, ensure_ascii=False)[:200]))
            if isinstance(v, (dict, list)) and "candles" not in p and "signals" not in p:
                walk(v, p)
    elif isinstance(o, list) and o and isinstance(o[0], dict):
        # only walk small lists (skip trades/candles bulk)
        if len(o) <= 12:
            for i, it in enumerate(o[:3]):
                walk(it, f"{path}[{i}]")

walk(st)
print("=== DAY-RELATED FIELDS ===")
for p, v in day_hits[:40]:
    print(f"  {p} = {str(v)[:160]}")
if not day_hits:
    print("  (none found)")

print("\n=== PER-SYMBOL BLOCKS ===")
for sym, per in (st.get("per_symbol") or {}).items():
    tr = per.get("trades") or []
    print(f"\n[{sym}] trades={len(tr)} ledger_keys={sorted((per.get('ledger') or {}).keys())[:8]}")
    ma = per.get("maestro") or {}
    print(f"  maestro: {json.dumps(ma, ensure_ascii=False, default=str)[:400]}")
    pe = per.get("persist") or {}
    print(f"  persist: {json.dumps(pe, ensure_ascii=False, default=str)[:300]}")
    acc = per.get("account") or {}
    print(f"  account: {json.dumps(acc, ensure_ascii=False, default=str)[:250]}")
    if tr:
        for t in tr[:3]:
            print(f"  trade: {json.dumps(t, ensure_ascii=False, default=str)[:300]}")

print("\n=== BOTS BLOCK (ids) ===")
print([b.get("id") for b in st.get("bots") or []])
