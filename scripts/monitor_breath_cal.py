#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ENNEAD v5.2 live monitor — honesty-of-breath veto + fleet calibration.

Watches two things, read-only:
  1. breath_vetoes (v5.2 BV1) — forced provisionals refused publication.
     First fire = first prevented geometric loss.
  2. Fleet calibration (fovea vrc_cal_ratio / vrc_cal_n) — is the 1m
     regime's predictor anti-correlated (negative ratio), and is it STABLE
     (persistently negative with growing n)? Stability is the criterion
     that generalizes the CoD-191 honest-silence adjudication fleet-wide.

Sources:
  ennead/live/state.json                     — current metrics (bot_metrics)
  ennead/live/engine.log                     — veto lines, cod_191, warnings
  runs/live/<SYM>/session-*/journal.jsonl    — heartbeat time series + events
  scripts/.breath_cal_history.jsonl          — appended snapshot per run

Modes:
  default  full Persian report
  --line   one Persian line (for cron); prefixed ALERT: on new events

Never touches live.json, engine state, or trade logic.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import time
from datetime import datetime, timedelta, timezone

ROOT = "/home/z/my-project"
STATE = os.path.join(ROOT, "ennead/live/state.json")
LOG = os.path.join(ROOT, "ennead/live/engine.log")
RUNS = os.path.join(ROOT, "runs/live")
HIST = os.path.join(ROOT, "scripts/.breath_cal_history.jsonl")

TEH = timezone(timedelta(hours=3, minutes=30))
SYMS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]
SHORT = {"BTCUSDT": "BTC", "ETHUSDT": "ETH", "SOLUSDT": "SOL",
         "XRPUSDT": "XRP", "DOGEUSDT": "DOGE"}

CAL_MIN_N = 60          # fovea cal_min_samples floor — ic_dishonest arming n
STABLE_MIN_HB = 10      # consecutive negative heartbeats => "stable" death
STABLE_MIN_MINUTES = 25  # and at least this many minutes of persistence


def teh(ms=None):
    t = datetime.fromtimestamp((ms / 1000.0) if ms is not None else time.time(), TEH)
    return t.strftime("%H:%M:%S")


def num(x):
    """Latin-digit compact number."""
    try:
        f = float(x)
        if f == int(f):
            return str(int(f))
        return f"{f:.2f}"
    except (TypeError, ValueError):
        return "?"


# ---------------------------------------------------------------- state ----

def read_state():
    with open(STATE, encoding="utf-8") as f:
        return json.load(f)


def symbol_block(state, sym):
    d = (state.get("per_symbol") or {}).get(sym) or {}
    bm = d.get("bot_metrics") or {}
    fov = bm.get("fovea") or {}
    bre = bm.get("breath") or {}
    pos = d.get("position") or None
    return {
        "alive": d.get("alive"),
        "bars": d.get("bars"),
        "age": d.get("last_bar_age_secs"),
        "gate": (d.get("gate") or {}).get("state"),
        "halted": d.get("halted") is not None,
        "pos": None if not pos else {
            "side": pos.get("side"),
            "uPnL": pos.get("uPnL"),
            "forced": (pos.get("brackets") or {}).get("forced"),
        },
        "feed_stopped": (d.get("feed") or {}).get("stopped"),
        "fovea_ready": (d.get("fovea") or {}).get("ready"),
        "focus": (d.get("fovea") or {}).get("focus"),
        "fovea_events": (d.get("fovea") or {}).get("events") or {},
        "desire": (d.get("desire") or {}) or {},
        "cal_v": fov.get("vrc_cal_ratio"),
        "cal_n": fov.get("vrc_cal_n"),
        "cal_clip": fov.get("cal_ratio"),
        "vetoes": bre.get("breath_vetoes"),
        "forced_brackets": bre.get("forced_brackets"),
        "brackets_live": bre.get("brackets_live"),
        "provisional": bre.get("provisional_count"),
        "sl_hits": bre.get("sl_hits"),
        "tp_hits": bre.get("tp_hits"),
    }


# --------------------------------------------------------------- journal ---

def scan_journal(sym):
    """Latest live session journal: heartbeat series + event counts."""
    out = {"session": None, "hb_fovea": [], "hb_breath": [],
           "reasons": {}, "breath_brackets": 0, "breath_forced": 0,
           "detections": 0, "cod191": 0, "sessions": 0}
    symdir = os.path.join(RUNS, sym)
    if not os.path.isdir(symdir):
        return out
    sessions = sorted(d for d in os.listdir(symdir) if d.startswith("session-"))
    out["sessions"] = len(sessions)
    if not sessions:
        return out
    out["session"] = sessions[-1]
    jp = os.path.join(symdir, sessions[-1], "journal.jsonl")
    if not os.path.exists(jp):
        return out
    with open(jp, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                ev = json.loads(line)
            except Exception:
                continue
            topic = ev.get("topic") or ""
            body = ev.get("payload") or ev.get("body") or {}
            ts = ev.get("ts")
            if topic == "heartbeat":
                bot = body.get("bot")
                m = body.get("metrics") or {}
                if bot == "fovea" and ("vrc_cal_ratio" in m or "vrc_cal_n" in m):
                    out["hb_fovea"].append((
                        body.get("idx"), ts,
                        m.get("vrc_cal_ratio"), m.get("vrc_cal_n"),
                    ))
                elif bot == "breath" and "breath_vetoes" in m:
                    out["hb_breath"].append((body.get("idx"), ts, m.get("breath_vetoes")))
            elif topic == "gate.rejected":
                r = body.get("reason", "?")
                out["reasons"][r] = out["reasons"].get(r, 0) + 1
            elif topic == "breath.brackets":
                out["breath_brackets"] += 1
                if body.get("forced"):
                    out["breath_forced"] += 1
            elif topic == "fovea.detection":
                out["detections"] += 1
            elif topic == "immune.alert":
                if str(body.get("class") or body.get("cod") or "") .find("191") >= 0 \
                        or "calibration_death" in json.dumps(body):
                    out["cod191"] += 1
    return out


# ------------------------------------------------------------------ log ----

def scan_log():
    out = {"vetoes": [], "cod191": {}, "orient": {}, "rescale": [], "errors": []}
    try:
        with open(LOG, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError as e:
        out["errors"].append(f"log unreadable: {e}")
        return out
    for raw in lines:
        low_all = raw.lower()
        if "breath veto:" in low_all:
            out["vetoes"].append(raw.strip())
        if "scale rescaled" in low_all:
            out["rescale"].append(raw.strip())
        if "traceback" in low_all:
            out["errors"].append(raw.strip()[:200])
        # one physical line may carry several "[live:SYM:bot]" messages
        # concatenated — split before per-symbol matching
        for seg in raw.split("[live:")[1:]:
            low = seg.lower()
            if "calibration_death" in low:
                for s in SYMS:
                    if s.lower() in low:
                        out["cod191"][s] = out["cod191"].get(s, 0) + 1
            if "orientation suspect" in low:
                for s in SYMS:
                    if s.lower() in low:
                        out["orient"][s] = out["orient"].get(s, 0) + 1
    return out


# --------------------------------------------------------------- health ----

def tcp_ok(port, timeout=2.0):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def pid_alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, TypeError, ValueError):
        return False


# -------------------------------------------------------------- history ----

def load_hist():
    rows = []
    if os.path.exists(HIST):
        with open(HIST, encoding="utf-8") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows


def append_hist(syms, cod191_counts, stable_flags):
    snap = {"ts": int(time.time() * 1000), "sym": {}}
    for s in SYMS:
        b = syms[s]
        snap["sym"][s] = {
            "v": b["cal_v"], "n": b["cal_n"], "bv": b["vetoes"],
            "cod191": cod191_counts.get(s, 0),
            "stable": bool(stable_flags.get(s)),
        }
    os.makedirs(os.path.dirname(HIST), exist_ok=True)
    with open(HIST, "a", encoding="utf-8") as f:
        f.write(json.dumps(snap, ensure_ascii=False) + "\n")
    return snap


def stable_death(jr, block):
    """Is this symbol's calibration STABLY dead? (CoD-191 generalization test)"""
    hbs = jr["hb_fovea"]
    if not hbs:
        return False, "no heartbeats yet"
    n = block["cal_n"]
    neg_streak = 0
    for _idx, _ts, v, _n in reversed(hbs):
        if isinstance(v, (int, float)) and v < 0:
            neg_streak += 1
        else:
            break
    span_min = ((hbs[-1][1] or 0) - (hbs[-max(1, neg_streak)][1] or 0)) / 60000.0 \
        if neg_streak else 0.0
    ok_n = isinstance(n, (int, float)) and n >= CAL_MIN_N
    ok_hb = neg_streak >= STABLE_MIN_HB
    ok_time = span_min >= STABLE_MIN_MINUTES
    why = (f"n={num(n)}{'≥' if ok_n else '<'}{CAL_MIN_N}, "
           f"neg-streak={neg_streak}/{len(hbs)} hb"
           f"{'≥' if ok_hb else '<'}{STABLE_MIN_HB}, span={num(span_min)}min"
           f"{'≥' if ok_time else '<'}{STABLE_MIN_MINUTES}")
    return (ok_n and ok_hb and ok_time), why


# ----------------------------------------------------------------- main ----

def main():
    line_mode = "--line" in sys.argv
    alerts = []

    try:
        st = read_state()
    except Exception as e:
        print(f"ALERT: state.json خوانده نشد — {e}")
        return 1

    age_s = max(0.0, (time.time() * 1000 - (st.get("ts") or 0)) / 1000.0)
    pid = st.get("pid")
    eng = st.get("engine_status")
    agg = st.get("aggregate") or {}

    syms = {s: symbol_block(st, s) for s in SYMS}
    logs = scan_log()
    journals = {s: scan_journal(s) for s in SYMS}
    stable = {s: stable_death(journals[s], syms[s]) for s in SYMS}
    hist = load_hist()
    prev = hist[-1] if hist else None
    snap = append_hist(syms, {s: journals[s]["cod191"] for s in SYMS},
                       {s: stable[s][0] for s in SYMS})

    # ---- health ----
    healthy = age_s < 60 and eng == "running" and pid_alive(pid)
    dash, wd = tcp_ok(3000), tcp_ok(3011)
    if age_s >= 60:
        alerts.append(f"state کهنه ({num(age_s)}s)")
    if eng != "running":
        alerts.append(f"engine_status={eng}")
    if not pid_alive(pid):
        alerts.append(f"pid {pid} مرده")
    if not dash:
        alerts.append("داشبورد 3000 قطع")
    if not wd:
        alerts.append("واچ‌داگ 3011 قطع")

    # ---- veto events ----
    total_vetoes = sum((b["vetoes"] or 0) for b in syms.values())
    prev_vetoes = sum((v.get("bv") or 0) for v in (prev or {}).get("sym", {}).values()) \
        if prev else 0
    if total_vetoes > 0 and (prev is None or total_vetoes > prev_vetoes):
        fired = [SHORT[s] for s in SYMS if (syms[s]["vetoes"] or 0) > 0]
        alerts.append(f"وتوی نفس شلیک شد: {','.join(fired)} "
                      f"(مجموع {int(total_vetoes)})")
    total_missing = sum(journals[s]["reasons"].get("missing_brackets", 0)
                        for s in SYMS)

    # ---- calibration death spread (journal = authoritative counts) ----
    for s in SYMS:
        now_c = journals[s]["cod191"]
        prev_c = ((prev or {}).get("sym") or {}).get(s, {}).get("cod191", 0)
        if prev is not None and now_c > prev_c:
            alerts.append(f"کالیبراسیون‌مرگی جدید {SHORT[s]} (cod_191×{now_c})")

    # ---- stable-death / recovery transitions (CoD-191 generalization) ----
    dead_now = []
    for s in SYMS:
        was = bool(((prev or {}).get("sym") or {}).get(s, {}).get("stable"))
        if stable[s][0]:
            dead_now.append(SHORT[s])
            if prev is not None and not was:
                alerts.append(f"{SHORT[s]} پایدار-مرده شد — معیار تعمیم CoD-191 برقرار")
        elif prev is not None and was and isinstance(syms[s]["cal_v"], (int, float)) \
                and syms[s]["cal_v"] > 0:
            alerts.append(f"{SHORT[s]} از مرگ کالیبراسیون برگشت (cal={num(syms[s]['cal_v'])})")
    if len(dead_now) >= 4:
        alerts.append("رژیم 1m به‌طور پایدار مرده: " + ",".join(dead_now))

    # ================= LINE MODE =================
    if line_mode:
        cal_part = " ".join(
            f"{SHORT[s]}={num(syms[s]['cal_v'])}(n{num(syms[s]['cal_n'])})"
            for s in SYMS)
        veto_part = f"وتو {int(total_vetoes)}" + (
            f" (رد missing_brackets {total_missing})" if total_missing else "")
        cod_part = ",".join(f"{SHORT[s]}×{journals[s]['cod191']}"
                            for s in SYMS if journals[s]["cod191"]) or "—"
        dead_part = ",".join(dead_now) or "—"
        base = (f"پایش v5.2 [{teh()}]: {veto_part} | cal: {cal_part} | "
                f"cod191: {cod_part} | پایدار-مرده: {dead_part} | "
                f"موتور: {'سالم' if healthy else 'مشکل'} "
                f"({' '.join(alerts) if alerts else ''})")
        if alerts:
            print("ALERT: " + "; ".join(alerts) + " | " + base)
        else:
            print(base)
        return 0

    # ================= FULL REPORT =================
    W = 70
    print("=" * W)
    print("پایش v5.2 — وتوی صداقتِ نفس + کالیبراسیون ناوگان (فقط‌خواندنی)")
    print("=" * W)
    print(f"زمان: {teh()} تهران | state: سن {num(age_s)}s | موتور: {eng} "
          f"(pid {pid} {'زنده' if pid_alive(pid) else 'مرده'}) | "
          f"داشبورد 3000: {'ok' if dash else 'قطع'} | واچ‌داگ 3011: {'ok' if wd else 'قطع'}")
    print(f"ناوگان: معاملات تجمعی {agg.get('trades')} | نشست {agg.get('trades_session')} | "
          f"pnl {num(agg.get('pnl'))} | equity {num(agg.get('equity'))} | "
          f"هشدار ایمنی {agg.get('immune_alerts')} | کندل تازه: "
          f"{num(agg.get('last_bar_age_secs'))}s")
    print()

    # -- [1] breath vetoes --
    print("[" + "۱" + "] وتوی نفس (breath_vetoes — v5.2 BV1)")
    for s in SYMS:
        b = syms[s]
        jr = journals[s]
        print(f"  {SHORT[s]:5s} وتو {num(b['vetoes'])} | براکت‌اجباری {num(b['forced_brackets'])} "
              f"| زنده {num(b['brackets_live'])} | provision {num(b['provisional'])} | "
              f"SL/TP {num(b['sl_hits'])}/{num(b['tp_hits'])} | "
              f"ژورنال breath.brackets {jr['breath_brackets']} (اجباری {jr['breath_forced']}) "
              f"| رد‌ها {jr['reasons'] or '—'}")
    print(f"  لاگ: خطوط «breath veto:» = {len(logs['vetoes'])}")
    for v in logs["vetoes"][-3:]:
        print(f"    {v[:180]}")
    hb_v = [(s, h) for s in SYMS for h in journals[s]["hb_breath"] if (h[2] or 0) > 0]
    if hb_v:
        first = min(hb_v, key=lambda x: x[1][1] or 0)
        alerts.append(f"اولین وتو: {SHORT[first[0]]} idx={first[1][0]} "
                      f"({teh(first[1][1])})")
    elif total_vetoes == 0:
        print("  → هنوز وتویی شلیک نشده. وتو فقط وقتی فعال می‌شود که تریگر "
              "پیشنهاد بدهد و براکتِ محاسبه‌شده forced (کلامپ‌شده توسط باند) باشد.")
    print()

    # -- [2] fleet calibration --
    print("[" + "۲" + "] کالیبراسیون ناوگان (فووِیا — vrc_cal_ratio خام / n)")
    for s in SYMS:
        b = syms[s]
        jr = journals[s]
        hbs = jr["hb_fovea"]
        negs = sum(1 for _i, _t, v, _n in hbs if isinstance(v, (int, float)) and v < 0)
        streak = 0
        for _i, _t, v, _n in reversed(hbs):
            if isinstance(v, (int, float)) and v < 0:
                streak += 1
            else:
                break
        vals = [v for _i, _t, v, _n in hbs if isinstance(v, (int, float))]
        rng = (f"[{num(min(vals))}..{num(max(vals))}]" if vals else "—")
        tail = " ".join(f"i{h[0]}:{num(h[2])}" for h in hbs[-4:])
        print(f"  {SHORT[s]:5s} cal={num(b['cal_v'])} (n={num(b['cal_n'])}) "
              f"| هارت‌بیت‌ها {len(hbs)}: منفی {negs}، پیوسته {streak} | بازه {rng} "
              f"| آخرین‌ها {tail or '—'} | cod191×{jr['cod191']} "
              f"| orient×{(logs['orient'] or {}).get(s, 0)}")
    print(f"  لاگ cod_191 (calibration_death): "
          f"{ {SHORT[k]: v for k, v in logs['cod191'].items()} or '—' }")
    for r in logs["rescale"][-3:]:
        print(f"    rescale: {r[:160]}")
    print()

    # -- [3] stability verdicts --
    print("[" + "۳" + "] رأی پایداری (معیار تعمیم CoD-191: "
          f"n≥{CAL_MIN_N} و {STABLE_MIN_HB} هارت‌بیت پیوستهٔ منفی و "
          f"≥{STABLE_MIN_MINUTES} دقیقه)")
    for s in SYMS:
        ok, why = stable[s]
        print(f"  {SHORT[s]:5s} {'پایدار-مرده ✓' if ok else 'پایدار نیست ✗'} — {why}")
    fleet_dead = [SHORT[s] for s in SYMS if stable[s][0]]
    print(f"  → ناوگان: {len(fleet_dead)}/5 پایدار-مرده"
          f"{': ' + ','.join(fleet_dead) if fleet_dead else ''}")
    print()

    # -- [4] chain state (why the veto is dormant) --
    print("[" + "۴" + "] زنجیرهٔ سکوت (چرا وتو خواب است)")
    for s in SYMS:
        b = syms[s]
        ev = b["fovea_events"] or {}
        d = b["desire"] or {}
        print(f"  {SHORT[s]:5s} fovea.ready={b['fovea_ready']} focus={num(b['focus'])} "
              f"events(L/S)={ev.get('long', 0)}/{ev.get('short', 0)} | "
              f"desire={num(d.get('long'))}/{num(d.get('short'))} | "
              f"gate={b['gate']} pos={'—' if not b['pos'] else b['pos']['side'] + ' uPnL ' + num(b['pos']['uPnL'])} "
              f"| alive={b['alive']} bars={num(b['bars'])}")
    print()

    if alerts:
        print("هشدارها:")
        for a in alerts:
            print(f"  ! {a}")
    print(f"تاریخچهٔ پایش: {len(hist) + 1} نمونه — {HIST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
