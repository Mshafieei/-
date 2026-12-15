# ENNEAD/VRC — استک معاملاتی کاغذی (Paper / Dry-Live)

> ENNEAD paper-trading scalping engine (1-minute candles, 5 symbols) with a
> Persian-RTL Next.js operations dashboard, VRC watchdog and a complete
> ops / autopsy / A-B validation toolchain. No real orders are ever placed.

موتور اسکالپ کاغذی روی کندل ۱ دقیقه‌ای با ۵ نماد (BTC, ETH, SOL, XRP, DOGE)، داشبورد عملیات Next.js، واچ‌داگ VRC و زنجیرهٔ کامل ابزارهای نگهداری، کالبدشکافی معاملات و اعتبارسنجی A/B.

## هشدار مهم

- کل سیستم **dry-live کاغذی** است: دفتر کاغذی (PaperBook) fills را به‌صورت محلی مدل می‌کند و **هرگز سفارش واقعی** در هیچ صرافی ثبت نمی‌شود.
- دادهٔ بازار صرفاً از اندپوینت‌های **عمومی** صرافی خوانده می‌شود (بدون احراز هویت).

## ساختار پروژه

| مسیر | نقش |
|---|---|
| `ennead/` | موتور اصلی — `bots/` (fovea، trigger، gatekeeper، breath، assayer، coroner، echo، scribe، immune، maestro، cortex)، `core/`، `agents/`، `agent_core/`، `ai/`، `data/`، `configs/`، `examples/`، `tools/` |
| `dashboard/` | داشبورد عملیات — ترمینال تاریک RTL فارسی (Next.js 16 / React 19 / lightweight-charts / Tailwind 4 / وزیرمتن) |
| `vrc/`، `vrc-scalp-v199/`، `vrc_scalp/` | اجزای VRC و نسخهٔ v1.9.9 (واچ‌داگ :3011، پژوهش، infra، بستهٔ توزیع) |
| `scripts/` | ابزارهای عملیاتی: keeper/revive، کالبدشکافی معاملات، اعتبارسنجی A/B، کالیبراسیون، استقرار |
| `engine-host/` | میزبان paper-live موتور |
| `mini-services/` | سرویس engine-watchdog |
| `public-site/` | آینهٔ عمومی state (سرور Python استاندارد + صفحهٔ استاتیک) |
| `realdata/`، `engine-state-mirror/` | دادهٔ واقعی replay و آینهٔ نتایج تست exectest |
| `RELEASES/` | یادداشت‌های انتشار نسخه‌ها و پیوست‌های اعتبارسنجی |
| `download/` | گزارش‌های تحویلی (کالبدشکافی، بازبینی مهندسی) |
| `runs/` (فقط `**/trades.jsonl*`) | **دفتر طلایی معاملات** — بقیهٔ دادهٔ اجرایی مستثناست |
| `STACK_STATE.md`، `STACK-RECOVERY.md`، `AGENTS.md` | کتابچهٔ عملیات، راهنمای بازیابی، راهنمای ایجنت‌ها |
| `revive_stack.sh`، `ensure_engines.sh` | احیای idempotent کل استک و راه‌اندازی موتورها |

## راه‌اندازی سریع

```bash
# موتور (dry-live)
bash scripts/ennead-live-start.sh      # شروع
bash scripts/ennead-live-status.sh     # وضعیت
bash scripts/ennead-live-stop.sh       # توقف (فقط در حالت FLAT)

# داشبورد (پورت 3000)
cd dashboard && npm ci && npm run build && npm start

# نگهبان واحد: چک سلامت → احیا فقط از مسیر مشروع
bash scripts/stack_keeper.sh

# احیای کامل idempotent (هرگز چیزی را نمی‌کشد)
bash revive_stack.sh all

# اعتبارسنجی A/B روی دادهٔ واقعی — قبل از هر تغییر پارامتر live.json
python3 scripts/ennead_v45_validation.py
```

نکته‌ها:

- کرون‌های نگهبان (چک هر ۵/۱۰ دقیقه) سمت پلتفرم پیکربندی می‌شوند و جزو مخزن نیستند.
- قواعد سلامت (ری‌استارت فقط FLAT، عدم بازنویسی دفتر طلایی، عدم لمس `state.lock`) در `STACK-RECOVERY.md` آمده‌اند.
- پیش‌نیازها: Python 3.12+ برای موتور و Node.js برای داشبورد (`dashboard/package-lock.json` کامل است).

## مستندات کلیدی

- `STACK_STATE.md` — کتابچهٔ عملیات جاری استک
- `STACK-RECOVERY.md` — معماری یک‌خطی + پروتکل بازیابی بعد از ری‌سایکل
- `RELEASES/` — تاریخچهٔ نسخه‌ها (v4.5 «اسکالپ صادق» → v5.x → v54/v55/v56)
- `ennead/README.md`، `vrc/README.md`، `vrc/SECURITY-NOTE.md`

## امنیت — فایل‌های عمداً خارج از مخزن

| فایل / پوشه | دلیل |
|---|---|
| `.env` | متغیرهای محرمانهٔ محیط اجرا |
| `scripts/state-pusher.json` | حاوی توکن — الگوی بدون سکرت: `scripts/state-pusher.example.json` |
| `scripts/build_public_site_stage.sh` | حاوی توکن ingest آینهٔ عمومی — الگو: `scripts/build_public_site_stage.example.sh` |
| `RELEASES/public-site-v3/build_public_site_stage.sh` | کپی release حاوی همان توکن |
| `RELEASES/public-site-v3/start.sh.example` | فایل «الگو» که توکن واقعی در آن جاافتاده |
| `download/ENNEAD-v55-stack.zip` | آرشیو snapshot شامل `state-pusher.json` و توکن |
| `runs/` (به‌جز `trades.jsonl*`) | ~۳۵۴MB دادهٔ اجرایی (ژورنال سشن، state، لاگ) |
| `ennead/live/*.json` و `ennead/live-exp/` | حالت اجرایی موتور — در زمان اجرا بازتولید می‌شود (فقط `*.md` مستندات منتقل شده) |
| `engine-build-mirror/` | کش گرم `node_modules/.next` برای احیای سریع داشبورد — بازتولید: `npm ci && next build` |
| `skills/`، `upload/`، `upload_extracted/`، `tool-results/`، `.zcode-site*` | زیرساخت سندباکس — جزو پروژه نیستند |

## شناسنامهٔ انتقال

- شاخه: `main`
- کامیت آغازین: `Initial full project transfer` (۲۰۲۶-۱۲-۱۵)
- منبع: محیط عملیاتی زندهٔ سندباکس؛ کد، پیکربندی، ابزار و مستندات به‌طور کامل منتقل شده‌اند و فقط اسرار و دادهٔ اجرایی حجیم عمداً مستثنا مانده‌اند (فهرست بالا).
