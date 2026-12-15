# v6.0 «حسابرس» — 2026-12-14 (جلسهٔ ادغام Autonomous Agent Core v2)

## خلاصه
ادغام کامل بستهٔ آپلودی **Autonomous Agent Core v2** (کتابخانهٔ استاندارد:
SafeAST، زمان‌بند DAG، بافر محدود ویژگی، FSM نماد، گیت اصطکاک، سایزینگ
محدب، heat سبد، بریکر DD روزانه — پلن‌فقط، بدون سفارش) به‌عنوان
**بات یازدهم «کورتکس»** + چهار فیکس ممیزی حسابداری/ژورنال که سه
ساب‌ایجنت ممیزی کشف کردند.

## اجزاء
- `ennead/agent_core/` — نصب وفادار v2 (۱۹ فایل) + پچ importهای نسبی؛
  ۸/۸ تست اصلی پاس (unittest؛ از ریشهٔ پروژه با `python3 -m unittest
  ennead.agent_core.tests.…`).
- `ennead/bots/cortex.py` — بات یازدهم، **ناظر** (هیچ وتو/سیگنال؛ فقط
  ژورنال `cortex.plan`/`cortex.audit` + متریک‌های heartbeat): rho، سایز
  مستقل v2، heat، بریکر DD (فقط هشدار)، مرجع torture، پلن‌فقط scalper_pro.
- `ennead/agents/cortex.md` — سند ایجنت.
- `engine.py` — ساخت/ثبت cortex (آخرِ زنجیرهٔ wiring).
- `configs/live.json` — بخش `cortex` (enabled=1، ناظر).

## فیکس‌های ممیزی (AU v6.0)
- **A1 (gatekeeper.py)**: رکورد بسته‌شدن حالا **براکتِ نهاییِ مهاجرت‌یافته**
  را حمل می‌کند (`brackets_final:true`)، نه براکت افتتاحیه — آرتیفکت
  «۲۸.۳bps فراتر از براکت» (راچت SL) از این پس قابل‌تفکیک است.
- **A2 (live_state.py)**: settlementهای سینتتیکِ restart در دفتر جدا
  (`settlements`/`settlements_pnl`/`settlements_fees`) سطح state/پنل —
  شکاف «+۲۲٫۲۰$ کارمزد بی‌توضیح» از میان می‌رود (۱۳ پأ ورودِ یتیم
  ۱۶.۴۸$ + ۲ معاملهٔ گم‌شدهٔ Dec-9 ۵.۷۱$ = ۲۲.۲۰$).
- **A3 (run_live.py `_already_settled`)**: restore دیگر هرگز یتیمِ
  settle‌شده را دوباره settle نمی‌کند (دیگر‌شارژِ exit ممنوع).
- **A4 (run_live.py wrapped_feed)**: settlementِ restore حالا بعد از نصب
  tapِ کاتب (نخستین کندل) روی bus منتشر می‌شود → ژورنال+دفتر+tally هم‌صدا.

## «از صفر» (این نشست)
ری‌استارت FLAT هر دو موتور (لایو + آزمایشی) با آرشیو state/trades
(`*.arch-v60`) — کتاب‌ها صفر، equity 10k/نماد، پروفایل v54 (BR2: میکر
۴bps + باند SL ۰٫۱۲-۰٫۳۵/TP ۰٫۱۰-۰٫۳۰ + گیت‌های EXP) + v6.0 بار می‌شود.
تاریخچه در `*.arch-v60` و ژورنال‌های سشن محفوظ.

## یافته‌های کالبدشکافی (Task 6) — تصحیح رکورد
- «SL exits avg −1.995R» متعلق به **کل ناوگان ۵۶۷ معامله** است (۲۶۹ خروج
  SL)؛ رکورد-ارای ۷معامله‌ای تنها −۱.۲۵۵R. overshoot واقعی حداکثر
  ۱.۵۱bps (pad بدبینانه)؛ «۲۸.۳bps» توهمِ براکت افتتاحیه بود (رفع با A1).
- max_hold: exit با reason `silence_timeout` کار می‌کند؛ «۵ نقض» در واقع
  ۳ بود و رفتار support-aware (v5.0 AI-E2) عمدی است — بدون فیکس.
