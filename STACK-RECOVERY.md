# بازیابی استک ENNEAD — راهنمای پایدار (v55 — 2026-12-14)

## معماری یک‌خطی
موتور ENNEAD (کاغذی/dry-live، کندل 1m، ۵ نماد BTC/ETH/SOL/XRP/DOGE) → `ennead/live/state.json` هر ~۲s → `scripts/state-pusher.py` هر ~۸s → آینهٔ عمومی `ennead-engine-stdz.zai-ai.site/api/ingest` → داشبورد عمومی کاربر. واچ‌داگ VRC روی :3011، داشبورد محلی Next.js روی :3000، موتور آزمایشی bug-hound (config `live-experiment.json` → `runs/exp`، کاملاً ایزوله).

## قانون طلایی بعد از هر ری‌استارت/ری‌سایکل سندباکس
سندباکس با هر ری‌سایکل همهٔ پروسه‌ها را می‌کشد؛ فایل‌ها می‌مانند. فقط این را اجرا کن:

```bash
bash /home/z/my-project/scripts/stack_keeper.sh
# چک-همه (سن state<30s، پورت 3000/3011، /api/state، /healthz، لاگ pusher)
# → فقط اگر ناسالم باشد revive_stack.sh را صدا می‌زند → تأیید → ۳ تلاش
# → لاگ مهر-زمانی‌دار در runs/keeper.log — کد خروج: 0=سالم 1=احیاشده 2=شکست
```

معادل قدیمی: `bash /home/z/my-project/revive_stack.sh all` (idempotent، هرگز چیزی را نمی‌کشد).
کرون‌های بیرونی خودشان تیک می‌زنند: **571400** (هر ۵ دقیقه، revive+verify) و **574264** (هر ۱۰ دقیقه، stack_keeper).

## هرگز (قوانین سلامت)
1. **پroseهای revive معلق را نکشید** — والدِ موتورها هستند؛ کشتنشان = کشتن موتور.
2. `ennead/live/state.lock` را لمس نکنید (قفل ضد-تکرار موتور).
3. بدون A/B روی دادهٔ واقعی (`python3 scripts/ennead_v45_validation.py`) پارامتر `live.json` را شل نکنید.
4. `runs/live/*/trades.jsonl*` را هرگز بازنویسی نکنید (دفتر طلایی معاملات).
5. موتور فقط FLAT ری‌استارت شود (`aggregate.open_positions == 0`).
6. همه‌چیز dry-live کاغذی است — هرگز سفارش واقعی.

## اجزای کلیدی
| فایل | نقش |
|---|---|
| `scripts/stack_keeper.sh` | نگهبان واحد: چک → احیا (فقط از مسیر revive) → تأیید ×۳ → `runs/keeper.log` |
| `revive_stack.sh` | احیای idempotent کل استک — v4.7: مهر زمانی، هشدار FLAT هنگام spawn، curl -sf، چرخش prod.log، لنگر pgrep |
| `scripts/state-pusher.py` (v3) | توقف heartbeat وقتی موتور مرده (آینه صادقانه کهنه می‌شود) + `mirror_state_age_secs` در payload + خودکشی wedge بعد از ۹۰۰s برای ری‌استارت توسط نگهبان |
| `scripts/apply_v55_config.py` | تغییرات v55: باند breath (min_sl 0.12→0.10، min_tp 0.10→0.06) + هم‌راستاسازی آنتی‌بادی cod_103 (0.38/0.7→0.10/0.35) + `assayer.probe.after_bars` 20→12 + به‌روزرسانی `_doc` کارمزد |
| `ennead/configs/live.json.v54-backup` | بازگشت: `cp` آن روی `live.json` + ری‌استارت FLAT |
| `scripts/ennead_v45_validation.py` | هارنس A/B (نوار v43، ~۳ دقیقه) — بازوی B = live.json فعلی |
| `scripts/fix_stale_stack.sh` | تشخیص کامل قطع + احیا + تأیید آینهٔ عمومی |

## تشخیص سریع مشکلات
- سن `state.json` > 30s → موتور مرده/wedged → `stack_keeper.sh`
- pusher زنده ولی آینه کهنه و state ممدود → heartbeat معلق است (رفتار صادقانهٔ v3) → موتور را احیا کن؛ خودِ آینه تازه می‌شود
- dash :3000 پایین → `revive_stack.sh all` (node_modules از mirror گرم یا npm ci؛ `.next` از mirror باداوم)
- لاگ‌های احیا: `runs/keeper.log` (باداوم، منبع حقیقت قطعی‌ها)، `/tmp/revive*.log` (پس از ری‌سایکل پاک می‌شوند)
- گزارش قطعی‌های تاریخی: `runs/keeper.log` + گپ‌های mtime در `runs/state-pusher.log`

## تاریخچهٔ نسخه‌ها
- v4.5 «اسکالپ صادق» → v5.0 گیت‌های سمت‌دار → v5.3 shadow detections → **v54 (2026-12-14 05:01): پروفایل BR2** (focus 0.08، min_z 0.8، min_edge 0.06، toll سازندهٔ 4bps، باند breath 0.12–0.35/0.10–0.30) → **v55: اصلاح باند breath به هندسهٔ واقعی بازار + سخت‌سازی زیرساخت ضد ری‌سایکل** (این سند).
