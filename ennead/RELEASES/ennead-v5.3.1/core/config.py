"""ENNEAD configuration.

One JSON file (configs/*.json). Keys starting with "_" are documentation
("_doc") and are ignored by digest().

The HOT-READ RULE (all bots obey it):
    tunables are read at USE time via cfg.get("section.key", default) —
    never cached in __init__. This is what lets Maestro apply Immune's
    antibody patches mid-session and have them take effect immediately.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class Config:
    def __init__(self, data: dict) -> None:
        self._data = data or {}

    # -- access ---------------------------------------------------------------

    def get(self, path: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, path: str, value: Any) -> None:
        parts = path.split(".")
        node = self._data
        for part in parts[:-1]:
            child = node.setdefault(part, {})
            if not isinstance(child, dict):
                node[part] = {}
                child = node[part]
            node = child
        node[parts[-1]] = value

    def as_dict(self) -> dict:
        return self._data

    # -- identity -------------------------------------------------------------

    @staticmethod
    def _strip_docs(node: Any) -> Any:
        if isinstance(node, dict):
            return {
                k: Config._strip_docs(v)
                for k, v in node.items()
                if not k.startswith("_")
            }
        return node

    def digest(self) -> str:
        """Stable identity of the LIVE config (docs stripped). Maestro logs this
        on session_start and after every applied patch."""
        blob = json.dumps(Config._strip_docs(self._data), sort_keys=True)
        return hashlib.sha1(blob.encode()).hexdigest()[:12]

    # -- loading ---------------------------------------------------------------

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        with open(path, "r", encoding="utf-8") as fh:
            return cls(json.load(fh))

    @classmethod
    def empty(cls) -> "Config":
        return cls({})
