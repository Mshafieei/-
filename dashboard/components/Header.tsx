'use client';

// Sticky glass header: brand mark, engine status cluster, data sources,
// bar freshness, uptime, symbol liveness and the poll pulse / «قطع» badge.

import type { EnneadState } from '@/lib/types';
import { fmtBarAge, fmtUptime } from '@/lib/format';
import { DASH_VERSION } from '@/lib/useEnnead';
import { Chip, Dot, type Tone } from '@/components/ui';

export default function Header({
  data,
  stale,
  lastError,
  pulseAt,
}: {
  data: EnneadState | null;
  stale: boolean;
  lastError: string | null;
  pulseAt: number;
}) {
  const agg = data?.aggregate ?? {};
  const engine = data?.engine_status ?? null;
  const engineTone: Tone = engine === 'running' ? 'up' : engine === 'degraded' ? 'warn' : 'muted';
  const engineFa =
    engine === 'running' ? 'در حال اجرا'
    : engine === 'degraded' ? 'ناقص'
    : engine === 'starting' ? 'در حال راه‌اندازی'
    : engine === 'stopped' ? 'متوقف'
    : '—';

  const perSymbol = data?.per_symbol ? Object.values(data.per_symbol) : [];
  const sources = Array.from(new Set(perSymbol.map((s) => s?.feed?.source ?? null).filter((x): x is string => !!x)));

  const age = agg.last_bar_age_secs ?? null;
  const ageTone: Tone = age === null ? 'muted' : age > 90 ? 'warn' : 'up';

  const alive = agg.symbols_alive ?? null;
  const total = agg.symbols_total ?? null;
  const ageText = fmtBarAge(age);

  return (
    <header className="sticky top-0 z-40 border-b border-white/[0.07] bg-bg/80 backdrop-blur-xl">
      <div className="mx-auto flex w-full max-w-[1500px] flex-wrap items-center gap-x-2.5 gap-y-2 px-3 py-2.5 sm:px-4">
        {/* brand */}
        <div className="flex min-w-0 shrink items-center gap-2.5">
          <span
            aria-hidden
            className="grid h-9 w-9 shrink-0 place-items-center rounded-xl border border-teal/30 bg-gradient-to-br from-teal/20 via-panel to-transparent text-lg font-black text-teal"
          >
            ε
          </span>
          <div className="min-w-0 shrink">
            <h1 className="truncate text-[13px] font-black leading-5 text-ink sm:text-sm">
              انِئاد — <span className="grad-num">اتاق فرمان</span>
            </h1>
            <p className="truncate text-[10px] leading-4 text-muted">ده بات · کیمیاگر · کندل واقعی ۱دقیقه‌ای · حساب کاغذی</p>
          </div>
        </div>

        <Chip tone="teal" className="shrink-0">درایو-لایو (کاغذی)</Chip>

        <Chip tone={engineTone} className="shrink-0" title="وضعیت موتور">
          <Dot tone={engineTone} />
          {engineFa}
        </Chip>

        <Chip tone="muted" className="shrink-0" title="منبع داده‌ی کندل‌ها" dir="ltr">
          {sources.length ? sources.join(' + ') : '—'}
        </Chip>

        {alive !== null && total !== null ? (
          <Chip tone={alive === total ? 'up' : 'warn'} className="shrink-0" title="نمادهای زنده">
            نماد زنده {alive}/{total}
          </Chip>
        ) : null}

        <Chip tone={ageTone} className="shrink-0" title="سن آخرین کندل">
          آخرین کندل: {ageText === '—' ? '—' : `${ageText} پیش`}
        </Chip>

        <Chip tone="muted" className="shrink-0" title="کارکرد بدون وقفه">
          کارکرد {fmtUptime(data?.uptime_secs)}
        </Chip>

        <div className="ms-auto flex items-center gap-2" title={stale ? (lastError ?? 'خطای نامشخص') : undefined}>
          <Chip tone="muted" className="shrink-0 !text-[9px]" dir="ltr" title="نسخه‌ی داشبورد">
            {DASH_VERSION}
          </Chip>
          {stale ? (
            <span className="soft-blink inline-flex items-center gap-1.5 rounded-md border border-down/50 bg-down/15 px-2 py-1 text-[11px] font-black text-down">
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-down" aria-hidden />
              قطع
            </span>
          ) : pulseAt > 0 ? (
            <>
              <span key={pulseAt} className="pulse-dot" aria-hidden />
              <span className="text-[10px] text-muted">زنده</span>
            </>
          ) : (
            <span className="text-[10px] text-faint">…</span>
          )}
        </div>
      </div>
    </header>
  );
}
