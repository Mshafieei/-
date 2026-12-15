# VRC-SCALP — Ops Runbook (v1.9.6)

به‌روزرسانی: 2026-12-08 — این سند مرجع عملیاتی همه‌ی session ها و tick هاست.
قبل از هر دخالت در موتورها، این فایل را کامل بخوانید.

## 1) معماری در یک نگاه

- ۴ موتور paper-live (Bybit، هرکدام $10,000):
  `honest_BTCUSDT` / `honest_SOLUSDT` / `honest_DOGEUSDT` / `exectest_BTCUSDT`
- دستور spawn (رسمی، همه‌ی مسیرها یکسان):
  ```
  /home/z/.venv/bin/python3 /home/z/my-project/realdata/paper_live.py \
    --symbol <SYM> --profile <honest|exectest> --venue bybit --equity 10000 [--reset-halt]
  ```
  `--reset-halt` فقط برای exectest. cwd = `/home/z/my-project/realdata`.
  stdout/stderr → `realdata/state/run_{profile}_{symbol}.out`
- قفل تک‌نمونه: flock روی `realdata/state/{base}.lock` (محتوای فایل = PID دارنده).
  spawn تکراری کاملاً بی‌ضرر است — نمونه دوم خودش exit می‌کند. هرگز برای جلوگیری از duplicate نیازی به lock اضافه نیست.
- state موتور: `realdata/state/{base}.json` — هر ≤10 ثانیه atomic write می‌شود
  (تازگی mtime < 90s ≈ زنده؛ اما مرجع واقعی «زنده بودن» = وجود پروسه در /proc).
- لاگ رویداد: `realdata/state/{base}_log.jsonl` (سقف 32MB) — دفتر معاملات: `{base}_trades.csv`.

## 2) لایه‌های همیشه‌فعال (keep-alive) — از سریع به کند

1. **engine-watchdog** (`mini-services/engine-watchdog/`، پورت 3011):
   هر ۶۰ ثانیه /proc را اسکن می‌کند؛ موتور مرده را spawn می‌کند (با purge پیک‌سی + `PYTHONDONTWRITEBYTECODE=1`)؛
   موتور hang شده (پروسه زنده ولی state > ۵ دقیقه کهنه) را بعد از verify کردن PID از فایل lock با SIGKILL می‌کشد و respawn می‌کند؛
   crash-loop → cooldown (≥3 spawn در 10min → 5min × 2^n تا سقف 30min).
   API: `GET /healthz` (زنده بودن سرویس)، `GET /` (وضعیت کامل همه موتورها)، `GET /ensure` (ensure فوری).
   start/stop: `bash ensure_engines.sh` خودش شروعش می‌کند / توقف: `pkill -f 'bun --hot index.ts'`
2. **instrumentation.ts** (داخل Next.js dev server): هر ۱۰ دقیقه `/api/engine/guardian` — فقط وقتی dev server بالا است.
3. **داشبورد `/`**: باز شدن صفحه + هر ۶۰ ثانیه `/api/engine/ensure` (تا وقتی تب باز است). داشبورد را از Preview Panel باز کنید.
4. **cron پلتفرم** (بیدارکننده‌ی سندباکس):
   - Job 563136 «VRC-SCALP guardian»: هر ۸ ساعت (تهران 06:24/14:24/22:24) — curl guardian + گزارش verdict.
   - Job 566737 «VRC engine keep-alive»: هر روز ۳ بار (تهران 02:24/10:24/18:24، آفست ۴ ساعته از guardian) — `bash /home/z/my-project/ensure_engines.sh`.
   - سقف پلتفرم: حدود ۳ اجرا در روز برای هر job — interval های ریزتر بی‌اثرند (تست شده).
5. **محدودیت صادقانه‌ی پلتفرم (اصلاح‌شده بعد از حادثه 2026-12-08)**: سندباکس بین بازدیدها suspend می‌شود و همه‌ی پروسه‌ها می‌میرند.
   هر بیدارباش (بازدید کاربر / cron tick) dev server، داشبورد، watchdog و موتورها را ظرف ~۱ دقیقه برمی‌گرداند.
   حداکثر پنجره‌ی مرگ: ~۴ ساعت (فاصله‌ی tick ها).
   **هشدار حیاتی (حادثه 2026-12-08 ~07:00Z)**: فهرست `realdata/` در snapshot سندباکس باقی نمی‌ماند —
   در این restore کل کد موتور (paper_live.py v1.9.8)، state اکوییتی، trades CSV و لاگ‌ها پاک شدند
   (فقط فایل‌های git-tracked مثل زیپ‌های vrc_scalp_v*.zip و mini-services بقا یافتند).
   ضدحمله: `ensure_engines.sh` حالا سکشن 0 دارد — اگر `realdata/paper_live.py` غایب بود،
   خودکار از جدیدترین `vrc_scalp_v*.zip` redeploy می‌کند (layout زیپ باید مثل v1.8.0 باشد).
   اکوییتی بعد از چنین wipe ای به 10000 برمی‌گردد (state از دست رفته).

## 3) سلامت‌سنجی سریع (به همین ترتیب)

```bash
pgrep -af paper_live.py                                # انتظار: ۴ پروسه
curl -s http://127.0.0.1:3011/                         # وضعیت watchdog (engines[].alive)
curl -s -m 120 http://localhost:3000/api/engine/guardian   # verdict: ok | degraded | critical
bash /home/z/my-project/ensure_engines.sh               # ensure یک‌باره + بالا آوردن watchdog
```

## 4) احیا / ری‌استارت

- استاندارد و کافی در ۹۹٪ موارد: `bash /home/z/my-project/ensure_engines.sh` (idempotent، همیشه exit 0؛
  اگر کد موتور بعد از restore غایب باشد خودش از جدیدترین زیپ redeploy می‌کند — سکشن 0).
- بعد از redeploy کامل از زیپ: cooldown کرش‌لوپ وچن ممکن است تا ~۵ دقیقه اسپاون را نگه دارد؛
  چند بار `ensure_engines.sh` یا polling روی `/ensure` بزنید تا منقضی شود (تست‌شده 2026-12-08).
- توقف فقط watchdog (بدون دست‌زدن به موتورها): `pkill -f 'bun --hot index.ts'` سپس ensure_engines.sh.
- ری‌استارت کامل موتورها (فقط اگر واقعاً لازم شد): `pkill -f paper_live.py` سپس `bash ensure_engines.sh`.
  state/trades محفوظ می‌مانند و موتور resume می‌کند (رویداد `resume` در لاگ).

## 5) باگ‌های شناخته‌شده و ریشه‌ها (تاریخچه + رفع)

1. **crash-loop `TypeError: UtilityEngine.__init__() got an unexpected keyword argument 'maker_fee_bps'`** (Dec 4→7، سه نسل موتور کشته شد):
   ریشه = bytecode کهنه‌ی `__pycache__` که snapshot/restore سندباکس دوباره کاشته بود
   (base repo tar ماقبل v1.3.0؛ pyc با mtime معتبر → پایتون هیچ‌وقت recompile نکرد؛ سورس درست، بایت‌کد باستانی).
   رفع سه‌لایه (defense-in-depth):
   - v1.9.5 pyc-canary داخل `paper_live.py` (خطوط ~319-358): موقع بوت فیلدهای dataclass ایمپورت‌شده را با سورس تطبیق می‌دهد؛ مغایرت → purge کل `__pycache__` زیر vrc_scalp + یک بار re-exec.
   - همه‌ی مسیرهای spawn (ensure + guardian + watchdog): قبل از spawn پاک‌سازی `__pycache__` + env `PYTHONDONTWRITEBYTECODE=1`.
   - اگر باز هم TypeError ایمپورت دیدید: اول و آخر `__pycache__` را مشکوک بدانید.
2. **guardian false-critical** (Dec 6-7، دوبار): پنجره‌ی تأیید 45s از cold-start واقعی (25-60s+) کوتاه‌تر بود.
   رفع v1.9.6: ددلاین 90s + خروج از pending با «state تازه **یا** پروسه در /proc» + فیلد `alive_proc` در پاسخ.
3. **traceback ناقص در error-storm**: `format_exc(limit=3)` فریم واقعی را مخفی می‌کرد (pipeline.py:160) و یک سیکل دیباگ را خراب کرد → الان traceback کامل لاگ می‌شود.
4. **موتور hang شده** (پروسه زنده، state کهنه): قبلاً هرگز احیا نمی‌شد (guardian فقط mtime را می‌دید و spawn تکراری با flock می‌مرد) → الان watchdog آن را kill+respawn می‌کند.
5. **محدودیت cron پلتفرم**: ~۳ اجرا در روز برای هر job — job هر ۲ ساعت ساخته شد و هشدار گرفت؛ حذف و با cron expr سه‌بار در روز جایگزین شد. برای آفست‌های جدید همین الگو را نگه دارید.

## 6) پلی‌بوک دیباگ

- error storm: `tail realdata/state/{base}_log.jsonl` → رویدادهای `"ev": "error"` → الان traceback کامل موجود است؛ فریم آخر، فایل و خط واقعی را نشان می‌دهد.
- موتور ظرف ~۹۰ ثانیه بعد از spawn می‌میرد؟ → `curl -s http://127.0.0.1:3011/` → اگر `cooldown_until` ست است یعنی crash-loop تشخیص داده شده؛ لاگ `watchdog.log` و آخرین traceback موتور را ببینید.
- فید/شبکه: Bybit گاهی 429 می‌دهد (retry با 12s خواب) — state می‌تواند تا ~۱ دقیقه کهنه شود؛ این hang نیست (آستانه‌ی hang = ۵ دقیقه).
- مسیرهای API داشبورد: `/api/engine/guardian` (ensure + verdict)، `/api/engine/ensure` (فقط ensure)، `/api/engine/state` (فقط خواندن، هر ۳s توسط UI).
- نسخه‌ها: `state.engine.version` موتور — **الان 1.8.0** (بازیابی‌شده از زیپ بعد از حادثه wipe در 2026-12-08؛
  کد v1.9.8 + چهار گیت آن early_scratch/post_exit_cooldown/hour+long soft gate از دست رفت و باید دوباره port شود)؛
  ops-layer/داشبورد: v1.9.6 (لیبل هدر/فوتر داشبورد).
- پشتیبان پکیج قبل از overwrite در حادثه: `vrc_scalp_package_pre_v18_backup.tar.gz` (ریشه پروژه).

## 7) نقشه‌ی فایل‌های state (`realdata/state/`)

| الگو | نقش |
|---|---|
| `{base}.json` | heartbeat موتور (هر ≤10s atomic) |
| `{base}.lock` | flock تک‌نمونه؛ محتوا = PID |
| `{base}_log.jsonl` | لاگ رویداد (سقف 32MB) |
| `{base}_trades.csv` | دفتر معاملات (نسخه‌های قدیمی: `*.v150*.csv`) |
| `{base}_weakness.json` / `{base}_markout.jsonl` | گزارش ضعف / ژورنال markout |
| `run_{profile}_{symbol}.out` | stdout/stderr spawn + یادداشت exit های ensure/guardian |

## 8) قواعد طلایی

- قبل از هر تغییر در `paper_live.py` یا `vrc_scalp/`: `/home/z/.venv/bin/python3 -m py_compile <file>` و بعد از تغییر، رفتار ۴ موتور را ≥۵ دقیقه نظارت کنید.
- هیچ‌وقت دو نسخه‌ی هم‌زمان از watchdog اجرا نکنید (گارد تک‌نمونه با پورت 3011 خودش handle می‌کند).
- state/trades هرگز دستی ویرایش یا حذف نکنید — موتورها با resume از همین فایل‌ها ادامه می‌دهند.
- برای بیدار نگه‌داشتن: فقط ensure_engines.sh و cron های موجود؛ ساخت cron با interval کمتر از ~۸ ساعت = بی‌فایده (سقف پلتفرم).
