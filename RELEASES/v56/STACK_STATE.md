# STACK_STATE.md — قرارداد بازیابی استک ENNEAD (v56 — 2026-12-15)

> این فایل «قرارداد بازیابی» است. هر نشست/ایجنتی که بعد از snapshot/recycle سندباکس بوت می‌شود، فقط همین فایل را می‌خواند و اجرا می‌کند. همه‌چیز باداوم روی دیسک است (زیر /home/z/my-project)؛ هیچ حالتی فقط در حافظه یا /tmp نیست.

## 0) دستور اول (فقط همین یک خط)
```bash
bash /home/z/my-project/revive_stack.sh all
```
idempotent است، هرگز چیزی را نمی‌کشد و همیشه exit 0 می‌دهد. بعد از آن:
`bash /home/z/my-project/scripts/stack_keeper.sh all` برای تأیید (exit 0=سالم، 1=احیاشده، 2=شکست).
هر revive خودش واچ‌داگ درون‌صندوقی ۶۰ثانیه‌ای را هم مسلح می‌کند (`scripts/stack_watchdog.sh` از طریق `wd_ensure`).

## 1) چه چیزی اجرا می‌شود (پس از احیا)
| جزء | پروسه | پورت/URL | pidfile / لاگ |
|---|---|---|---|
| موتور ENNEAD (dry-live، ۵ نماد، کندل 1m) | `python3 -m ennead.tools.run_live --config ennead/configs/live.json` | — | `ennead/live/engine.pid` (موتور خودش می‌نویسد)، `ennead/live/engine.log` (سقف ۲۵MB توسط واچ‌داگ) |
| دیده‌بان VRC (bun) | `bun run start` در `mini-services/engine-watchdog` | `127.0.0.1:3011` (`/healthz`→`ok`، `/ensure`) | `mini-services/engine-watchdog/watchdog.{log,out}` |
| ۴ موتور فید VRC | `realdata/paper_live.py --symbol {BTC,SOL,DOGE}USDT --profile honest` + `exectest_BTCUSDT` | — | state در `realdata/state/`، میرور باداوم `engine-state-mirror/` |
| داشبورد محلی (Next.js prod) | `npm start` (= `next start -H 0.0.0.0 -p 3000`) | `http://localhost:3000` (سالمی: `/api/state`) | `dashboard/prod.log` (سقف ۵MB) |
| state-pusher (آینه عمومی) | `python3 scripts/state-pusher.py` | push هر ~۸s به `https://ennead-engine-stdz.zai-ai.site/api/ingest` | `runs/state-pusher.log` (سقف ۵۱۲KB) |
| موتور آزمایشی bug-hound | `run_live --config ennead/configs/live-experiment.json` (ایزوله: `runs/exp`، `ennead/live-exp/`) | — | `ennead/live-exp/engine.log` |
| واچ‌داگ استک (v56) | `bash scripts/stack_watchdog.sh` | — | `runs/watchdog.log`، `runs/watchdog.pid` |

state قراردادی: `ennead/live/state.json` (هر ~۲s بازنویسی اتمی). دفتر طلایی معاملات: `runs/live/<SYM>/trades.jsonl` (append-only). ژورنال‌ها: `runs/live/<SYM>/session-*/journal.jsonl`. آرشیو اپوک‌های قبلی: `runs/archive-resets/` و `*.arch-v60` / `*.arch-v56`.

## 2) هرگز (قوانین سلامت — نقض هرکدام قبلاً موتور را کشته)
1. **پروسه‌های revive معلق را نکشید.** `bash revive_stack.sh all` و `ensure_engines.sh`هایی که کامپوننتی spawn کرده‌اند، والدِ همان کامپوننت‌اند و تا ابد در `wait4()` می‌مانند (by design). `pkill -f revive_stack` = کشتن استک.
2. `ennead/live/state.lock` را لمس نکنید (قفل ضد-دوبارهٔ موتور، برای کل عمر پروسه).
3. `runs/live/*/trades.jsonl*` و `runs/live/*/session-*/` هرگز حذف/بازنویسی نشوند (منبع حقیقت شمارنده‌ها و کالبدشکافی).
4. `ennead/configs/live.json` فقط با A/B واقعی (`scripts/ennead_v45_validation.py`) تغییر کند؛ خواستهٔ صریح کاربر برای هر تغییر پارامتر لازم است.
5. موتور فقط FLAT ری‌استارت شود (`aggregate.open_positions == 0`)؛ استاپ clean فقط با `scripts/ennead-live-stop.sh` (هرگز `kill -9`).
6. همه‌چیز paper/dry-live است — هرگز سفارش واقعی.
7. بدون نیاز rebuild/restart نگیرید: داشبورد و آینه بعد از احیای موتور خودشان ظرف ثانیه‌ها زنده می‌شوند (بنر «قطع» با تازه‌شدن mtimeِ state.json پاک می‌شود).

## 3) ریست امن آمار (بدون دست‌زدن به ژورنال‌ها)
فقط وقتی FLAT:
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

## 4) URLها و کرون‌ها
- داشبورد محلی: `http://localhost:3000` · آینه عمومی: `https://ennead-engine-stdz.zai-ai.site` (توکن ingest: `scripts/state-pusher.json`)
- سالمی سریع: `curl -s localhost:3000/api/state` (باید `engine_status:"running"` و سن < ۲۰s) · `curl -s 127.0.0.1:3011/healthz` → `ok` · `bash scripts/stack_watchdog.sh --check`
- کرون بیرونی: keeper v2 هر ۵ دقیقه (`stack_watchdog.sh --ensure` + `stack_keeper.sh all`؛ گزارش فقط یک خط فارسی هنگام اقدام/شکست) + کیپرهای قدیمی‌تر (571400/574264 اگر هنوز فعال باشند — idempotent و بی‌ضرر) + پایش وتوی نفس/کالیبراسیون (فقط‌خواندنی).
- سند کامل نسخه‌ها: `STACK-RECOVERY.md`، `RELEASES/ennead-v55/NOTES-v55.md`، باندل باداوم این نسخه: `RELEASES/v56/`

## 5) ماتریس عیب‌یابی (علامت → فرمان → راه‌حل)
| علامت | فرمان تشخیص | راه‌حل |
|---|---|---|
| سندباکس تازه recycle شده | `bash revive_stack.sh all` | خودِ فرمان احیا است (+ واچ‌داگ مسلح می‌شود) |
| `state.json` > 90s کهنه | `bash scripts/stack_watchdog.sh --check` | واچ‌داگ/keeper خودش revive می‌زند؛ اگر pid زنده + کهنه + پوزیشن باز → wedged با قفل: فقط انسان (کشتن ممنوع) |
| داشبورد :3000 پایین | `curl -s -m 5 localhost:3000/api/state` | revive (node_modules از npm ci ~۱دقیقه؛ .next از میرور باداوم `engine-build-mirror/dash/dash-next`) — خودترمیم |
| :3011 پایین | `curl -s 127.0.0.1:3011/healthz` | revive → `ensure_engines.sh` (میزبان/استیت VRC از میرورهای باداوم) |
| آینه عمومی کهنه | `tail -5 runs/state-pusher.log` | اگر `ok` می‌دهد و آینه تازه است → هیچ. اگر pusher مرده → revive. اگر `engine stale` → موتور را احیا کن؛ آینه خودش تازه می‌شود |
| pusher wedged | لاگ: `no successful push for 900s … exiting 1` | خودش می‌میرد تا revive راه‌اندازیش کند — رفتار صحیح |
| «قطع» در داشبورد ولی موتور زنده | `stat -c %y ennead/live/state.json` | اگر تازه است → مشکل سمت کلاینت/پروکسی؛ صفحه خودش reload می‌کند (حداکثر ۲ بار) |
| `another ENNEAD supervisor already holds … state.lock` در engine.log | — | بی‌ضرر — spawn تکراری خورده شد؛ موتور واقعی = pid داخل `engine.pid` |
| `EADDRINUSE` در prod.log | `ss -ltnp | grep 3000` | spawn تکراری next-server؛ بی‌ضرر، یکی می‌ماند |
| engine.log غول شد | `ls -la ennead/live/engine.log*` | واچ‌داگ در ۲۵MB کپ می‌کند (`engine.log.1`) |
| دیسک > ۷۰٪ | `df -h /` · `du -sh runs dashboard` | آرشیو `runs/v4x-validation*` و `runs/calib` (ژورنال‌های runs/live دست‌نخورده) |

## 6) نکته‌های /tmp (بعد از هر recycle پاک می‌شود)
`/tmp/dash-mirror` و `/tmp/vrc-state-mirror` فقط لایهٔ «گرم»‌اند؛ مسیر باداوم: `engine-build-mirror/dash/dash-next`، `engine-host/paper_live.py`، `engine-state-mirror/`. هزینهٔ پاک شدن /tmp فقط کندتر شدن احیای داشبورد است (npm ci).

## 7) خلاصهٔ v56 (این نسخه)
- **رفع باگ کالبدشکافی‌شده:** coroner دیگر کندل‌های بازپخش warmup را در ساعت‌های CoD-190/191 نمی‌شمارد (قبلاً ۱۵ گواهی در ۲ ثانیهٔ بوت → آنتی‌بادی اشتباه → پهن‌شدن باند breath)؛ بازیابی مقیاس سقف‌پین در fovea فعال شد (با ic_block=0 هرگز دوباره یاد نمی‌گرفت)؛ سقف value_mult سایزینگ ۱٫۲ شد.
- **کانفیگ:** probe.after_bars 12→8 (پروب‌ها از قحطی زمانی در نشست‌های کوتاه نجات یافتند)؛ breath.min_sl_pct 0.10→0.12 (هم‌تراز کف وتوی هزینه 4bps/0.35)؛ quality_floor_ratio صریح شد.
- **ضد-ری‌سایکل:** واچ‌داگ درون‌صندوقی + wd_ensure در revive + flock برای npm ci/build + این فایل + باندل `RELEASES/v56/`.
- **ریست اپوک:** آمار از صفر (آرشیو کامل در `runs/archive-resets/`)؛ ژورنال‌ها دست‌نخورده.
- بازگشت اضطراری: `cp RELEASES/v56/config/live.json.v54-backup ennead/configs/live.json` + ری‌استارت FLAT.
