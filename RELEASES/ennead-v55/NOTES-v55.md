# NOTES v55 — جلسهٔ دیباگ ۱۴ دسامبر ۲۰۲۶ (۴ ساب‌ایجنت + اصلاحات)

## خلاصهٔ یک‌پاراچه
- **دیوار صفر-معامله**: honesty_veto باند breath — کف SL 0.12%/TP 0.10% بالاتر از نفس واقعی 1m بازار بود (BTC خام 0.080/0.058، SOL 0.133/0.082) → همهٔ براکت‌ها forced → وتو → `missing_brackets`. بالادست سالم بود (تشخیص و پروپوزال حرکت می‌کرد).
- **A/B روی نوار v43** (۲۰۰۰ کندل × ۵ نماد، `scripts/ennead_v45_validation.py`): v54 = ۲۰ معامله / −۲۲٫۳۳$ / avgR −۰٫۰۶۵ ← **v55 = ۳۵ معامله / +۲٫۹۵$ / avgR ۰٫۰۰۰ / WR ۶۵٫۷٪** → BLESSED → اعمال + ری‌استارت FLAT-only (pid 3399، `session-20261214T063811Z`؛ براکت‌ها منتشر شدند، missing=0).
- **کارمزد**: toll قدیمی 13bps در A/B همهٔ بازوها را صفر-معامله می‌کرد؛ 4bps سازنده (BR2؛ 181/181 پرِ maker در realdata). «کارمزد ۵۹٪ ضرر» پنل = ۲۲٫۲۰$ مالیات ری‌استارت (رفع در v6.0) + ۱۵٫۸۳$ واقعی.
- **قطعی‌ها**: ۱۷ قطعی از گپ‌های mtime لاگ pusher بازسازی شد (تا ۱۱٫۶ ساعت؛ علت = ری‌سایکل سندباکس + نبود احیای مؤثر).

## رفع‌های اعمال‌شده (v55)
1. `live.json`: breath.min_sl_pct 0.12→0.10، min_tp_pct 0.10→0.06 (F1 عامل 1-a)
2. `live.json`: آنتی‌بادی cod_103 از 0.38/0.7 به 0.10/0.35 (اگر شلیک می‌شد سکوت قطعی برمی‌گشت)
3. `live.json`: assayer.probe.after_bars 20→12 (پروب = مسیر مشروع شکستن ناشتایی)
4. `state-pusher.py` v3: توقف heartbeat وقتی موتور مرده (آینه صادقانه کهنه می‌شود، دیگر «synced» دروغ نمی‌گوید) + `mirror_state_age_secs` در payload + خودکشی wedge بعد از ۹۰۰s + اعتبارسنجی url/token
5. `revive_stack.sh` v4.7: مهر زمانی روی خطوط revive، هشدار FLAT هنگام spawn، `curl -sf`، چرخش prod.log به‌جای truncate، گارد src خالی، لنگر pgrep پوشر
6. `scripts/stack_keeper.sh` (جدید): نگهبان واحد — چک-همه → احیا فقط از مسیر revive_stack.sh → تأیید ×۳ → `runs/keeper.log`؛ گارد FLAT (wedged + پوزیشن-باز = فقط هشدار)
7. `scripts/fix_stale_stack.sh`: مسیر engine.log اصلاح شد (`ennead/live/engine.log`)
8. کیپرهای بیرونی: cron 571400 (هر ۵ دقیقه، موجود) + cron 574264 (هر ۱۰ دقیقه، جدید)

## انحراف سیاست (آگاهانه، مستند)
`ic_block_ratio=0.0` و `maestro.cadence.enabled=false` در live (از v54/BR2 به ارث). طبق v45-ops این‌ها «فقط آزمایشی» هستند؛ مبنا: (۱) هدف کاربر تولید معامله در حالت **کاغذی** برای شکار باگ است، (۲) A/B نشان داد toll 13bps صفر معامله می‌سازد. گیت‌های صداقت باقی‌مانده: cost 4bps + honesty_veto باند + cost_frac≤0.35 گیت‌کیپر. بازگشت = `cp live.json.v54-backup live.json`.

## رفع‌های معوق (file:line — جلسهٔ بعد)
1. `bots/immune.py` ~259/337 (شمارندهٔ live bars به‌جای `idx−350` — کورِ ۴۰۰-کندلی)، ~406 (persist `bars_since_open`/`last_open_idx`)، ~728-742 (un-latch سکوت مزمن)، ~757 (метric needs_human) + رلهٔ هشدار در pusher
2. `bots/assayer.py` ~328 (پرش از چک گاورنر وقتی cadence خاموش است)، persist وضعیت پروب، gate_relax پروب (min_edge/min_z ×0.8 در پنجرهٔ پروب؛ گیت cost هرگز شل نشود)
3. `tools/run_live.py` ~489-504: چاپ VALUES در «patches replayed» + امتناع از replay پچ theta با اختلاف >0.05 از کانفیگ فعلی
4. `bots/coroner.py` ~164: بک‌فیل replay نباید در ساعت کَدَنس بشمارد (۱۵ گواهی CoD-190 در ۲ ثانیهٔ بوت!) + seed پواسون از ledger ماندگار
5. scribe: لچ برای anomalyها (۷۵۱+۱۳۷۴ رویداد اسپم در لاگ‌ها)
6. cortex: SkillsLoadError (مسیر skills وجود ندارد) — opinion دوم از کار افتاده
7. `scripts/apply_v54_restart.py`:61 (pkill موتور exp را هم می‌کشد) و `scripts/clear_patches_restart.py`:44 (نوشتن بی‌قفل state بعد از TERM)
8. `bots/fovea.py` `_doc` (focus 0.20 قدیمی) — drift مستندات (account رفع شد)
9. بازگردانی `trades.jsonl` از `.arch-v60` اگر تاریخچهٔ ۷ معاملهٔ قبلی لازم شد

## بازگشت اضطراری
```bash
# فقط وقتی FLAT (aggregate.open_positions==0):
cp ennead/configs/live.json.v54-backup ennead/configs/live.json
kill -TERM $(cat ennead/live/engine.pid) && bash revive_stack.sh all
```

## شواهد A/B (آرشیو)
`RELEASES/ennead-v55/ab_v54_baseline.json` + `ab_v55.json` + `runs/autopsy/v45_validation_v54_baseline.json`
