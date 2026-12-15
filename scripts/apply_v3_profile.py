#!/usr/bin/env python3
"""Apply the v3 evidence-based profile to ennead/configs/live.json.

Every change is tied to a number from the 4-agent audit + forensics
(session-20261209T025324Z: 143 trades, WR 21%, net -$1,604 of which
90% is transaction cost; required breakeven WR 72.8% vs actual 21%).
"""
import json
import pathlib

P = pathlib.Path("/home/z/my-project/ennead/configs/live.json")
cfg = json.loads(P.read_text(encoding="utf-8"))

# --- engine: warm-up is not tradable (85% of "live" trades were replayed
# history; SOL's tilt cascade fired entirely on historical bars) ----
cfg["engine"]["_doc"] = (
    "تنظیمات موتور — v3: warmup_bars=۳۵۰ یعنی گیت‌کیپر در بازپخشِ تاریخیِ "
    "گرم‌کردن هیچ پوزیشنی باز نمی‌کند (شواهد: ۸۵٪ معاملاتِ نسخهٔ قبل "
    "معاملهٔ بک‌تستِ تاریخ بود که داشبورد آن را زنده نشان می‌داد)."
)
cfg["engine"]["warmup_bars"] = 350

# --- fovea: focus threshold 0.30 -> 0.40 (~P68). The gross edge at 0.30
# was NEGATIVE even before fees (-$496 on 143 trades); fewer + better. ----
cfg["fovea"]["focus_threshold"] = 0.4
cfg["fovea"]["_doc"] = (
    "هستهٔ تشخیص — v3: آستانهٔ فوکوس ۰٫۳۰→۰٫۴۰ (≈P68 توزیع واقعی). "
    "شواهد فورنزیک ۱۴۳ معامله: با آستانهٔ قبلی، سیگنالِ ورود حتی بدون "
    "کارمزد هم منفی بود (gross −۴۹۶$)؛ کمتر و بهتر، نه بیشتر و بدتر."
)

# --- trigger: restore real Schmitt hysteresis. theta_floor(0.26) was BELOW
# focus_threshold(0.30) -> any single detection fired; degenerate. ----
cfg["trigger"]["theta_hi"] = 0.45
cfg["trigger"]["theta_lo"] = 0.2
cfg["trigger"]["_doc"] = (
    "اشتیاق ورود — v3: theta_hi ۰٫۴۵ > فوکوسِ تک‌تشخیص (۰٫۴۰) یعنی یک "
    "تشخیصِ تنها هرگز شلیک نمی‌کند؛ هیسترزیس واقعی برگشت. theta_lo ۰٫۲۰ همراهش."
)

# --- breath: cost-aware geometry. With SL-distance sizing the breakeven
# condition is TP >= SL + 2*RT_cost (13bps): SL floor 35bps (each stop-out
# loses 1.16R not 2.0R), TP floor 65bps -> net W/L 1.08, breakeven WR 48%
# (was 73% vs observed 21%; 80/143 trades sat at the 0.12% floor where the
# 13bps RT cost EXCEEDED the 12bps stop distance). ----
cfg["breath"]["min_sl_pct"] = 0.35
cfg["breath"]["max_sl_pct"] = 1.2
cfg["breath"]["min_tp_pct"] = 0.65
cfg["breath"]["_doc"] = (
    "براکت تنفسی — v3 هندسهٔ هزینه‌آگاه: با سایزینگِ بر اساس فاصلهٔ استاپ، "
    "شرط پول‌ساز بودن TP این است که TP ≥ SL + ۲×هزینهٔ رفت‌وبرگشت. "
    "SL کف ۰٫۳۵٪ (۳۵ بی‌پی‌اس > ۱۳ بی‌پی‌اس هزینه → هر استاپ‌زدن ۱٫۱۶R "
    "می‌بازد نه ۲R)؛ TP کف ۰٫۶۵٪ = ۳۵+۲×۱۳ → نسبت برد/باختِ خالص ≈۱٫۰۸ و "
    "نقطهٔ سربه‌سر وین‌ریت ≈۴۸٪ (قبلاً ۷۳٪ لازم بود در برابر ۲۱٪ واقعی)."
)

# --- gatekeeper: a REAL post-exit entry cooldown. Evidence: 68 re-entries
# <=5 bars after an exit cost -$711; 24 landed 0-1 bars after the exit;
# nothing gated them (coroner.cooldown_bars was diagnostic-only). ----
cfg["gatekeeper"]["entry_cooldown_bars"] = 6
cfg["gatekeeper"]["_doc"] = (
    "دروازه‌بان — v3: ریسک هر معامله ۰٫۱۰٪ + کول‌داونِ واقعیِ ورود "
    "(۶ کندل). شواهد: ۶۸ ورودِ دوباره در ≤۵ کندل بعد از خروج، تنها "
    "−۷۱۱$؛ ۲۴ تا در ۰-۱ کندل! قبلاً هیچ چیزی ورودِ مجدد را گیت نمی‌کرد."
)

# --- coroner: baseline rates recalibrated to reality (0 alerts in 543
# losing trades because cod_103 baseline 0.55 blessed the 80% forced-
# bracket pathology); diagnostic window 6 = entry cooldown. ----
cfg["coroner"]["cooldown_bars"] = 6
cfg["coroner"]["baseline_rates"]["101"] = 0.25
cfg["coroner"]["baseline_rates"]["103"] = 0.2
cfg["coroner"]["_doc"] = (
    "پزشک قانونی — v3: پنجرهٔ شلاقی ۶ کندل (هم‌اندازهٔ کول‌داون ورود). "
    "پایه‌ها بازتنظیم شد: cod_103 از ۰٫۵۵ به ۰٫۲۰ — قبلاً ۰ هشدار در ۵۴۳ "
    "معاملهٔ بازنده صادر می‌شد چون پایه‌ها پاتولوژیِ مشاهده‌شده را "
    "«طبیعی» می‌شمردند."
)

# --- immune: R4 patch must match the new geometry ----
cfg["immune"]["catalog"]["cod_103"]["patches"] = {
    "breath.min_sl_pct": 0.35, "breath.max_sl_pct": 1.2}

# --- maestro: tilt backoff 48 x2^n cap 240 (8-bar cooldown gave SOL 8
# halts and a 17-loss streak, every post-resume window negative);
# cadence target 4/h (10/h = 2.4x what any edge here supports), floor
# 0.45 = never below the single-detection threshold. ----
cfg["maestro"]["tilt_cooldown_bars"] = 48
cfg["maestro"]["tilt_cooldown_max_bars"] = 240
cfg["maestro"]["cadence"]["target_trades_per_hour"] = 4.0
cfg["maestro"]["cadence"]["theta_floor"] = 0.45
cfg["maestro"]["_doc"] = (
    "رهبر — v3: کول‌داونِ تیلت ۴۸ کندل + بک‌آف نمایی (×۲ در هر هالتِ مجدد "
    "تا ۲۴۰) — قبلاً ۸ کندل بود و SOL در ۸ هالتِ پشت‌سرهم به ۱۷ باختِ "
    "متوالی رسید و هر پنجرهٔ بعد از ادامه منفی بود. برد ریتم: هدف ۴ "
    "معامله/ساعت/نماد (۱۰ یعنی ۲٫۴ برابرِ چیزی که هر لبه‌ای اینجا تاب "
    "می‌آورد) و کف theta ۰٫۴۵ (هرگز زیر آستانهٔ تک‌تشخیص شل نمی‌شود)."
)

P.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n",
             encoding="utf-8")
print("live.json v3 applied:",
      "fovea.focus=", cfg["fovea"]["focus_threshold"],
      "| theta_hi=", cfg["trigger"]["theta_hi"],
      "| sl/tp=", cfg["breath"]["min_sl_pct"], cfg["breath"]["min_tp_pct"],
      "| entry_cd=", cfg["gatekeeper"]["entry_cooldown_bars"],
      "| tilt_cd=", cfg["maestro"]["tilt_cooldown_bars"],
      "| cadence target/floor=",
      cfg["maestro"]["cadence"]["target_trades_per_hour"],
      cfg["maestro"]["cadence"]["theta_floor"],
      "| warmup=", cfg["engine"]["warmup_bars"])
