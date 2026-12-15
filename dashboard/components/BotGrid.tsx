'use client';

// The 10 bot cards — roster from state.bots, live values from the SELECTED symbol.

import type { BotRoster, SymbolState } from '@/lib/types';
import { fmtClock, fmtDec, fmtInt, fmtPctRaw, fmtPrice, pricePrecision } from '@/lib/format';
import { STREAM_FA, TOPIC_FA, codFa, exitFa, haltFa, topicFa } from '@/lib/labels';
import { Chip, Dot, Gauge } from '@/components/ui';
import React from 'react';

const STREAM_KEYS = ['xfer', 'absorb', 'mom', 'imb', 'rev', 'vol', 'liq'] as const;
const BOT_ORDER = ['fovea', 'assayer', 'trigger', 'echo', 'breath', 'gatekeeper', 'coroner', 'immune', 'maestro', 'scribe'] as const;
const ACCENTS: Record<string, string> = {
  fovea: '#2ee6c8',
  assayer: '#8b7cf6',
  trigger: '#ffb224',
  echo: '#14b8a6',
  breath: '#ffb224',
  gatekeeper: '#2bd576',
  coroner: '#ff5c67',
  immune: '#ffb224',
  maestro: '#2ee6c8',
  scribe: '#5d6f95',
};

const BOT_ICONS: Record<string, string> = {
  fovea: '◎',
  assayer: '⚖',
  trigger: '⚡',
  echo: '◌',
  breath: '⌁',
  gatekeeper: '⌘',
  coroner: '✚',
  immune: '✦',
  maestro: 'ε',
  scribe: '✎',
};

const NoData = () => <p className="text-[11px] leading-5 text-faint">بی‌داده — این نماد هنوز در گرم‌کردن است</p>;

function BotCard({ bot, accent, icon, children }: { bot: BotRoster; accent: string; icon: string; children: React.ReactNode }) {
  return (
    <section
      className="glass group relative flex min-h-0 flex-col overflow-hidden rounded-2xl p-3.5"
      title={bot.principle ?? undefined}
    >
      <span
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-[3px]"
        style={{ background: `linear-gradient(90deg, ${accent}66, transparent 70%)` }}
      />
      <span
        aria-hidden
        className="pointer-events-none absolute -top-10 start-6 h-20 w-32 rounded-full opacity-25 blur-2xl transition-opacity group-hover:opacity-45"
        style={{ background: accent }}
      />
      <header className="relative mb-2.5 flex items-center gap-2 border-b border-white/[0.06] pb-2">
        <span
          aria-hidden
          className="grid h-7 w-7 shrink-0 place-items-center rounded-lg border text-[13px] font-black"
          style={{ borderColor: `${accent}55`, color: accent, background: `${accent}14` }}
        >
          {icon}
        </span>
        <div className="min-w-0">
          <h3 className="truncate text-[13px] font-black leading-4 text-ink">{bot.fa}</h3>
          <span className="block truncate text-[9px] leading-3 text-faint" dir="ltr">
            {bot.en}
          </span>
        </div>
        <span className="ms-auto hidden max-w-40 truncate text-[9px] text-faint lg:block" title={bot.role ?? ''}>
          {bot.role ?? ''}
        </span>
      </header>
      <div className="relative min-h-20">{children}</div>
    </section>
  );
}

/* ---- Fovea -------------------------------------------------------------- */
function FoveaBody({ s }: { s?: SymbolState }) {
  const f = s?.fovea;
  if (!f) return <NoData />;
  const focus = typeof f.focus === 'number' ? f.focus : 0;
  const thr = typeof f.config?.focus_threshold === 'number' ? (f.config.focus_threshold as number) : 0.55;
  const above = focus >= thr;
  return (
    <>
      <div className="flex items-end justify-between gap-3">
        <div className="flex items-end gap-2">
          <span className={`text-3xl font-black leading-none tabular-nums ${above ? 'text-teal' : 'text-muted'}`}>{fmtDec(focus, 3)}</span>
          <span className="text-[10px] text-faint">فوکوس</span>
        </div>
        <div className="text-end text-[10px] leading-4 text-muted">
          <div>
            انسجام <b className="tabular-nums text-ink">{fmtDec(f.coherence, 3)}</b>
          </div>
          <div>
            شفافیت <b className="tabular-nums text-ink">{fmtDec(f.clarity, 3)}</b>
          </div>
        </div>
      </div>
      <div className="mt-2.5">
        <Gauge value={focus} tone={above ? 'teal' : 'muted'} marks={[{ at: thr, tone: 'warn' }]} />
        <div className="mt-1 flex justify-between text-[9px] text-faint">
          <span dir="ltr">0</span>
          <span>آستانه {fmtDec(thr, 2)}</span>
          <span dir="ltr">1</span>
        </div>
      </div>
      <div className="mt-3 space-y-1.5 border-t border-edge/60 pt-2.5">
        {STREAM_KEYS.map((k) => {
          const v = f.streams?.[k];
          const lean = f.leans?.[k] ?? 0;
          return (
            <div key={k} className="flex items-center gap-2">
              <span className="w-14 shrink-0 text-[10px] text-muted">{STREAM_FA[k] ?? k}</span>
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-sunken">
                <div
                  className="h-full rounded-full bg-teal/70"
                  style={{ width: `${Math.max(0, Math.min(100, (v ?? 0) * 100))}%` }}
                />
              </div>
              <span className="w-8 text-end text-[10px] tabular-nums text-faint" dir="ltr">
                {fmtDec(v, 2)}
              </span>
              <span className="w-3 text-center text-[10px]" title="گرایش جریان">
                {lean === 1 ? <span className="text-up">▲</span> : lean === -1 ? <span className="text-down">▼</span> : <span className="text-faint">•</span>}
              </span>
            </div>
          );
        })}
      </div>
    </>
  );
}

/* ---- Assayer (v4.0 — the value lens) ------------------------------------ */
const VERDICT_FA: Record<string, string> = {
  warming: 'گرم‌کردن',
  neutral: 'خنثی',
  paying: 'بازار می‌پردازد',
  fasting: 'ناشتا',
  probing: 'پروب (اکتشاف)',
};

function AssayerBody({ s }: { s?: SymbolState }) {
  const a = s?.assayer;
  if (!a) return <NoData />;
  const mult = typeof a.value_multiplier === 'number' ? a.value_multiplier : 1;
  // v4.2: "probing" is the fasting deadlock breaker — the lens is
  // temporarily lifted to neutral; show it as an active exploration.
  const probing = a.verdict === 'probing' || a.probe === true;
  const paying = mult > 1.02 && !probing;
  const fasting = mult < 0.98 && !probing;
  const tone = probing ? 'warn' : paying ? 'up' : fasting ? 'down' : 'muted';
  const verdict = typeof a.verdict === 'string' && VERDICT_FA[a.verdict] ? VERDICT_FA[a.verdict] : '—';
  const payback = typeof a.info_payback_bps === 'number' ? a.info_payback_bps : null;
  const slope = typeof a.focus_slope_bps === 'number' ? a.focus_slope_bps : null;
  const tradeR = typeof a.trade_payback_r === 'number' ? a.trade_payback_r : null;
  const probesUsed = typeof a.probes_used === 'number' ? a.probes_used : null;
  return (
    <>
      <div className="flex items-end justify-between gap-3">
        <div className="flex items-end gap-2">
          <span className={`text-3xl font-black leading-none tabular-nums ${probing ? 'text-warn' : paying ? 'text-teal' : fasting ? 'text-down' : 'text-muted'}`}>
            ×{fmtDec(mult, 2)}
          </span>
          <span className="text-[10px] text-faint">ضریب ارزش</span>
        </div>
        <Chip tone={tone as 'up' | 'down' | 'muted' | 'warn'}>{verdict}</Chip>
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        <Chip tone={payback === null ? 'muted' : payback >= 0 ? 'up' : 'down'}>
          بازگشت {payback === null ? '—' : `${fmtDec(payback, 1)}bps`}
        </Chip>
        <Chip tone={slope === null ? 'muted' : slope >= 0 ? 'up' : 'down'}>
          شیب فوکوس {slope === null ? '—' : fmtDec(slope, 0)}
        </Chip>
        <Chip tone={tradeR === null ? 'muted' : tradeR >= 0 ? 'up' : 'down'}>
          R معاملات {tradeR === null ? '—' : fmtDec(tradeR, 2)}
        </Chip>
        {probesUsed !== null ? (
          <Chip tone={probing ? 'warn' : 'muted'} title="پروب‌های اکتشافی این نشست — شکستنده‌ی بن‌بست ناشتایی">
            پروب {probesUsed}/۴
          </Chip>
        ) : null}
      </div>
      <p className="mt-2 text-[10px] leading-4 text-faint">
        {typeof a.samples === 'number' ? `${a.samples} نمونه بالغ‌شده` : '—'} — قیمت‌گذاری اطلاعات پیش از خرج پول
      </p>
    </>
  );
}

/* ---- Trigger ------------------------------------------------------------ */
function rfChip(x?: { refractory_until_ok?: boolean | null } | null): { tone: 'up' | 'warn' | 'muted'; text: string } {
  if (!x) return { tone: 'muted', text: '—' };
  return x.refractory_until_ok
    ? { tone: 'warn', text: 'در بازتوانی' }
    : { tone: 'up', text: 'آماده' };
}

function TriggerBody({ s }: { s?: SymbolState }) {
  const d = s?.desire;
  if (!d) return <NoData />;
  const rows = [
    { key: 'long', label: 'میلِ لانگ', val: d.long ?? 0, tone: 'up' as const },
    { key: 'short', label: 'میلِ شورت', val: d.short ?? 0, tone: 'down' as const },
  ];
  const rfL = rfChip(d.refractory?.long);
  const rfS = rfChip(d.refractory?.short);
  const ammoL = d.ammunition?.long?.length ?? 0;
  const ammoS = d.ammunition?.short?.length ?? 0;
  const theta = typeof d.config?.theta_hi === 'number' ? (d.config.theta_hi as number) : 0.75;
  return (
    <>
      <div className="space-y-2.5">
        {rows.map((r) => (
          <div key={r.key}>
            <div className="mb-1 flex items-baseline justify-between text-[10px]">
              <span className="text-muted">{r.label}</span>
              <span className={`tabular-nums font-black ${r.tone === 'up' ? 'text-up' : 'text-down'}`} dir="ltr">
                {fmtDec(r.val, 3)}
              </span>
            </div>
            <Gauge value={r.val} max={1.2} tone={r.tone} marks={[{ at: theta, tone: 'warn' }]} />
          </div>
        ))}
      </div>
      <div className="mt-1 flex justify-between text-[9px] text-faint">
        <span dir="ltr">0</span>
        <span dir="ltr">θ_hi = {fmtDec(theta, 2)}</span>
        <span dir="ltr">1.2</span>
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5 border-t border-edge/60 pt-2.5">
        <Chip tone={rfL.tone}>لانگ: {rfL.text}</Chip>
        <Chip tone={rfS.tone}>شورت: {rfS.text}</Chip>
        <Chip tone="muted">
          مهمات <span dir="ltr">{ammoL}/{ammoS}</span>
        </Chip>
      </div>
      <p className="mt-2 text-[9px] leading-4 text-faint">
        آخرین شلیک — لانگ <span dir="ltr">#{d.refractory?.long?.fire_idx ?? '—'}</span> · شورت{' '}
        <span dir="ltr">#{d.refractory?.short?.fire_idx ?? '—'}</span>
      </p>
    </>
  );
}

/* ---- Echo --------------------------------------------------------------- */
function EchoBody({ s }: { s?: SymbolState }) {
  const e = s?.echo;
  if (!e) return <NoData />;
  const support = typeof e.support_now === 'number' ? e.support_now : 0;
  const thr = typeof e.config?.exit_support === 'number' ? (e.config.exit_support as number) : 0.55;
  const held = e.bars_held ?? 0;
  const stale = e.stale_bars ?? 0;
  return (
    <>
      <div className="flex items-end justify-between gap-3">
        <div className="flex items-end gap-2">
          <span className={`text-2xl font-black leading-none tabular-nums ${support >= thr ? 'text-teal' : 'text-warn'}`}>
            {fmtDec(support, 3)}
          </span>
          <span className="text-[10px] text-faint">پشتیبانی</span>
        </div>
        <div className="flex flex-wrap justify-end gap-1.5">
          {e.armed ? <Chip tone="teal">مسلح</Chip> : null}
          {e.proposed ? <Chip tone="warn">پیشنهاد: {exitFa(e.proposed_reason)}</Chip> : null}
        </div>
      </div>
      <div className="mt-2.5">
        <Gauge value={support} tone={support >= thr ? 'teal' : 'warn'} marks={[{ at: thr, tone: 'warn' }]} />
        <div className="mt-1 flex justify-between text-[9px] text-faint">
          <span dir="ltr">0</span>
          <span>خروج زیر {fmtDec(thr, 2)}</span>
          <span dir="ltr">1</span>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5 border-t border-edge/60 pt-2.5">
        <Chip tone="muted">نگهداری {fmtInt(held)} کندل</Chip>
        <Chip tone={stale > 0 ? 'warn' : 'muted'}>کهنگی {fmtInt(stale)}</Chip>
        <Chip tone="muted">مجموع پایین‌مانده {fmtInt(e.total_below)}</Chip>
      </div>
    </>
  );
}

/* ---- Breath ------------------------------------------------------------- */
function BreathBody({ s }: { s?: SymbolState }) {
  const p = s?.position;
  const b = p?.brackets;
  if (!p || !b) return <p className="text-[11px] leading-5 text-faint">براکت فعال نیست — پوزیشنی باز نیست</p>;
  const prec = pricePrecision(s?.last_close ?? p.entry_price);
  return (
    <>
      <div className="grid grid-cols-2 gap-2.5">
        <div className="rounded-lg border border-down/30 bg-down/5 px-3 py-2">
          <div className="text-[10px] text-down">حد ضرر (SL)</div>
          <div className="mt-0.5 text-base font-black tabular-nums text-down" dir="ltr">
            {fmtPrice(b.sl, prec)}
          </div>
          <div className="text-[9px] text-faint">
            {fmtPctRaw(b.sl_pct)}% · {fmtInt(b.migrations)} مهاجرت
          </div>
        </div>
        <div className="rounded-lg border border-up/30 bg-up/5 px-3 py-2">
          <div className="text-[10px] text-up">حد سود (TP)</div>
          <div className="mt-0.5 text-base font-black tabular-nums text-up" dir="ltr">
            {fmtPrice(b.tp, prec)}
          </div>
          <div className="text-[9px] text-faint">
            {fmtPctRaw(b.tp_pct)}% · {fmtInt(b.bars_held)} کندل
          </div>
        </div>
      </div>
      <div className="mt-2.5 flex flex-wrap gap-1.5">
        {b.forced ? <Chip tone="warn">براکت اجباری</Chip> : <Chip tone="muted">براکت معمولی</Chip>}
        <Chip tone="muted">
          ورود <span dir="ltr" className="tabular-nums">{fmtPrice(b.entry ?? p.entry_price, prec)}</span>
        </Chip>
        <Chip tone="muted">رچت: فقط تنگ‌شونده</Chip>
      </div>
    </>
  );
}

/* ---- Gatekeeper --------------------------------------------------------- */
function GateBody({ s }: { s?: SymbolState }) {
  const g = s?.gate;
  const open = g?.state === 'open';
  const pos = s?.position;
  return (
    <div className="flex items-center gap-3">
      <span className={`text-2xl font-black leading-none ${open ? 'text-up' : 'text-faint'}`}>{open ? 'باز' : 'مسطح'}</span>
      <div className="flex min-w-0 flex-col items-start gap-1.5">
        {open && pos?.side ? <Chip tone={pos.side === 'short' ? 'down' : 'up'}>{pos.side === 'short' ? 'شورت' : 'لانگ'}</Chip> : null}
        <Chip tone={open ? 'up' : 'muted'} dir="ltr" className="font-mono">
          {g?.position_id ?? '—'}
        </Chip>
      </div>
      <p className="ms-auto hidden max-w-44 text-end text-[9px] leading-4 text-faint md:block">
        {open ? 'قانون دوکلید برقرار؛ خروج فقط با پیشنهادِ تازه' : 'منتظر پیشنهاد تازه + برنامه‌ی ریسک'}
      </p>
    </div>
  );
}

/* ---- Coroner ------------------------------------------------------------ */
function CoronerBody({ s }: { s?: SymbolState }) {
  const ledger = s?.ledger ?? {};
  const items = Object.entries(ledger).filter(([, v]) => (v ?? 0) > 0);
  if (!items.length) return <p className="text-[11px] leading-5 text-faint">گواهی صادر نشده — ضرری کالبدشکافی نشده</p>;
  return (
    <div className="flex flex-wrap gap-1.5">
      {items.map(([k, v]) => {
        const code = Number(String(k).replace(/^cod_/, ''));
        return (
          <Chip key={k} tone="down">
            <span dir="ltr">{code}</span> {codFa(code)} ×{fmtInt(v)}
          </Chip>
        );
      })}
    </div>
  );
}

/* ---- Immune ------------------------------------------------------------- */
function ImmuneBody({ s }: { s?: SymbolState }) {
  const h = s?.health;
  if (!h) return <NoData />;
  const entries = Object.entries(h.alerts ?? {}).filter(([, v]) => (v ?? 0) > 0);
  const total = entries.reduce((acc, [, v]) => acc + (v ?? 0), 0);
  return (
    <>
      <div className="flex items-end gap-2">
        <span className="text-2xl font-black leading-none tabular-nums text-ink">{fmtInt(h.patrols)}</span>
        <span className="text-[10px] text-faint">گشت سلامت</span>
        {entries.length ? (
          <span className="ms-auto text-[11px] font-black text-down" dir="ltr">
            ×{fmtInt(total)} هشدار
          </span>
        ) : (
          <Chip tone="up" className="ms-auto">
            بدون هشدار
          </Chip>
        )}
      </div>
      {entries.length ? (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {entries.map(([p, c]) => (
            <Chip key={p} tone="down">
              {p} ×{fmtInt(c)}
            </Chip>
          ))}
        </div>
      ) : (
        <p className="mt-2 text-[10px] leading-4 text-faint">ضربان‌ها سالم؛ کاتالوگ پاتوژن خالی است</p>
      )}
    </>
  );
}

/* ---- Maestro ------------------------------------------------------------ */
function MaestroBody({ s }: { s?: SymbolState }) {
  const halted = s?.halted;
  const patches = s?.bus_counts?.['maestro.patch'] ?? 0;
  const cad = s?.maestro;
  const cadenceBlock = cad ? (
    <div className="mt-2.5 rounded-lg border border-edge/70 bg-sunken/40 px-2.5 py-2">
      <div className="mb-1.5 flex items-center justify-between">
        <span className="text-[10px] font-black text-muted">فرماندهی ریتم</span>
        {cad.enabled ? <Chip tone="teal">فعال</Chip> : <Chip tone="muted">خاموش</Chip>}
      </div>
      <div className="grid grid-cols-3 gap-1.5 text-center">
        <div>
          <div className="text-sm font-black tabular-nums text-ink" dir="ltr">
            {fmtDec(cad.actual_per_h ?? 0, 1)}
          </div>
          <div className="text-[8px] text-faint">واقعی/ساعت</div>
        </div>
        <div>
          <div className="text-sm font-black tabular-nums text-teal" dir="ltr">
            {fmtDec(cad.target_per_h ?? 0, 0)}
          </div>
          <div className="text-[8px] text-faint">هدف/ساعت</div>
        </div>
        <div>
          <div className="text-sm font-black tabular-nums text-amber" dir="ltr">
            {fmtDec(cad.theta_hi ?? 0, 2)}
          </div>
          <div className="text-[8px] text-faint">θ_hi زنده</div>
        </div>
      </div>
      <div className="mt-1.5 flex justify-between text-[8px] text-faint">
        <span dir="ltr">کف {fmtDec(cad.theta_floor ?? 0, 2)}</span>
        <span dir="ltr">
          {fmtInt(cad.reviews ?? 0)} بازبینی · {fmtInt(cad.adjustments ?? 0)} تنظیم
        </span>
      </div>
    </div>
  ) : null;
  if (halted) {
    const extras = Object.entries(halted)
      .filter(([k, v]) => k !== 'reason' && (typeof v === 'number' || typeof v === 'string' || typeof v === 'boolean'))
      .slice(0, 3);
    return (
      <div>
        <span className="inline-flex items-center gap-2 rounded-md border border-down/50 bg-down/15 px-2.5 py-1.5 text-sm font-black text-down">
          هالت: {haltFa(halted.reason)}
        </span>
        {extras.length ? (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {extras.map(([k, v]) => (
              <Chip key={k} tone="muted">
                {k}: {String(v)}
              </Chip>
            ))}
          </div>
        ) : null}
        <p className="mt-2 text-[9px] leading-4 text-faint">پذیرش پیشنهاد متوقف است</p>
        {cadenceBlock}
      </div>
    );
  }
  return (
    <div>
      <div className="flex items-center gap-2">
        <Dot tone="teal" />
        <span className="text-sm font-black text-teal">سیاست فعال</span>
        <Chip tone="muted" className="ms-auto">
          پچ زنده ×{fmtInt(patches)}
        </Chip>
      </div>
      <p className="mt-2 text-[10px] leading-4 text-faint">هالتِ ضررِ روزانه و ضد-تیلت آماده‌اند؛ پچ همان لحظه زنده می‌شود</p>
      {cadenceBlock}
    </div>
  );
}

/* ---- Scribe ------------------------------------------------------------- */
function ScribeBody({ s }: { s?: SymbolState }) {
  const sc = s?.scribe;
  if (!sc) return <NoData />;
  const top = Object.entries(sc.by_topic ?? {})
    .sort((a, b) => (b[1] ?? 0) - (a[1] ?? 0))
    .slice(0, 3);
  return (
    <>
      <div className="flex items-end gap-2">
        <span className="text-2xl font-black leading-none tabular-nums text-ink">{fmtInt(sc.journal_lines)}</span>
        <span className="text-[10px] text-faint">خط ژورنال</span>
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {top.map(([k, v]) => (
          <Chip key={k} tone="muted">
            {topicFa(k)} {fmtInt(v)}
          </Chip>
        ))}
      </div>
      <p className="mt-2 truncate text-[9px] text-faint" dir="ltr" title={sc.path ?? undefined}>
        {sc.session_stamp ?? '—'}
      </p>
    </>
  );
}

/* ---- grid --------------------------------------------------------------- */
export default function BotGrid({ bots, s, sym }: { bots: BotRoster[]; s: SymbolState | undefined; sym: string }) {
  if (!bots.length) return null;
  const byId = new Map(bots.map((b) => [b.id, b]));
  return (
    <section aria-label="وضعیت ده بات">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h2 className="text-xs font-black tracking-wide text-ink">ده بات — <span className="grad-num">مقادیر زنده</span></h2>
        <span className="text-[10px] text-faint">
          نماد <b className="text-teal" dir="ltr">{sym}</b>
        </span>
      </div>
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 xl:grid-cols-3">
        {BOT_ORDER.map((id) => {
          const bot = byId.get(id);
          if (!bot) return null;
          return (
            <BotCard key={id} bot={bot} accent={ACCENTS[id] ?? '#1b2a45'} icon={BOT_ICONS[id] ?? '•'}>
              {id === 'fovea' && <FoveaBody s={s} />}
              {id === 'assayer' && <AssayerBody s={s} />}
              {id === 'trigger' && <TriggerBody s={s} />}
              {id === 'echo' && <EchoBody s={s} />}
              {id === 'breath' && <BreathBody s={s} />}
              {id === 'gatekeeper' && <GateBody s={s} />}
              {id === 'coroner' && <CoronerBody s={s} />}
              {id === 'immune' && <ImmuneBody s={s} />}
              {id === 'maestro' && <MaestroBody s={s} />}
              {id === 'scribe' && <ScribeBody s={s} />}
            </BotCard>
          );
        })}
      </div>
    </section>
  );
}
