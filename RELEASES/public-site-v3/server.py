#!/usr/bin/env python3
"""ENNEAD public always-online dashboard — v2 «آینه‌ی زنده» (stdlib only).

Redesign (2026-12-11, after the $50k/0-trades reset incident): the cloud
instance no longer runs a duplicate engine. The REAL engine lives in the
owner's sandbox (durable state + append-only ledgers, survives snapshot
recycles); scripts/state-pusher.py there streams state.json to this server
every few seconds. This process is a pure viewer:

  POST /api/ingest   — authed by X-Ingest-Token; body = engine state JSON
                       (raw, or Content-Encoding: gzip). Stored atomically
                       in $DATA_DIR and served to visitors.
  GET  /api/state    — latest snapshot + a `_mirror` freshness block.
  GET  /             — single-file Persian RTL dashboard (public/index.html).
  GET  /api/health   — {"status":"live"}.

If the sandbox recycles, this site keeps serving the LAST snapshot (with a
stale indicator); the 5-minute keeper revives the sandbox and the mirror
catches up from the engine's own latest state — nothing ever resets to zero.
PAPER ONLY — no exchange keys, no real orders, no third-party imports.
"""
from __future__ import annotations

import gzip
import hmac
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
PORT = int(os.environ.get("PORT", "3000"))
STATE_PATH = DATA_DIR / "state.json"
# v3: cold-start snapshot baked into the package at deploy time. $DATA_DIR is
# EPHEMERAL on ZCode Sites (lost on every instance recycle), which used to
# leave visitors on an endless "waiting" spinner until the sandbox pusher
# re-ingested. Seeding from the package guarantees there is always *something*
# honest to render, clearly marked stale by its own ts.
BOOT_SNAPSHOT = APP_DIR / "boot-state.json"
TOKEN = os.environ.get("ENNEAD_INGEST_TOKEN", "")
MAX_BODY = 12 * 1024 * 1024
FRESH_SECS = 90

DATA_DIR.mkdir(parents=True, exist_ok=True)

_last_sync_ms = 0
_lock = threading.Lock()


def _atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _snapshot_ts_ms() -> int:
    """Engine ts from the stored snapshot, 0 when unreadable."""
    try:
        st = json.loads(STATE_PATH.read_bytes())
        return int(st.get("ts") or 0) if isinstance(st, dict) else 0
    except (OSError, ValueError, TypeError):
        return 0


def _mirror_block() -> dict:
    # v3: after an instance restart _last_sync_ms is 0 even though a snapshot
    # (possibly just seeded from the package) exists — derive its age from the
    # snapshot's own engine ts so the freshness chip stays meaningful.
    last_ms = _last_sync_ms or _snapshot_ts_ms()
    if not last_ms:
        return {"source": "ennead-sandbox", "last_sync_ms": None,
                "age_secs": None, "fresh": False}
    age = max(0.0, time.time() * 1000 - last_ms) / 1000
    return {"source": "ennead-sandbox", "last_sync_ms": last_ms,
            "age_secs": round(age, 1), "fresh": age < FRESH_SECS,
            "derived": not bool(_last_sync_ms)}


def _seed_boot_snapshot() -> None:
    """Copy the packaged snapshot into empty $DATA_DIR at startup."""
    try:
        if STATE_PATH.exists() or not BOOT_SNAPSHOT.exists():
            return
        data = BOOT_SNAPSHOT.read_bytes()
        json.loads(data)  # validate before trusting it
        _atomic_write(STATE_PATH, data)
        print("[public] seeded cold-start snapshot from package "
              f"(engine ts={_snapshot_ts_ms()}) — stale until the pusher "
              "re-ingests", flush=True)
    except (OSError, ValueError):
        pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # quiet access log
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            fp = APP_DIR / "public" / "index.html"
            body = fp.read_bytes() if fp.exists() else "ENNEAD live mirror".encode()
            self._send(200, body, "text/html; charset=utf-8")
        elif path == "/api/state":
            try:
                snap = STATE_PATH.read_bytes()
                st = json.loads(snap)
                if isinstance(st, dict):
                    st["_mirror"] = _mirror_block()
                    self._json(200, st)
                    return
            except (OSError, ValueError):
                pass
            self._json(200, {"_mirror": _mirror_block(), "status": "waiting",
                             "engine_status": "waiting"})
        elif path == "/api/health":
            self._json(200, {"status": "live"})
        elif path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        global _last_sync_ms
        path = self.path.split("?", 1)[0]
        if path != "/api/ingest":
            self._json(404, {"error": "not found"})
            return
        if not TOKEN:
            self._json(503, {"error": "ingest disabled"})
            return
        supplied = self.headers.get("X-Ingest-Token", "")
        if not hmac.compare_digest(supplied, TOKEN):
            self._json(403, {"error": "forbidden"})
            return
        try:
            n = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            n = 0
        if not 0 < n <= MAX_BODY:
            self._json(400, {"error": "bad length"})
            return
        body = self.rfile.read(n)
        if (self.headers.get("Content-Encoding", "") or "").strip().lower() == "gzip":
            try:
                body = gzip.decompress(body)
            except OSError:
                self._json(400, {"error": "bad gzip"})
                return
        try:
            st = json.loads(body)
            if not isinstance(st, dict) or "symbols" not in st:
                raise ValueError("not an engine state")
        except (ValueError, TypeError):
            self._json(400, {"error": "bad state"})
            return
        with _lock:
            try:
                _atomic_write(STATE_PATH, body)
            except OSError:
                pass  # serve from memory anyway
            _last_sync_ms = int(time.time() * 1000)
        self._json(200, {"ok": True, "bytes": len(body), "ts": _last_sync_ms})


def main() -> None:
    _seed_boot_snapshot()
    httpd = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"[public] ENNEAD v5 live-mirror dashboard on 0.0.0.0:{PORT} "
          f"(paper only, no local engine)", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
