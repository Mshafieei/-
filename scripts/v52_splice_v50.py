#!/usr/bin/env python3
"""Build the /tmp/v52val/roots/v50v staging root for the v5.2 A/B.

A byte-copy of the FROZEN v5.0 release with exactly ONE splice: the BV1
honesty-of-breath veto patched into its bots/breath.py, textually identical
to the v5.2 worktree candidate. The frozen release tree itself is NEVER
touched (copy-then-patch). Arm C50 (this root, veto off) must reproduce
yesterday's v5.0 A0 numbers — that is the splice-integrity check; arm CV0
(the same root with breath.honesty_veto=1) is the discriminating arm.
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

BASE = Path("/home/z/my-project")
V50 = BASE / "ennead" / "RELEASES" / "ennead-v5.0"
ROOT = Path("/tmp/v52val/roots/v50v")
TARGET = ROOT / "ennead"

if not V50.is_dir():
    print(f"frozen v5.0 release missing: {V50}")
    sys.exit(1)

if ROOT.exists():
    shutil.rmtree(ROOT)
ROOT.mkdir(parents=True)
shutil.copytree(V50, TARGET)

bp = TARGET / "bots" / "breath.py"
src = bp.read_text()

ANCHOR = (
    '        pid = f"pos-{idx:06d}"\n'
    "        record = self._compute_brackets(side, ref, idx, pid)\n"
    "        self._provisional[pid] = record"
)
PATCH = (
    '        pid = f"pos-{idx:06d}"\n'
    "        record = self._compute_brackets(side, ref, idx, pid)\n"
    "        # v5.2 candidate splice (BV1 — honesty-of-breath veto):\n"
    "        # textually identical to the v5.2 worktree patch. A forced\n"
    "        # (band-clamped) record is NOT published when the veto is on;\n"
    "        # Gatekeeper then rejects the proposal (missing_brackets).\n"
    "        if record.forced and bool(self._cfg_int(\"breath.honesty_veto\", 0)):\n"
    '            self.inc_metric("breath_vetoes")\n'
    "            self.log(\n"
    '                f"breath veto: {pid} {side} raw breath clamped by band — "\n'
    '                f"no provisional published; gate will reject missing_brackets"\n'
    "            )\n"
    "            return\n"
    "        self._provisional[pid] = record"
)

if ANCHOR not in src:
    print("ANCHOR NOT FOUND in v5.0 breath.py — splice aborted")
    sys.exit(1)
if src.count(ANCHOR) != 1:
    print(f"anchor not unique ({src.count(ANCHOR)} hits) — splice aborted")
    sys.exit(1)
bp.write_text(src.replace(ANCHOR, PATCH, 1))

# metric seed: add breath_vetoes when the v5.0 seed tuple matches
seed_anchor = '            "provisional_count",\n        ):'
seed_new = '            "provisional_count",\n            "breath_vetoes",\n        ):'
text = bp.read_text()
if seed_anchor in text:
    bp.write_text(text.replace(seed_anchor, seed_new, 1))
    print("metric seed patched (breath_vetoes seeded)")
else:
    print("metric seed anchor absent — inc_metric will create the key anyway")

# strip bytecode caches so the patched module is what gets imported
for pycache in TARGET.rglob("__pycache__"):
    shutil.rmtree(pycache)

# verify: compile + veto present + everything else byte-identical
import py_compile

py_compile.compile(str(bp), doraise=True)
assert "honesty_veto" in bp.read_text()

diffed = []
for f in V50.rglob("*"):
    if not f.is_file() or "__pycache__" in f.parts:
        continue
    rel = f.relative_to(V50)
    twin = TARGET / rel
    if not twin.is_file() or f.read_bytes() != twin.read_bytes():
        diffed.append(str(rel))
print("files differing from frozen v5.0:", diffed, "(must be exactly ['bots/breath.py'])")
if diffed != ["bots/breath.py"]:
    sys.exit(1)

h = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()[:12]
print("v5.0 frozen  breath.py:", h(V50 / "bots" / "breath.py"))
print("v50v spliced breath.py:", h(bp))
print("splice root ready:", TARGET)
