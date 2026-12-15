#!/usr/bin/env python3
"""state-pusher.py — streams the ENNEAD engine state to the public site.

Reads ennead/live/state.json (the REAL engine's state — durable across
sandbox snapshot recycles) and POSTs it (gzip) to the public site's
/api/ingest endpoint, so the «آینه‌ی زنده» always shows the real engine.

Never exits: on network failure it backs off (10s -> 300s) and keeps
retrying; the keeper (cron + stack-reviver + revive_stack.sh) restarts it
if it dies. The engine's own state file is never touched.

Config: scripts/state-pusher.json  {url, token, state_path,
        min_interval_secs, heartbeat_secs, timeout_secs}
Log:    runs/state-pusher.log (auto-rotated at 512 KB, one .1 kept).
"""
from __future__ import annotations

import gzip
import json
import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path("/home/z/my-project")
CFG_PATH = BASE / "scripts" / "state-pusher.json"
LOG_PATH = BASE / "runs" / "state-pusher.log"
LOG_CAP = 512 * 1024


def log(msg: str) -> None:
    line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > LOG_CAP:
            try:
                os.replace(LOG_PATH, LOG_PATH.with_suffix(".log.1"))
            except OSError:
                LOG_PATH.write_text("")
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


TEH_TZ = timezone(timedelta(hours=3, minutes=30))


def day_stats() -> dict:
    """Daily (Tehran-midnight) aggregates from the append-only trade ledgers.

    The engine state has no day anchor; the public dashboard's
    «سود/زیان امروز» card reads aggregate.day_pnl / day_trades / day_fees
    injected here. Synthetic (restart-settlement) entries are excluded."""
    now = datetime.now(TEH_TZ)
    mid_ms = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
    pnl = fees = 0.0
    n = 0
    last_ts = 0
    live_dir = BASE / "runs" / "live"
    if live_dir.is_dir():
        for sym_dir in sorted(live_dir.iterdir()):
            f = sym_dir / "trades.jsonl"
            if not f.is_file():
                continue
            try:
                lines = f.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                try:
                    t = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(t, dict) or t.get("synthetic"):
                    continue
                ts = t.get("closed_ts") or 0
                if ts > last_ts:
                    last_ts = ts
                if ts >= mid_ms:
                    pnl += t.get("pnl") or 0.0
                    fees += t.get("fees") or 0.0
                    n += 1
    return {"day_pnl": round(pnl, 2), "day_trades": n,
            "day_fees": round(fees, 2), "last_trade_ts": last_ts}


def read_state(path: Path) -> bytes:
    """Plain read. NOTE: do NOT flock state.lock — the engine holds it for
    its whole lifetime as the anti-duplicate guard (v4.6 finding: a shared
    lock blocks forever). A torn mid-write read is instead caught by the
    json validation in the loop and retried a few seconds later."""
    with open(path, "rb") as fh:
        return fh.read()


def push(url: str, token: str, raw: bytes, timeout: float) -> dict:
    body = gzip.compress(raw, 6)
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Content-Type": "application/json",
                 "Content-Encoding": "gzip",
                 "X-Ingest-Token": token})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def main() -> None:
    # v2 (sync-outage audit 2026-12-13): a corrupt/unreadable config must
    # not kill the process — under revive that was an instant-death crash
    # loop. Retry until it reads.
    cfg = None
    while cfg is None:
        try:
            c = json.loads(CFG_PATH.read_text(encoding="utf-8"))
            if not (isinstance(c, dict) and c.get("url") and c.get("token")):
                raise ValueError("config missing url/token")
            cfg = c
        except Exception as e:
            log("config unreadable (%s: %s) — retry in 30s"
                % (type(e).__name__, str(e)[:120]))
            time.sleep(30)
    url = cfg["url"]
    token = cfg["token"]
    path = Path(cfg.get("state_path", str(BASE / "ennead" / "live" / "state.json")))
    min_gap = float(cfg.get("min_interval_secs", 8))
    heartbeat = float(cfg.get("heartbeat_secs", 30))
    timeout = float(cfg.get("timeout_secs", 45))

    last_mtime = None
    last_ok = time.time()  # v3: avoid false wedge-suicide right after boot
    stale_logged = False
    backoff = 0.0
    next_allowed = 0.0
    log("pusher up -> %s (state=%s gap=%.0fs hb=%.0fs)" % (url, path, min_gap, heartbeat))

    while True:
        time.sleep(2)
        now = time.time()
        if now < next_allowed:
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            log("state missing — waiting for engine")
            next_allowed = now + 10
            continue
        changed = (mtime != last_mtime)
        # v3 (resilience 3-c P2): never heartbeat a dead engine — a frozen
        # state must make the PUBLIC mirror go stale (honest signal) instead
        # of re-syncing "fresh" with frozen data every 30s.
        engine_stale = (now - mtime) > 180.0
        if engine_stale and not stale_logged:
            log("engine stale (%.0fs) — heartbeat suspended; the mirror will "
                "show its own staleness instead of a lying sync" % (now - mtime))
            stale_logged = True
        elif not engine_stale:
            stale_logged = False
        # v3 (resilience 3-c P3): wedged >15min with a FRESH engine — die so
        # the keeper / revive_stack.sh restarts me (pgrep-only supervision
        # cannot see a hung loop). Never fires while merely suspended.
        if last_ok > 0 and (now - last_ok) > 900.0 and not engine_stale:
            log("no successful push for 900s while engine fresh — pusher "
                "wedged; exiting 1 for supervisor restart")
            raise SystemExit(1)
        hb_due = (now - last_ok) >= heartbeat and not engine_stale
        if not (changed or hb_due):
            continue
        try:
            raw = read_state(path)
            if not raw:
                raise OSError("empty read")
            st = json.loads(raw)  # torn mid-write read? -> failure path, retry ~10s
            if isinstance(st, dict):
                # v3: carry the engine-side age so the mirror can tell
                # "fresh engine" from "frozen data pushed a moment ago".
                st["mirror_state_age_secs"] = round(now - mtime, 1)
                if isinstance(st.get("aggregate"), dict):
                    st["aggregate"].update(day_stats())
                raw = json.dumps(st, ensure_ascii=False).encode("utf-8")
            resp = push(url, token, raw, timeout)
            last_mtime = mtime
            last_ok = time.time()
            backoff = 0.0
            next_allowed = last_ok + min_gap
            log("ok bytes=%d age=%.1fs" % (len(raw), now - mtime))
        except Exception as e:  # noqa: BLE001 — never die on a push error
            # v2 (sync-outage audit): while the engine data is FRESH (mtime
            # changed since the last good push) cap the ladder at 20s — a
            # transient network blip must not impose a minutes-stale mirror.
            # Unchanged data (engine dead/quiet): keep 10s -> 300s.
            cap = 20.0 if changed else 300.0
            backoff = 10.0 if backoff == 0 else min(backoff * 2, cap)
            next_allowed = time.time() + backoff
            log("push failed (%s: %s) — retry in %.0fs"
                % (type(e).__name__, str(e)[:140], backoff))


if __name__ == "__main__":
    main()
