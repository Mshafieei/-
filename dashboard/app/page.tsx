'use client';

// ENNEAD dry-live command dashboard — single page, tabbed sections.
//
// Polls /api/state every 2500 ms and updates all panels in place:
// the component tree is never remounted on re-polls, so the selected
// symbol tab, the signal group filter and every scroll position survive.

import { useMemo, useState } from 'react';
import type { EnneadState } from '@/lib/types';
import { useEnneadState, DASH_VERSION } from '@/lib/useEnnead';
import Header from '@/components/Header';
import KpiStrip from '@/components/KpiStrip';
import BotGrid from '@/components/BotGrid';
import SymbolPanel from '@/components/SymbolPanel';
import TradesTab from '@/components/TradesTab';
import ForensicsTab from '@/components/ForensicsTab';
import VrcPanel from '@/components/VrcPanel';

const TRADES = 'trades';
const FORENSICS = 'forensics';
const VRC = 'vrc';

export default function Page() {
  const { data, stale, lastError, pulseAt } = useEnneadState();
  const [tab, setTab] = useState<string>('');

  const symbols = useMemo<string[]>(() => {
    if (!data) return [];
    const list = Array.isArray(data.symbols) ? data.symbols.filter((x): x is string => typeof x === 'string') : [];
    if (list.length) return list;
    return Object.keys(data.per_symbol ?? {});
  }, [data]);

  const hasPerSymbol = !!data && Object.keys(data.per_symbol ?? {}).length > 0;
  const ready = !!data && symbols.length > 0 && hasPerSymbol;

  const onExtra = tab === TRADES || tab === FORENSICS || tab === VRC;
  const activeSym: string | null = useMemo(() => {
    if (!symbols.length || onExtra) return null;
    return symbols.includes(tab) ? tab : symbols[0];
  }, [symbols, tab, onExtra]);

  const symActive = (sym: string) => activeSym === sym;
  const btnBase = 'shrink-0 rounded-lg px-3 py-1.5 text-[11px] font-black transition-colors';
  const btnSym = (active: boolean) =>
    `${btnBase} tab-pill ${active ? 'bg-teal/15 text-teal' : 'text-muted hover:bg-white/[0.05] hover:text-ink'}`;
  const btnFa = (active: boolean) =>
    `${btnBase} tab-pill ${active ? 'bg-teal/15 text-teal' : 'text-muted hover:bg-white/[0.05] hover:text-ink'}`;

  return (
    <div className="aurora min-h-screen bg-bg text-ink">
      <Header data={data} stale={stale} lastError={lastError} pulseAt={pulseAt} />

      <main className="mx-auto flex w-full max-w-[1500px] flex-col gap-3 px-3 pb-12 pt-3 sm:px-4">
        {tab === VRC ? (
          <div className="rise">
            <VrcPanel />
          </div>
        ) : !data ? (
          <section className="glass rise flex min-h-[55vh] flex-col items-center justify-center gap-2 rounded-2xl text-center">
            <span
              aria-hidden
              className="mb-2 grid h-14 w-14 place-items-center rounded-2xl border border-teal/25 bg-teal/10 text-2xl text-teal"
            >
              ε
            </span>
            <p className="text-sm font-black text-muted">
              {stale ? 'اتصال به موتور برقرار نیست' : 'در حال اتصال به موتور…'}
            </p>
            {stale && lastError ? (
              <p className="max-w-xl break-all text-[11px] leading-5 text-down" dir="ltr">
                {lastError}
              </p>
            ) : null}
            <p className="text-[10px] text-faint">هر ۲.۵ ثانیه خودکار تلاش می‌شود</p>
            <button
              type="button"
              onClick={() => setTab(VRC)}
              className="mt-2 rounded-lg border border-teal/35 bg-teal/10 px-4 py-2 text-xs font-black text-teal transition-colors hover:bg-teal/20"
            >
              موتورهای VRC مستقل‌اند — دیدن وضعیت آن‌ها ←
            </button>
          </section>
        ) : !ready ? (
          <section className="glass rise flex min-h-[55vh] flex-col items-center justify-center gap-2 rounded-2xl text-center">
            <p className="text-sm font-black text-muted">در انتظار اولین کندل…</p>
            <p className="text-[10px] text-faint">موتور در حال گرم‌کردن فیدهاست؛ به‌محض رسیدن کندل، تابلو پر می‌شود</p>
          </section>
        ) : (
          <>
            <div className="rise">
              <KpiStrip data={data} />
            </div>

            <nav
              role="tablist"
              aria-label="نمادها و بخش‌ها"
              className="glass rise-2 flex items-center gap-1.5 overflow-x-auto scroll-thin rounded-2xl p-1.5"
            >
              {symbols.map((sym) => (
                <button
                  key={sym}
                  role="tab"
                  aria-selected={symActive(sym)}
                  type="button"
                  dir="ltr"
                  data-active={symActive(sym)}
                  onClick={() => setTab(sym)}
                  className={btnSym(symActive(sym))}
                >
                  {sym}
                </button>
              ))}
              <span className="mx-1 h-6 w-px shrink-0 bg-white/10" aria-hidden />
              <button role="tab" aria-selected={tab === TRADES} type="button" data-active={tab === TRADES} onClick={() => setTab(TRADES)} className={btnFa(tab === TRADES)}>
                معاملات
              </button>
              <button role="tab" aria-selected={tab === FORENSICS} type="button" data-active={tab === FORENSICS} onClick={() => setTab(FORENSICS)} className={btnFa(tab === FORENSICS)}>
                کالبدشکافی
              </button>
              <span aria-hidden className="mx-1 h-6 w-px shrink-0 bg-white/10" />
              <button role="tab" aria-selected={tab === VRC} type="button" data-active={tab === VRC} onClick={() => setTab(VRC)} className={btnFa(tab === VRC)}>
                موتورهای VRC
              </button>
            </nav>

            <div className="rise-3">
              {tab === TRADES ? (
                <TradesTab state={data} />
              ) : tab === FORENSICS ? (
                <ForensicsTab state={data} />
              ) : activeSym && data.per_symbol?.[activeSym] ? (
                <>
                  <BotGrid bots={data.bots ?? []} s={data.per_symbol[activeSym]} sym={activeSym} />
                  <SymbolPanel s={data.per_symbol[activeSym]} sym={activeSym} />
                </>
              ) : (
                <section className="glass flex min-h-[40vh] items-center justify-center rounded-2xl text-center text-xs text-faint">
                  در انتظار اولین کندلِ این نماد…
                </section>
              )}
            </div>
          </>
        )}
      </main>

      <footer className="mx-auto w-full max-w-[1500px] px-3 pb-6 sm:px-4">
        <p className="text-center text-[10px] leading-4 text-faint">
          داشبورد {DASH_VERSION} · انِئاد درایو-لایو — حساب کاغذی، بدون سفارش واقعی · زمان‌ها به تهران
        </p>
      </footer>
    </div>
  );
}
