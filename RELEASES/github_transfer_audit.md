# گزارش ممیزی انتقال پروژه به GitHub — ENNEAD Trading Stack
**تاریخ:** ۲۰۲۶-۱۲-۱۵ ۰۴:۵۰ UTC · **نوع ممیزی:** فقط-خواندنی (هیچ فایل/پروسه‌ای تغییر/حذف نشد) · **ابزار:** `scripts/github_transfer_audit.py`

---

## ۱) تأیید دسترسی و مسیر پروژه

- **مسیر اصلی Workspace:** `/home/z/my-project`
- **دسترسی به فایل‌های واقعی: تأیید می‌شود.** سند: موتور معاملاتی همین الان از همین فایل‌ها در حال اجراست (pid 1153، `ennead/tools/run_live.py` + `ennead/configs/live.json`)، داشبورد Next.js روی پورت 3000 پاسخ 200 می‌دهد و ژورنال‌های زندهٔ معاملات در `runs/live/*/session-*/journal.jsonl` نوشته می‌شوند. نیازی به آپلود ZIP نیست.

## ۲) تعداد کل فایل‌ها و پوشه‌ها

| بخش | فایل | پوشه | حجم |
| --- | --- | --- | --- |
| **کل Workspace** | **۷,۴۷۰** | **۱,۸۴۷** | **۶۰۵٫۵ MB** |
| — از آن: `.git/` (تاریخچه) | ۲,۳۶۴ | ۲۶۷ | ۱۲۴٫۴ MB |
| — از آن: داده‌های اجرایی `runs/` | ۲,۴۰۹ | ۱,۰۱۸ | ۳۶۰٫۸ MB |
| — از آن: `skills/` (محیط، نه پروژه) | ۵۸۶ | ۱۹۴ | ۲۳٫۸ MB |

## ۳) ساختار کامل پوشه‌ها (با نقش)

```
/home/z/my-project/
├── ennead/                  ← موتور معاملاتی (392 فایل، 13.3MB)
│   ├── engine.py            هستهٔ موتور (263 LOC)
│   ├── bots/                ۱۳ بات تصمیم/ریسک (10,428 LOC) — جدول بخش ۴
│   ├── core/                config/types/events (457 LOC)
│   ├── data/                feed/livefeed/account — اتصال دیتای صرافی (613 LOC)
│   ├── tools/               run_live(1111)/audit/live_state (2,198 LOC)
│   ├── ai/                  adaptive/agents (815 LOC)
│   ├── agent_core/          هستهٔ ایجنت v2: kernel/execution_engine/trading_interface + ۲ تست
│   ├── agents/              ۱۱ سند طراحی بات‌ها (md)
│   ├── configs/             live.json + live-experiment + default + ۴ بکاپ نسخه‌ای
│   ├── examples/            replay_demo.py
│   ├── live/ , live-exp/    ⚠ state.json/engine.log زمان اجرا (باید gitignore شود)
│   ├── backup-v54…, backup-v60…  ⚠ پوشه‌های بکاپ کد
│   └── RELEASES/            اسنپ‌شات v4.5 … v5.3.1 (نسخه‌های تاریخی)
├── dashboard/               ← داشبورد Next.js (۳۵ فایل سورس) — بخش ۵
├── realdata/                ← کلاینت‌های paper-trading اتصال Bybit (paper_live.py + replay.py + state/)
├── vrc_scalp/               ← کتابخانهٔ پایتونی VRC (۲۳ ماژول: strategy/risk/edge/regime/…)
├── vrc/  و  vrc-scalp-v199/ ← ⚠ دو نسخهٔ تقریباً یکسان (فقط ۱ فایل تفاوت) — حذف تکرار لازم
├── mini-services/           ← engine-watchdog (TypeScript) + ⚠ خودکامیت‌کنندهٔ git
├── public-site/             ← سرور آینهٔ عمومی state
├── engine-host/             ← paper_live.py (میزبانی موتور)
├── scripts/                 ← ابزارهای عملیاتی/اعتبارسنجی/ممیزی (۳۷۷ فایل؛ شامل pe-v4-work و docx-report غیرمرتبط)
├── RELEASES/                ← سندهای نسخه + اسنپ‌شات v56 + public-site-v3
├── engine-build-mirror/     ← ⚠ آرتیفکت بیلد داشبورد (۳۰MB؛ tracked در git!)
├── engine-state-mirror/     ← ⚠ میرور state که واچ‌داگ خودکار commit می‌کند
├── runs/                    ← ⚠ ژورنال‌ها/لگ‌های خصوصی معاملات (۳۶۰MB؛ ۲,۳۸۹ فایل tracked!)
├── upload/ , upload_extracted/  ← ⚠ فایل‌های خصوصی کاربر (تصاویر/ZIPها؛ tracked!)
├── download/ , tool-results/ , skills/  ← خروجی‌ها/محیط (gitignore)
├── revive_stack.sh , ensure_engines.sh , STACK_STATE.md , STACK-RECOVERY.md , AGENTS.md
├── .zcode-site.json         متادیتای استقرار (siteId/domainLabel)
├── .env                     ⚠ فایل حساس (DATABASE_URL) — متأسفانه tracked!
└── .gitignore               فقط ۳ خط (ناقص)
```

## ۴) فایل‌های موتور معاملاتی (`ennead/bots/` — ۱۰,۴۲۸ LOC)

| فایل | LOC | نقش |
| --- | --- | --- |
| fovea.py | 1,667 | تشخیص لحظه‌ای (فووِیا — زنجیرهٔ گیت edge→z→cost→ic) |
| immune.py | 1,205 | سیستم ایمنی/گشت سلامت |
| breath.py | 993 | براکت SL/TP تنفسی (مدیریت ریسک هندسی) |
| maestro.py | 991 | سیاست نشست (هالت روزانه/تیلت/کدنس) |
| coroner.py | 980 | کالبدشکافی معاملات (CoD) |
| gatekeeper.py | 795 | ماشین حالت پوزیشن + سایزینگ (تنها لمس‌کنندهٔ پول) |
| assayer.py | 730 | قیمت‌گذاری اطلاعات (لنز/پروب) |
| echo.py | 654 | خروج (پژواک تز ورود) |
| trigger.py | 676 | گیت اشمیت ورود (θ_hi/θ_lo/refractory) |
| cortex.py | 478 | یکپارچه‌ساز agent_core |
| scribe.py | 561 | ژورنال فقط-الحاق |

+ `core/` (types 219, events 164, config 74) · `data/` (livefeed 334, account 140, feed 139 — اتصال فید صرافی) · `tools/` (run_live 1,111, live_state 563, audit 471) · `ai/` (agents 595, adaptive 211) · `agent_core/` (kernel, execution_engine, trading_interface + تست‌های integration) · `engine.py` (263)

## ۵) فایل‌های داشبورد (`dashboard/` — ۳۵ فایل)

- **استک:** Next.js 16 (App Router) + React 19 + TypeScript 5 + Tailwind 4 + lightweight-charts 4.2.3 + فونت وزیرمتن (RTL فارسی، دارک)
- **Frontend:** `app/page.tsx`، `app/layout.tsx`، ۱۰ کامپوننت (`Header, KpiStrip, BotGrid, SymbolPanel, PriceChart, PositionCard, TradesTab, SignalsList, ForensicsTab, VrcPanel, ui`)، `lib/` (useEnnead, types, signals, vrc, format, labels)، `globals.css`
- **Backend (API routes):** `app/api/state/route.ts` (state موتور)، `app/api/vrc/route.ts`، `app/api/engine/ensure/route.ts`، `app/api/engine/vrc/route.ts`، + `instrumentation.ts`
- **کانفیگ:** `package.json`، `tsconfig.json`، `next.config.mjs`، `postcss.config.mjs`
- ⚠ `prod.log` و `.npmci.lock` نباید tracked باشند

## ۶) Backend / Frontend / ماژول‌های تصمیم و ریسک و اتصال صرافی

- **Backend پایتون:** `ennead/` (موتور + ۱۳ بات تصمیم/ریسک) + `realdata/paper_live.py` (کلاینت paper معاملات Bybit — ۴ پروسهٔ فعال) + `realdata/replay.py` + `engine-host/paper_live.py` + `public-site/server.py` (آینهٔ عمومی)
- **Backend TS:** `mini-services/engine-watchdog/index.ts` (واچ‌داگ ۳۰۱۱ + ⚠ خودکامیت‌کنندهٔ git)
- **Frontend:** `dashboard/` (تنها UI)
- **مدیریت ریسک:** breath.py (براکت/راچت/شوک) + gatekeeper.py (سایزینگ/دوکلید) + maestro.py (هالت/تیلت) + `vrc_scalp/risk.py`
- **اتصال صرافی:** `ennead/data/livefeed.py + feed.py + account.py` (فید کندل) و `realdata/paper_live.py` (اجرای کاغذی) — **بدون کلید API واقعی** (فقط اندپوینت‌های عمومی paper؛ ارجاع‌ها کدیند نه لیترال)

## ۷) تست‌ها و تنظیمات

**تست‌ها (۸+ فایل واقعی پروژه):** `ennead/agent_core/tests/` (test_integration.py, test_v2_engine.py) · `scripts/test_assayer_smoke.py`, `test_livefeed_scratch.py`, `test_scale_learner_v51.py`, `test_scale_reset_v531.py` · هارنس‌های اعتبارسنجی `scripts/ennead_v4…v54_validation.py` (۱۰ نسخه) · `vrc_scalp/validity.py` · `vrc/research/test_fs_stress.py`
**تنظیمات:** `ennead/configs/` (live.json فعال + default + live-experiment + ۴ بکاپ v52/v53/v54/pre-v54) · `dashboard/` کانفیگ‌ها · `scripts/state-pusher.json` ⚠ حاوی توکن · `.zcode-site.json`

## ۸) فایل‌های حساس و محافظت‌شده (مهم‌ترین بخش گزارش)

### 🔴 اسرار واقعی — الان داخل git هستند (هم فایل، هم تاریخچه!)
| فایل | نوع راز | در git | در تاریخچه |
| --- | --- | --- | --- |
| `.env` | DATABASE_URL (مقدار ۳۶ کاراکتری) | **بله — tracked** | ۲ کامیت |
| `scripts/state-pusher.json` | **توکن احراز آینهٔ عمومی** | **بله — tracked** | ۲ کامیت |
| `scripts/__pycache__/state-pusher.cpython-312.pyc` | بایت‌کد با توکن داخلش | بله (۴۴ pyc tracked) | ۱۱ کامیت |

**نتیجهٔ الزامی:** حتی اگر الان untrack شوند، در ۹۸ کامیتِ تاریخچه باقی می‌مانند → قبل از هر push عمومی: **(۱) چرخش/ابطال توکن آینه، (۲) پاکسازی تاریخچه یا ساخت ریپوی تمیز.**

### 🟠 داده‌های خصوصی (راز نیستند ولی نباید عمومی شوند)
- `runs/` — ۲,۳۸۹ فایل ژورنال/تاریخچهٔ کامل معاملات خصوصی (۳۶۰MB)
- `upload/` — ۳۸ فایل خصوصی کاربر (تصاویر شخصی IMG_*.png، ZIPها) + `upload_extracted/` (۲۲۴)
- `ennead/live/` + `dashboard/prod.log` + `runs/state-pusher.log` — state/لگ زمان اجرا
- `engine-state-mirror/` — میرور state (۴۶ فایل tracked)
- `.zcode-site.json` — متادیتای استقرار sandbox

### 🟢 پاک‌ها (تأییدشده)
- هیچ کلید API صرافی‌ای در کد نیست (paper trading، ارجاع محیطی فقط)
- الگوهای password در اسکریپت‌های سایت = متغیر `$PWD` شل (مثبت کاذب، بی‌خطر)
- فایل‌های `.pem/.key/id_rsa` وجود ندارند

## ۹) وضعیت Git

| مورد | مقدار |
| --- | --- |
| ریپو | **موجود** (`/home/z/my-project/.git`) |
| شاخه | `main` (تنها شاخه) |
| Remote | **هیچ** (0 remote — هنوز به GitHub وصل نیست) |
| کامیت‌ها | ۹۸ |
| فایل‌های tracked | ۴,۵۳۵ |
| حجم `.git` | ۱۲۴٫۴ MB (متورم از runs/ و میرورها) |
| تغییرات uncommitted | ۴ فایل modified (گزارش‌های امروز) |
| کاربر git | `Z User <z@container>` |
| ⚠ خودکامیت‌کننده | `mini-services/engine-watchdog/index.ts` — پیوسته state را کامیت می‌کند («watchdog: engine state mirror (auto)») |

## ۱۰) فایل‌های مفقود / ناقص برای GitHub

1. `README.md` ریشه — **وجود ندارد** (فقط `ennead/README.md` داخلی هست)
2. `LICENSE` — ندارد
3. `requirements.txt` / `pyproject.toml` — **ندارد** (پایتونِ ۴۰,۷۸۷ LOC بدون مانیفست وابستگی!)
4. `.env.example` — ندارد
5. `.gitignore` ریشه فقط ۳ خط (`skills/`, `node_modules/`, `.zcode-site/`) — باید گسترش یابد
6. CI (`.github/workflows/`) — ندارد
7. تکرارها: `vrc/` ≡ `vrc-scalp-v199/` (۱ فایل تفاوت) · اسنپ‌شات‌های `ennead/RELEASES/` به‌جای tag · `engine-host/paper_live.py` ≈ `realdata/paper_live.py`
8. تست‌ها پراکنده‌اند (pytest config ندارد)

---

## استراتژی پیشنهادی انتقال (هنوز اجرا نشده — طبق دستور)

**گزینهٔ الف — پاکسازی + ساخت ریپوی تمیز (پیشنهاد اصلی):** init جدید از allowlist (ennead بدون live/RELEASES/backups، dashboard، realdata بدون state، vrc_scalp، mini-services، public-site، اسکریپت‌های مرتبط، revive/ensure، مستندات) → تاریخچهٔ آلوده به کلی دور ریخته می‌شود؛ ساده و صددرصد ایمن.
**گزینهٔ ب — بازنویسی تاریخچه:** `git filter-repo` حذف `.env`، `state-pusher.json`، `__pycache__`، `runs/`، `upload*/`، میرورها از ۹۸ کامیت → تاریخچه حفظ می‌شود ولی پیچیده‌تر است.
**در هر دو گزینه الزامی:** چرخش توکن آینهٔ عمومی + غیرفعال‌سازی/جهت‌دهی خودکامیت‌کنندهٔ engine-watchdog قبل از اتصال remote.

### پیش‌نویس `.gitignore` پیشنهادی (هنوز اعمال نشده)
```
# secrets & runtime
.env, .env.*, *.pem, *.key
__pycache__/, *.pyc
runs/, ennead/live/, ennead/live-exp/, ennead/backup-*/
dashboard/prod.log, dashboard/.npmci.lock
engine-build-mirror/, engine-state-mirror/, tool-results/
upload/, upload_extracted/, download/, skills/
scripts/state-pusher.json, .zcode-site.json
dashboard/node_modules/, dashboard/.next/
```
### پیش‌نویس ساختار README ریشه (پیشنهاد)
معرفی پروژه → معماری ۱۳ بات + داشبورد (نمودار) → راه‌اندازی (موتور/داشبورد/واچ‌داگ) → کانفیگ و کلیدهای `live.json` → تست‌ها و هارنس A/B → مستندات RELEASES → لایسنس.

---
*این گزارش صرفاً بررسی است؛ هیچ فایلی push/ایجاد/حذف نشده (به‌جز خودِ گزارش و اسکریپت ممیزی `scripts/github_transfer_audit.py`). استک حین ممیزی زنده نگه داشته شد (احیای ششم ساعت ۰۴:۴۲ — pid 1153).*
