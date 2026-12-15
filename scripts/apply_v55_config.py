#!/usr/bin/env python3
"""Apply v55 candidate config on top of v54 (breath band honesty fix).

Changes (all config-only, A/B-gated before engine restart):
  1. breath.min_sl_pct 0.12 -> 0.10   (measured 1m breath: BTC raw SL ~0.08%,
     SOL ~0.13% in-band; the 0.12 floor force-clamped every bracket ->
     honesty_veto -> gatekeeper missing_brackets = THE zero-trade wall)
  2. breath.min_tp_pct 0.10 -> 0.06   (SOL raw TP 0.082% < 0.10 floor -> forced)
  3. immune.catalog.cod_103.patches breath keys aligned to the new geometry
     (stale 0.38/0.7 antibody would re-silence the engine if it ever fired)
  4. assayer.probe.after_bars 20 -> 12 (short live sessions rarely reach 20
     quiet bars; probes are the sanctioned silence-breaker)
  5. account._doc refreshed (was claiming the old 13bps taker toll)

Safety: writes atomically, validates by reloading, never touches ledgers.
Revert: cp ennead/configs/live.json.v54-backup ennead/configs/live.json
"""
import json
import os
import shutil
import sys
import tempfile
import time

CFG = "/home/z/my-project/ennead/configs/live.json"
BAK = CFG + ".v54-backup"

NEW_GEO = {"min_sl_pct": 0.10, "max_sl_pct": 0.35,
           "min_tp_pct": 0.06, "max_tp_pct": 0.30}


def main() -> int:
    with open(CFG, encoding="utf-8") as f:
        d = json.load(f)
    changes = []

    breath = d.get("breath")
    if isinstance(breath, dict):
        for key, want in (("min_sl_pct", 0.10), ("min_tp_pct", 0.06)):
            if key in breath and breath[key] != want:
                changes.append(("breath." + key, breath[key], want))
                breath[key] = want

    catalog = (d.get("immune") or {}).get("catalog") or {}
    cod103 = catalog.get("cod_103") or {}
    patches = cod103.get("patches")
    if isinstance(patches, dict):
        for k in list(patches):
            for geo, val in NEW_GEO.items():
                if k.endswith(geo) and patches[k] != val:
                    changes.append(
                        ("immune.catalog.cod_103.patches." + k,
                         patches[k], val))
                    patches[k] = val

    probe = (d.get("assayer") or {}).get("probe")
    if isinstance(probe, dict) and "after_bars" in probe \
            and probe["after_bars"] != 12:
        changes.append(("assayer.probe.after_bars", probe["after_bars"], 12))
        probe["after_bars"] = 12

    acct = d.get("account")
    if isinstance(acct, dict):
        newdoc = ("Paper account v54+: fee_bps=2 (maker) + slippage_bps=0 "
                  "-> 4bps round trip; BR2 profile blessed by A/B in "
                  "ennead/RELEASES/runs/ab-gates-20261214/results/")
        if acct.get("_doc") != newdoc:
            changes.append(("account._doc", "(stale 13bps text)", "(refreshed)"))
            acct["_doc"] = newdoc

    if not changes:
        print("apply_v55: nothing to change (already applied?)")
        return 0

    if not os.path.exists(BAK):
        shutil.copy2(CFG, BAK)
        print("apply_v55: safety backup written ->", BAK)

    d["_v55"] = {
        "applied_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "changes": [{"key": k, "before": repr(b), "after": repr(a)}
                    for k, b, a in changes],
        "note": ("breath band honesty fix (agent 1-a F1); A/B-gated via "
                 "scripts/ennead_v45_validation.py baseline vs F1 arm; "
                 "revert = cp live.json.v54-backup live.json"),
    }

    tmp = tempfile.NamedTemporaryFile(
        "w", dir=os.path.dirname(CFG), delete=False, encoding="utf-8")
    json.dump(d, tmp, ensure_ascii=False, indent=2)
    tmp.write("\n")
    tmp.close()
    os.replace(tmp.name, CFG)

    with open(CFG, encoding="utf-8") as f:
        json.load(f)  # validate round-trip
    print("apply_v55: %d change(s) applied + validated:" % len(changes))
    for k, b, a in changes:
        print("  %s: %r -> %r" % (k, b, a))
    return 0


if __name__ == "__main__":
    sys.exit(main())
