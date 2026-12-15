'use client';

// VRC-SCALP engines tab — 4 independent paper engines (3× honest + 1× exectest)
// running on Bybit public REST next to the ENNEAD engine.
//
// Own poller (/api/vrc, 5s, 8s fetch timeout, 12s stale-guard) so a VRC
// outage never blocks the ENNEAD panels and vice versa.

import { useEffect, useRef, useState } from 'react';
import type { VrcEngine, VrcState } from '@/lib/vrc';
import { vrcProfileFa, vrcReasonFa, vrcExitFa, vrcModeFa } from '@/lib/vrc';
import { fmtMoney, fmtSigned, fmtInt, fmtDec, fmtUptime, pricePrecision, fmtPrice, pnlCls } from '@/lib/format';
import { Card, Chip, Dot, EmptyState, Gauge, type Tone } from '@/components/ui';

const POLL_MS = 5000;
const FETCH_TIMEOUT_MS = 8000;
const STALE_GUARD_MS = 12000;

interface Poll {
  data: VrcState | null;
  stale: boolean;
  lastError: string | null;
  pulseAt: number;
}

function useVrcState(): Poll {
  const [data, setData] = useState<VrcState | null>(null);
  const [stale, setStale] = useState(false);
  const [lastError, setLastError] = useState<string | null>(null);
  const [pulseAt, setPulseAt] = useState(0);
  const inFlight = useRef(false);
  const inFlightSince = useRef(0);

  useEffect(() => {
    let alive = true;
    const tick = async () => {
      const now = Date.now();
      if (inFlight.current && now - inFlightSince.current < STALE_GUARD_MS) return;
      inFlight.current = true;
      inFlightSince.current = now;
      const ctrl = new AbortController();
      const killer = setTimeout(() => ctrl.abort(), FETCH_TIMEOUT_MS);
      try {
        const res = await fetch('/api/vrc', { cache: 'no-store', signal: ctrl.signal });
        const json: unknown = await res.json().catch(() => null);
        if (!alive) return;
        const bad = !res.ok || !json || typeof json !== 'object' || Boolean((json as { stale?: unknown }).stale);
        if (bad) {
          setStale(true);
          setLastError((json as { error?: unknown } | null)?.error ? String((json as { error?: unknown }).error) : `HTTP ${res.status}`);
          return;
        }
        setStale(false);
        setLastError(null);
        setData(json as VrcState);
        setPulseAt(Date.now());
      } catch (e) {
        if (alive) {
          setStale(true);
          setLastError(e instanceof Error ? e.message : String(e));
        }
      } finally {
        clearTimeout(killer);
        inFlight.current = false;
      }
    };
    void tick();
    const iv = setInterval(() => void tick(), POLL_MS);
    return () => {
      alive = false;
      clearInterval(iv);
    };
  }, []);

  return { data, stale, lastError, pulseAt };
}

// ---------- small pieces ----------

function MiniStat({ label, value, cls = 'text-ink', sub }: { label: string; value: React.ReactNode; cls?: string; sub?: React.ReactNode }) {
  return (
    <div className="min-w-0 rounded-lg border border-edge/70 bg-sunken/30 px-2.5 py-2">
      <div className="text-[9px] leading-3 text-faint">{label}</div>
      <div className={`mt-1 truncate text-sm font-black tabular-nums leading-5 ${cls}`}>{value}</div>
      {sub ? <div className="mt-0.5 truncate text-[9px] leading-3 text-faint">{sub}</div> : null}
    </div>
  );
}

function sideChipTone(side: number): Tone {
  return side > 0 ? 'up' : side < 0 ? 'down' : 'muted';
}

// ---------- engine card ----------

function EngineCard({ e }: { e: VrcEngine }) {
  const w = e.weakness;
  const rejections = Object.entries(e.gate_rejections ?? {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6);
  const rejTotal = rejections.reduce((a, [, n]) => a + n, 0) || 1;
  const pos = e.position;
  const runner = e.runner ?? {};

  return (
    <Card
      title={
        <span className="flex items-center gap-2">
          <Dot tone={e.alive ? 'teal' : 'down'} />
          <span className="font-black">
            {vrcProfileFa(e.profile)} · {e.symbol}
          </span>
          {e.profile === 'exectest' ? <Chip tone="warn">تشخیصی</Chip> : null}
        </span>
      }
      sub={
        e.alive
          ? `آپ‌تایم ${fmtUptime(e.uptime_s)} · فید ${e.feed_ok ? `تازه (${fmtDec(e.quote_age_s, 1)}s)` : 'قطع'}`
          : (e.error ?? 'پروسه مرده — واچ‌داگ ظرف ~۶۰ ثانیه دوباره روشنش می‌کند')
      }
      right={
        <span className="text-right">
          <span className="block text-sm font-black tabular-nums leading-5 text-ink">${fmtMoney(e.equity)}</span>
          <span className={`block text-[10px] font-bold tabular-nums leading-4 ${pnlCls(e.net)}`}>
            {fmtSigned(e.net)} net
          </span>
        </span>
      }
      className={e.alive ? '' : 'opacity-70'}
    >
      {e.halted ? (
        <div className="mb-2 rounded-lg border border-down/40 bg-down/10 px-2.5 py-1.5 text-[10px] font-black leading-4 text-down">
          هالت ریسک: {e.halt_reason ?? '—'} · ضررهای متوالی: {fmtInt(e.consec_losses)}
        </div>
      ) : null}

      {/* position / standing aside */}
      {pos ? (
        <div className="mb-2 flex flex-wrap items-center gap-1.5 rounded-lg border border-teal/30 bg-teal/5 px-2.5 py-2">
          <Chip tone={sideChipTone(pos.side)} dir="ltr">{pos.side > 0 ? 'LONG' : 'SHORT'}</Chip>
          <Chip tone="muted" dir="ltr">@ {fmtPrice(pos.px, pricePrecision(pos.px))}</Chip>
          <Chip tone="muted" dir="ltr">${fmtInt(pos.size_usd)}</Chip>
          <Chip tone="teal" dir="ltr">TP {vrcModeFa(pos.tp_mode)}</Chip>
          {pos.stop_px ? <Chip tone="warn" dir="ltr">SL {fmtPrice(pos.stop_px, pricePrecision(pos.stop_px))}</Chip> : null}
          {pos.tp_px ? <Chip tone="up" dir="ltr">TPpx {fmtPrice(pos.tp_px, pricePrecision(pos.tp_px))}</Chip> : null}
        </div>
      ) : (
        <div className="mb-2 flex flex-wrap items-center gap-1.5">
          <Chip tone="muted">مسطح</Chip>
          {e.last_decision ? (
            <Chip tone="muted" title={e.last_decision.reason}>دلیل: {vrcReasonFa(e.last_decision.reason)}</Chip>
          ) : null}
          {(e.vol_lockout_left_s ?? 0) > 0 ? <Chip tone="warn">قفل ولاتیلیتی {fmtInt(e.vol_lockout_left_s)}s</Chip> : null}
          {(e.standdown_left_s ?? 0) > 0 ? <Chip tone="warn">استند-داون {fmtInt(e.standdown_left_s)}s</Chip> : null}
          {runner.maker_exit ? <Chip tone="teal">خروج میکر: {vrcExitFa(runner.maker_exit.reason)}</Chip> : null}
        </div>
      )}

      {/* stats grid */}
      <div className="grid grid-cols-3 gap-1.5">
        <MiniStat
          label="معاملات (دفتر)"
          value={fmtInt(w?.trades_total ?? e.trades_closed ?? 0)}
          sub={w?.win_rate != null ? `WR ${(w.win_rate * 100).toFixed(0)}%` : undefined}
          cls={w?.win_rate != null && w.win_rate >= 0.5 ? 'text-up' : 'text-ink'}
        />
        <MiniStat label="خالص دفتر" value={fmtSigned(w?.true_net_usd ?? w?.net_usd)} cls={pnlCls(w?.true_net_usd ?? w?.net_usd)} sub={`کارمزد ${fmtMoney(w?.fees_usd)}`} />
        <MiniStat
          label="سایز فعلی"
          value={runner.size_mult != null ? `×${fmtDec(runner.size_mult, 2)}` : '—'}
          cls={(runner.size_mult ?? 1) < 0.8 ? 'text-warn' : 'text-ink'}
          sub={`سلسلهٔ باخت ${fmtInt(runner.consec_any ?? 0)}`}
        />
        <MiniStat label="کالیبراسیون" value={e.calibration_ratio != null ? fmtDec(e.calibration_ratio, 2) : '—'} sub={e.calibration_n != null ? `n=${fmtInt(e.calibration_n)}` : undefined} cls={(e.calibration_ratio ?? 1) < 0.5 || (e.calibration_ratio ?? 1) > 1.8 ? 'text-warn' : 'text-ink'} />
        <MiniStat label="هزینه‌کشیدگی" value={w?.cost_drag_bps != null ? `${fmtDec(w.cost_drag_bps, 1)} bps` : '—'} sub="به‌ازای هر معامله" cls="text-warn" />
        <MiniStat label="بدترین رشته" value={fmtInt(w?.worst_streak ?? 0)} sub="باخت متوالی" cls={(w?.worst_streak ?? 0) >= 6 ? 'text-down' : 'text-muted'} />
      </div>

      {/* why standing aside — rejection histogram */}
      {rejections.length ? (
        <div className="mt-2.5">
          <div className="mb-1.5 flex items-center justify-between">
            <span className="text-[10px] font-black text-muted">چرا معامله نمی‌کند؟ (۴۰۰ تصمیم آخر)</span>
          </div>
          <div className="flex flex-col gap-1">
            {rejections.map(([reason, n]) => (
              <div key={reason} className="flex items-center gap-2">
                <span className="w-[132px] shrink-0 truncate text-[10px] text-muted" title={reason}>
                  {vrcReasonFa(reason)}
                </span>
                <Gauge value={n} max={rejTotal} tone="warn" className="flex-1" />
                <span className="w-8 shrink-0 text-left text-[10px] font-bold tabular-nums text-faint" dir="ltr">
                  {n}
                </span>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      {/* last decisions */}
      {e.recent_decisions?.length ? (
        <div className="mt-2.5 rounded-lg border border-edge/70 bg-sunken/20 px-2.5 py-2">
          <div className="mb-1 text-[10px] font-black text-muted">آخرین تصمیم‌ها</div>
          <div className="flex flex-col gap-0.5" dir="ltr">
            {e.recent_decisions.slice(0, 4).map((d, i) => (
              <div key={i} className="flex items-center gap-2 text-[10px] leading-4 tabular-nums">
                <span className="w-[68px] shrink-0 text-faint">{String(d.ts ?? '').slice(11, 19)}</span>
                <Chip tone={d.action === 'reject' ? 'muted' : 'teal'}>{d.action === 'reject' ? vrcReasonFa(d.reason) : d.action}</Chip>
                {d.side ? <Chip tone={sideChipTone(d.side)}>{d.side > 0 ? 'L' : 'S'}</Chip> : null}
                {d.score != null ? <span className="truncate text-faint" title={d.detail}>z {fmtDec(d.score, 2)}</span> : null}
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </Card>
  );
}

// ---------- recent trades table ----------

function TradesTable({ engines }: { engines: VrcEngine[] }) {
  const rows = engines
    .flatMap((e) => (e.recent_trades ?? []).map((t) => ({ ...t, engine: e.id })))
    .sort((a, b) => String(b.exit_ts).localeCompare(String(a.exit_ts)))
    .slice(0, 14);
  if (!rows.length) return <EmptyState>هنوز معامله‌ای در دفتر تازه نیست</EmptyState>;
  return (
    <div className="overflow-x-auto scroll-thin">
      <table className="w-full text-[11px] leading-5 tabular-nums" dir="rtl">
        <thead>
          <tr className="border-b border-edge text-faint">
            <th className="px-2 py-1.5 text-start font-bold">زمان خروج (UTC)</th>
            <th className="px-2 py-1.5 text-start font-bold">موتور</th>
            <th className="px-2 py-1.5 text-start font-bold">سمت</th>
            <th className="px-2 py-1.5 text-start font-bold">ورود</th>
            <th className="px-2 py-1.5 text-start font-bold">خروج</th>
            <th className="px-2 py-1.5 text-start font-bold">نت (bps)</th>
            <th className="px-2 py-1.5 text-start font-bold">خالص ($)</th>
            <th className="px-2 py-1.5 text-start font-bold">دلیل</th>
            <th className="px-2 py-1.5 text-start font-bold">نگهداری</th>
            <th className="px-2 py-1.5 text-start font-bold">پایان</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((t, i) => (
            <tr key={`${t.engine}-${t.exit_ts}-${i}`} className="border-b border-edge/50 last:border-0">
              <td className="px-2 py-1 text-start text-faint" dir="ltr">{String(t.exit_ts).slice(5, 19).replace('T', ' ')}</td>
              <td className="px-2 py-1 text-faint" dir="ltr">{t.engine}</td>
              <td className="px-2 py-1">
                <Chip tone={sideChipTone(t.side)} dir="ltr">{t.side > 0 ? 'LONG' : 'SHORT'}</Chip>
              </td>
              <td className="px-2 py-1 text-start" dir="ltr">{fmtPrice(t.entry_price, pricePrecision(t.entry_price))}</td>
              <td className="px-2 py-1 text-start" dir="ltr">{fmtPrice(t.exit_price, pricePrecision(t.exit_price))}</td>
              <td className={`px-2 py-1 text-start font-bold ${pnlCls(t.net_bps)}`} dir="ltr">{fmtDec(t.net_bps, 1)}</td>
              <td className={`px-2 py-1 text-start font-bold ${pnlCls(t.pnl_usd)}`} dir="ltr">{fmtSigned(t.pnl_usd)}</td>
              <td className="px-2 py-1 text-start">{vrcExitFa(t.reason)}</td>
              <td className="px-2 py-1 text-start text-faint" dir="ltr">{t.hold_s != null ? `${fmtDec(t.hold_s, 0)}s` : '—'}</td>
              <td className="px-2 py-1 text-start text-faint">{vrcModeFa(t.exit_mode)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ---------- main ----------

export default function VrcPanel() {
  const { data, stale, lastError, pulseAt } = useVrcState();
  const a = data?.aggregate;

  return (
    <section className="flex flex-col gap-3">
      {/* strip */}
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
        <div className="glass rise relative overflow-hidden rounded-2xl px-3.5 py-2.5">
          <span aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-l from-transparent via-teal/50 to-transparent" />
          <div className="flex items-center gap-1.5 text-[10px] text-faint">
            <Dot tone={stale ? 'down' : 'teal'} /> موتورهای VRC
          </div>
          <div className="mt-1 text-lg font-black leading-7 text-ink">
            {a ? `${fmtInt(a.alive)}/${fmtInt(a.engines)}` : '—'}
            <span className="ms-2 text-[10px] font-bold text-faint">زنده</span>
          </div>
          <div className={`mt-0.5 text-[10px] leading-4 ${stale ? 'text-down' : 'text-faint'}`}>
            {stale ? (lastError ?? 'قطع') : `هر ۵ ثانیه · ${pulseAt ? 'متصل' : 'در حال اتصال'}`}
          </div>
        </div>
        <div className="glass rise-2 rounded-2xl px-3.5 py-2.5">
          <div className="text-[10px] text-faint">سرمایه ۴ موتور</div>
          <div className="grad-num mt-1 text-lg font-black leading-7 tabular-nums">${fmtMoney(a?.equity)}</div>
          <div className="mt-0.5 text-[10px] leading-4 text-faint">مبنا: ${fmtMoney(a?.start_equity)}</div>
        </div>
        <div className="glass rise rounded-2xl px-3.5 py-2.5">
          <div className="text-[10px] text-faint">خالص کل کتاب (۴ موتور)</div>
          <div className={`mt-1 text-lg font-black leading-7 tabular-nums ${pnlCls(a?.net)}`}>{fmtSigned(a?.net)}</div>
          <div className="mt-0.5 text-[10px] leading-4 text-faint">ارای جاری: {fmtSigned(a?.era_net ?? null)}</div>
        </div>
        <div className="glass rise-2 rounded-2xl px-3.5 py-2.5">
          <div className="text-[10px] text-faint">معاملات ارای جاری</div>
          <div className="mt-1 text-lg font-black leading-7 tabular-nums text-ink">{fmtInt(a?.trades)}</div>
          <div className="mt-0.5 text-[10px] leading-4 text-faint">
            {a?.win_rate != null ? `WR ${(a.win_rate * 100).toFixed(1)}%` : '—'} · کارمزد ارای {fmtMoney(a?.fees)}$
          </div>
        </div>
        <div className="glass rise rounded-2xl px-3.5 py-2.5">
          <div className="text-[10px] text-faint">پوزیشن باز</div>
          <div className={`mt-1 text-lg font-black leading-7 tabular-nums ${(a?.open_positions ?? 0) > 0 ? 'text-teal' : 'text-ink'}`}>
            {fmtInt(a?.open_positions)}
          </div>
          <div className="mt-0.5 text-[10px] leading-4 text-faint">{(a?.halted ?? 0) > 0 ? `${a?.halted} هالت` : 'بدون هالت'}</div>
        </div>
        <div className="glass rise-2 rounded-2xl px-3.5 py-2.5">
          <div className="text-[10px] text-faint">نگهبان</div>
          <div className="mt-1 text-lg font-black leading-7 text-ink">
            <span className="text-teal">watchdog</span>
          </div>
          <div className="mt-0.5 text-[10px] leading-4 text-faint">واچ‌داگ هر ۶۰ ثانیه احیا می‌کند</div>
        </div>
      </div>

      {/* engine cards */}
      {data && data.engines?.length ? (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          {data.engines.map((e) => (
            <EngineCard key={e.id} e={e} />
          ))}
        </div>
      ) : (
        <EmptyState>{stale ? 'اتصال به موتورهای VRC برقرار نیست' : 'در حال اتصال به موتورهای VRC…'}</EmptyState>
      )}

      {/* trades ledger */}
      <Card title="دفتر معاملات تازه" sub="آخرین خروج‌های بسته‌شده از تازه‌ترین era هر موتور">
        {data ? <TradesTable engines={data.engines} /> : <EmptyState>—</EmptyState>}
      </Card>
    </section>
  );
}
