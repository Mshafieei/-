#!/usr/bin/env python3
"""Audit a JSON config for sensitive-looking leaf paths (names only, values never printed).

Usage: python3 audit_sensitive_paths.py <path.json>
Exit code 0 = clean, 1 = sensitive paths found.
Used by the GitHub-transfer security checklist (see RELEASES + STACK_STATE.md).
"""
import json
import sys

SENSITIVE = ("key", "secret", "token", "pass", "account", "credential", "auth", "apikey")


def walk(obj, path="", hits=None):
    if hits is None:
        hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            walk(v, f"{path}/{k}", hits)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:3]):
            walk(v, f"{path}[{i}]", hits)
    else:
        low = path.lower()
        if any(s in low for s in SENSITIVE):
            hits.append(path)
    return hits


def main():
    if len(sys.argv) != 2:
        print("usage: audit_sensitive_paths.py <path.json>")
        return 2
    with open(sys.argv[1], "r", encoding="utf-8") as fh:
        data = json.load(fh)
    hits = walk(data)
    print(f"SENSITIVE LEAF PATHS: {len(hits)}")
    for h in hits[:25]:
        print(f"  {h}")
    acct = data.get("account") if isinstance(data, dict) else None
    if isinstance(acct, dict):
        print(f"ACCOUNT SUBTREE KEYS: {sorted(acct.keys())}")
    elif acct is not None:
        print("ACCOUNT VALUE TYPE:", type(acct).__name__)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
