# STACK_STATE.md — راهنمای دائمی عملیات و بازیابی استک ENNEAD (v56+guardian — 2026-12-15)

> این فایل «قرارداد بازیابی» است: هر نشست/ایجنتی که بعد از snapshot/recycle سندباکس بوت می‌شود، فقط همین فایل را می‌خواند و اجرا می‌کند. همه‌چیزِ حیاتی روی دیسک است (زیر `/home/z/my-project`)؛ هیچ حالت مهمی فقط در حافظه یا `/tmp` نیست.

## ۰) دستور اول (فقط همین)
```bash
bash /home/z/my-project/revive_stack.sh all        # احیای کل استک (idempotent، هرگز نمی‌کشد، همیشه exit 0)
bash /home/z/my-project/scripts/stack_keeper.sh all # تأیید: exit 0=سالم، 1=احیاشده، 2=شکست
```
هر `revive` خودش واچ‌داگ و نگهبان درون‌صندوقی را هم مسلح می‌کند (`wd_ensure` + `guardian_ensure`).

## ۱) نقشهٔ استک
| جزء | فرمان/پروسه | پورت/URL | pidfile / لاگ |
|---|---|---|---|
| موتور ENNEAD (dry-live، ۵ نماد، 1m) | `/usr/bin/python3 -X faulthandler -m ennead.tools.run_live --symbols BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT,DOGEUSDT --config ennead/configs/live.json --interval 1m --warmup 350 --poll 12 --write-every 2 --state ennead/live/state.json` (یا `scripts/ennead-live-start.sh`) | — | `ennead/live/engine.pid`، لاگ `ennead/live/engine.log` (سقف ۲۵MB توسط واچ‌داگ) |
| دیده‌بان VRC (bun) | `ensure_engines.sh` → `bun run start` در `mini-services/engine-watchdog` | `127.0.0.1:3011` (`/healthz`→`ok`، `/ensure`) | `mini-services/engine-watchdog/watchdog.{log,out}` |
| ۴ موتور فید VRC | `realdata/paper_live.py --symbol {BTC,SOL,DOGE}USDT --profile honest` + `exectest_BTCUSDT` | — | state در `realdata/state/`، میرور باداوم `engine-state-mirror/` |
| داشبورد محلی (Next.js prod) | `npm start` (= `next start -H 0.0.0.0 -p 3000`) در `dashboard/` | `http://localhost:3000` (سالمی: `/api/state`) | `dashboard/prod.log` (سقف ۵MB) |
| state-pusher (آینهٔ عمومی) | `python3 scripts/state-pusher.py` (کانفیگ `scripts/state-pusher.json`: push هر ~۸s، heartbeat ۳۰s) | push به `https://ennead-engine-stdz.zai-ai.site/api/ingest` | `runs/state-pusher.log` |
| موتور آزمایشی bug-hound | `run_live --config ennead/configs/live-experiment.json` (ایزوله: `runs/exp`، `ennead/live-exp/`) | — | `ennead/live-exp/engine.log` |
| واچ‌داگ استک (bash، 2-c) | `bash scripts/stack_watchdog.sh` | — | `runs/watchdog.log`، `runs/watchdog.pid` |
| نگهبان استک (python، 2-b) | `python3 scripts/stack_guardian.py` | — | `runs/guardian.log`، قفل `/tmp/guardian.lock` |

- **ترتیب اجرای `revive_stack.sh` (main):** `ennead_ensure` → `vrc_ensure` → `pusher_ensure` → `exp_ensure` → `wd_ensure` → `guardian_ensure` → (فقط `mode=all`) `app_ensure`. همه گاردشده و idempotent؛ خروجی همیشه 0.
- **state قراردادی:** `ennead/live/state.json` — بازنویسی اتمی هر ~۲s؛ mtime آن = ضربان موتور. دفتر طلایی: `runs/live/<SYM>/trades.jsonl` (append-only). ژورنال‌ها: `runs/live/<SYM>/session-*/journal.jsonl`. آرشیو: `runs/archive-resets/` و `*.arch-v60`.

## ۲) مشکل ری‌سایکل سندباکس (ریشهٔ مشکل)
پلتفرم میزبان این سندباکس را **هر چند ساعت یک‌بار وقتی بیکار باشد بازیافت (recycle) می‌کند**:
- در هر ری‌سایکل، **تمام پروسه‌ها کشته می‌شوند** (موتور، داشبورد، VRC، pusher، واچ‌داگ‌ها، نگهبان‌ها…) و **فقط فایل‌های دیسک زنده می‌مانند**.
- تاکنون ~۴ بار مرگ کامل رخ داده؛ آخرین مورد: **2026-12-14 23:12** — سندباکس 2026-12-15 حدود 03:11 برگشت ولی استک تا مداخلهٔ دستی مرده ماند (هیچ لایهٔ بیرونی بوت‌زده نداشت).
- نکتهٔ کلیدی: **هر نگهبانی که داخل سندباکس باشد، خودش هم با سندباکس می‌میرد.** پس لایهٔ درون‌صندوقی فقط مرگِ «بین دو ری‌سایکل» را پوشش می‌دهد؛ برای بوتِ بعد از ری‌سایکل حتماً یک مکانیزم بیرونی (کرون پلتفرمی) لازم است که اولین `revive` را بزند.
- ضمناً `/tmp` هم بعد از ری‌ستور تضمین ندارد (لاگ‌ها و میرورهای گرم پاک می‌شوند) — هیچ چیز حیاتی نباید فقط در `/tmp` باشد.

## ۳) راه‌حل چندلایه (دفاع در عمق)
1. **لایهٔ ۱ — نگهبان روی دیسک (درون‌صندوقی):**
   - `scripts/stack_guardian.py` (پایتون، stdlib-only): هر ۶۰s سه چک — (الف) سن `ennead/live/state.json` < 300s، (ب) پاسخ `http://localhost:3000/` (هر status<500)، (ج) پاسخ `http://localhost:3011/`. اگر هرکدام ناسالم → spawn دیتاچِ `bash revive_stack.sh all` (خروجی → `/tmp/revive.log`)؛ **حداکثر یک launch در ۳۰۰s** (کول‌داون در `/tmp/guardian.last-recover`) و **بازبینی مجدد سن state.json درست قبل از launch** تا اگر revive هم‌زمان دیگری (orchestrator/keeper/واچ‌داگ) برندهٔ مسابقه شده، revive دوباره stacking نشود. تک‌نسخه با `/tmp/guardian.lock` (PID + flock). CLI: `--once` (یک چک؛ اگر ناسالم بود احیا می‌کند مگر `--dry`)، `--dry` (فقط گزارش)، `--interval N`. هرگز هیچ پروسه‌ای را نمی‌کشد؛ کل حلقه try/except است (هرگز crash نمی‌کند). لاگ: `runs/guardian.log` — یک خط فشرده در هر چک: `<ts> age=<s> p3000=<ok|down> p3011=<ok|down> verdict=<…> action=<…>`.
   - `scripts/stack_watchdog.sh` (bash، 2-c): چک‌های سخت‌گیرانه‌تر هر ۶۰s (state < 90s + pid موتور + `:3000/api/state` + `:3011/healthz==ok` + پروسهٔ pusher) + همان fire هر ۳۰۰s + کپ ۲۵MBِ engine.log. لاگ: `runs/watchdog.log`.
   - هر دو **مستقل از هم**اند (زبان/آستانه/رانتایم متفاوت) — خرابی یکی، دیگری را جایگزین می‌کند. هر دو با هر پاس `revive_stack.sh` دوباره مسلح می‌شوند.
2. **لایهٔ ۲ — کرون auto-heal پلتفرمی (بیرون از سندباکس):** هر ۵ دقیقه: `stack_watchdog.sh --ensure` + `stack_keeper.sh all` (چک → در صورت نیاز revive → وریفای تا ۳ بار؛ گارد FLAT؛ لاگ `runs/keeper.log`). **تنها لایه‌ای است که مرگِ خودِ سندباکس را پوشش می‌دهد** — بعد از هر recycle این کرون است که اولین revive را می‌زند و سپس لایهٔ ۱ را زنده می‌کند.
3. **لایهٔ ۳ — ذخیره‌سازی روی دیسک:** state/دفتر/ژورنال‌ها، کانفیگ‌ها و میرورهای باداوم (`engine-build-mirror/dash/dash-next` برای بیلد داشبورد، `engine-state-mirror/`، `engine-host/`، `dashboard/.build-stamp`) باعث می‌شوند احیا همیشه از دیسک ممکن باشد حتی وقتی `/tmp` پاک شده (فقط هزینه: `npm ci` ~۱دقیقه برای node_modules).

## ۴) دستور احیا + چک‌لیست وریفای
```bash
bash /home/z/my-project/revive_stack.sh all
```
چک‌لیست (بعد از ~۴۰s، همه باید پاس شوند):
- [ ] **سن state < 30s:** `python3 -c "import os,time;print(int(time.time()-os.path.getmtime('/home/z/my-project/ennead/live/state.json')))"`
- [ ] **پورت 3000:** `curl -sf -m 5 http://localhost:3000/api/state` → JSON برمی‌گرداند
- [ ] **پورت 3011:** `curl -s -m 5 http://127.0.0.1:3011/healthz` → `ok`
- [ ] **pid موتور زنده:** `ps -p "$(cat /home/z/my-project/ennead/live/engine.pid)" -o pid,etime,cmd`
- [ ] **نگهبان‌ها مسلح:** `pgrep -f stack_guardian.py` و `pgrep -f stack_watchdog.sh`
- [ ] **pusher زنده:** `tail -3 /home/z/my-project/runs/state-pusher.log` → خط `ok` تازه (هر ~۸s)
- [ ] **چک سریع نگهبان:** `python3 /home/z/my-project/scripts/stack_guardian.py --once --dry` → `verdict=HEALTHY` (exit 0)
- بعد از recycle: node_modules با `npm ci` (~۱دقیقه) و `.next` از میرور باداوم برمی‌گردد — صبور باشید، rebuild/restart اضافه نگیرید؛ داشبورد و آینه بعد از تازه‌شدن state خودشان ظرف ثانیه‌ها زنده می‌شوند.

## ۵) قواعد هرگز + قاعدهٔ FLAT-only restart
1. **پروسه‌های revive معلق را نکشید.** `bash revive_stack.sh all` و `ensure_engines.sh`هایی که کامپوننتی spawn کرده‌اند، **والدِ همان کامپوننت‌اند** و تا ابد در `wait4()` می‌مانند (by design). `pkill -f revive_stack` = کشتن کل استک.
2. `ennead/live/state.lock` را لمس نکنید (قفل ضد-دوبارهٔ موتور، برای کل عمر پروسه).
3. `runs/live/*/trades.jsonl*` و `runs/live/*/session-*/` هرگز حذف/بازنویسی نشوند (منبع حقیقت شمارنده‌ها و کالبدشکافی).
4. `ennead/configs/live.json` فقط با A/B واقعی تغییر کند؛ برای هر تغییر پارامتر خواستهٔ صریح کاربر لازم است.
5. **قاعدهٔ FLAT-only restart:** ری‌استارت/استاپ موتور **فقط وقتی `aggregate.open_positions == 0`**:
   ```bash
   python3 -c "import json;print((json.load(open('/home/z/my-project/ennead/live/state.json','rb')).get('aggregate') or {}).get('open_positions'))"
   ```
   - اگر پوزیشن باز است: صبر کنید موتور خودش با TP/SL/مهاجرت ببندد؛ استاپِ clean فقط با `scripts/ennead-live-stop.sh` (هرگز `kill -9`).
   - اگر موتور wedged است (pid زنده + state کهنه + پوزیشن باز): قفل state.lock گرفته شده و spawn بی‌فایده است — **فقط انسان** (keeper هم در این حالت فقط هشدار می‌دهد، نه spawn).
   - اگر موتور مرده و پوزیشن باز: revive مجاز است ولی با هشدار — بوتِ موتور پوزیشن‌ها را به‌صورت restart-settle شده (tagged-synthetic) می‌بندد (by design؛ settlement نسخهٔ v6.0 هزینه‌ها را dedupe می‌کند).
6. همه‌چیز paper/dry-live است — هرگز سفارش واقعی.
7. نگهبان/واچ‌داگ/keeper هرگز چیزی نمی‌کشند؛ بازگردانی فقط با spawnِ idempotent است.

## ۶) فایل‌های حیاتی برای بازیابی پس از snapshot
| مسیر | نقش |
|---|---|
| `revive_stack.sh` + `ensure_engines.sh` | خودِ زنجیرهٔ احیا (جایگزینی‌اش فقط اتمی/atomic؛ هرگز حذف نشود) |
| `STACK_STATE.md` (این فایل) + `STACK-RECOVERY.md` | قرارداد بازیابی برای نشست بعدی |
| `scripts/stack_guardian.py`، `scripts/stack_watchdog.sh`، `scripts/stack_keeper.sh` | لایه‌های خودترمیمی (1 و 2) |
| `scripts/ennead-live-start.sh`، `scripts/ennead-live-stop.sh`، `scripts/state-pusher.py` + `scripts/state-pusher.json` | راه‌اندازی/توقف موتور و زنجیرهٔ آینهٔ عمومی |
| `ennead/configs/live.json` + بکاپ‌ها (`.v52/.v53/.v54-backup`، `.pre-v54.bak`)، `live-experiment.json`، `default.json` | کانفیگ‌ها؛ بازگشت اضطراری: `cp ennead/configs/live.json.v54-backup ennead/configs/live.json` + ری‌استارت FLAT |
| `ennead/RELEASES/` (v4.5 … v5.3.1 + notes-*.md) | باندل‌های نسخه برای بازگشت/مقایسه |
| `ennead/live/state.json` + `engine.pid` (+ اسنپ‌شات‌های `*.arch-v60`) | state موتور و pid قراردادی |
| `runs/live/*/trades.jsonl`، `runs/live/*/session-*/journal.jsonl`، `runs/archive-resets/` | دفتر طلایی و ژورنال‌ها (append-only، هرگز دست‌نخورده) |
| `engine-build-mirror/dash/dash-next` + `dashboard/.build-stamp` | بیلد باداوم داشبورد (بعد از recycle، بدون npm build) |
| `engine-state-mirror/`، `engine-host/paper_live.py`، `realdata/state/` | state و کد باداوم فیدهای VRC |
| `dashboard/` (سورس) | داشبورد (node_modules بعد از recycle با `npm ci` برمی‌گردد؛ در snapshot سنگین است) |
| `/tmp/dash-mirror`، `/tmp/guardian.lock`، `/tmp/revive.log` | **باداوم نیستند** — فقط لایهٔ گرم؛ پاک‌شدن‌شان فقط احیا را کندتر می‌کند |

## ۷) ماتریس عیب‌یابی (علامت → فرمان → راه‌حل)
| علامت | فرمان تشخیص | راه‌حل |
|---|---|---|
| سندباکس تازه recycle شده | `bash revive_stack.sh all` | خودِ فرمان احیا است (+ نگهبان و واچ‌داگ مسلح می‌شوند) |
| `state.json` کهنه (> 90s) | `bash scripts/stack_watchdog.sh --check` | واچ‌داگ/نگهبان/keeper خودشان revive می‌زنند؛ اگر pid زنده + کهنه + پوزیشن باز → wedged با قفل: فقط انسان |
| داشبورد :3000 پایین | `curl -s -m 5 localhost:3000/api/state` | revive (`.next` از میرور باداوم؛ node_modules از `npm ci`) — خودترمیم |
| :3011 پایین | `curl -s 127.0.0.1:3011/healthz` | revive → `ensure_engines.sh` (میزبان/استیت VRC از میرورهای باداوم) |
| آینهٔ عمومی کهنه | `tail -5 runs/state-pusher.log` | اگر `ok` و تازه → هیچ. اگر pusher مرده → revive. اگر `engine stale` → موتور را احیا کن؛ آینه خودش تازه می‌شود |
| pusher wedged | لاگ: `no successful push for 900s … exiting 1` | خودش می‌میرد تا revive راه‌اندازیش کند — رفتار صحیح |
| «قطع» در داشبورد ولی موتور زنده | `stat -c %y ennead/live/state.json` | اگر تازه است → مشکل سمت کلاینت/پروکسی؛ صفحه خودش reload می‌کند |
| `another ENNEAD supervisor already holds … state.lock` در engine.log | — | بی‌ضرر — spawn تکراری خورده شد؛ موتور واقعی = pid داخل `engine.pid` |
| `EADDRINUSE` در prod.log | `ss -ltn \| grep 3000` | spawn تکراری next-server؛ بی‌ضرر، یکی می‌ماند |
| engine.log غول شد | `ls -la ennead/live/engine.log*` | واچ‌داگ در ۲۵MB کپ می‌کند (`engine.log.1`) |
| دیسک > ۷۰٪ | `df -h /` · `du -sh runs dashboard` | آرشیو `runs/v4x-validation*` و `runs/calib` (ژورنال‌های `runs/live` دست‌نخورده) |
| سلامت نگهبان | `tail -5 runs/guardian.log` | باید هر ۶۰s خط `verdict=HEALTHY` بدهد؛ اگر پروسه نیست → `revive_stack.sh all` (گاردین را دوباره مسلح می‌کند) |

## ۸) ریست امن آمار (بدون دست‌زدن به ژورنال‌ها)
فقط وقتی FLAT (`open_positions == 0`):
```bash
bash /home/z/my-project/scripts/ennead-live-stop.sh
TS=$(date -u +%Y%m%dT%H%M%SZ); ARC=/home/z/my-project/runs/archive-resets/reset-$TS
mkdir -p "$ARC"
cp -a /home/z/my-project/ennead/live/state.json "$ARC/state.json"
for S in BTCUSDT ETHUSDT SOLUSDT XRPUSDT DOGEUSDT; do
  [ -f "/home/z/my-project/runs/live/$S/trades.jsonl" ] && mv "/home/z/my-project/runs/live/$S/trades.jsonl" "$ARC/$S-trades.jsonl"
done
rm -f /home/z/my-project/ennead/live/state.json
bash /home/z/my-project/revive_stack.sh all   # سپس تأیید: trades==0, equity==50000
```
چرا هر دو؟ آمار از `state.json` (persist) + دفتر باداوم بازسازی می‌شود و **دفتر برنده می‌شود اگر بزرگ‌تر باشد**؛ session تازه آمار را صفر نمی‌کند.

## ۹) URLها و کرون‌ها
- داشبورد محلی: `http://localhost:3000` · آینهٔ عمومی: `https://ennead-engine-stdz.zai-ai.site` (توکن ingest: `scripts/state-pusher.json`)
- سالمی سریع: `curl -s localhost:3000/api/state` (باید `engine_status:"running"` و سن < ۲۰s) · `curl -s 127.0.0.1:3011/healthz` → `ok` · `bash scripts/stack_watchdog.sh --check` · `python3 scripts/stack_guardian.py --once --dry`
- کرون بیرونی (لایهٔ ۲): هر ۵ دقیقه `stack_watchdog.sh --ensure` + `stack_keeper.sh all` (گزارش فقط هنگام اقدام/شکست) + کیپرهای قدیمی‌تر (idempotent و بی‌ضرر) + پایش وتوی نفس/کالیبراسیون (فقط‌خواندنی).

## ۱۰) یادداشت نسخه
- **v56 (2026-12-15):** ضد-ری‌سایکل چندلایه — واچ‌داگ bash (2-c) + نگهبان python `stack_guardian.py` (2-b، همین فایل از این پس مرجع) + `wd_ensure`/`guardian_ensure` در revive + flock برای npm ci/build + کرون پلتفرمی (لایهٔ ۲) + این قرارداد بازیابی.
- **رفع باگ‌های v56:** coroner دیگر کندل‌های بازپخش warmup را نمی‌شمارد؛ بازیابی مقیاس سقف‌پین در fovea فعال شد؛ سقف value_mult سایزینگ ۱٫۲ شد؛ `probe.after_bars` 12→8؛ `breath.min_sl_pct` 0.10→0.12.
- **ریست اپوک:** آمار از صفر (آرشیو کامل در `runs/archive-resets/`)؛ ژورنال‌ها دست‌نخورده.
- تاریخچه مرگ‌های ری‌سایکل: ~۴ مورد؛ آخرین 2026-12-14 23:12 (بازگشت سندباکس 2026-12-15 ~03:11).
