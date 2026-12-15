'use client';

// Selected-symbol panel: price head strip, candlestick chart card,
// position card, fovea debug chips and the signals list.

import { useMemo } from 'react';
import type { ChartMarker } from '@/components/PriceChart';
import PriceChart from '@/components/PriceChart';
import PositionCard from '@/components/PositionCard';
import SignalsList from '@/components/SignalsList';
import { Card, Chip, EmptyState } from '@/components/ui';
import { fmtInt, fmtPrice, fmtSigned, pnlCls, pricePrecision } from '@/lib/format';
import { DEBUG_FA } from '@/lib/labels';
import type { SymbolState } from '@/lib/types';

const PRICE_DEBUG_KEYS = new Set(['vwap', 'ema_fast_1m', 'ema_slow_1m', 'atr_now']);
const RATIO_DEBUG_KEYS = new Set(['flow_share', 'vol_pct', 'liq_pct']);
const XTF_DEBUG_KEYS = new Set(['xtf_1m', 'xtf_5m']);
const BPS_DEBUG_KEYS = new Set(['beta_bps', 'e_move_bps']);
const SIGNED_DEBUG_KEYS = new Set(['score', 'z', 'flow_norm', 'beta_eff', 'cal_ratio']);

export default function SymbolPanel({ s, sym }: { s: SymbolState; sym: string }) {
  const candles = s.candles ?? [];
  const lastCandle = candles.length ? candles[candles.length - 1] : null;
  const lastClose = s.last_close ?? (lastCandle ? (lastCandle[4] as number) : null);
  const prec = pricePrecision(lastClose ?? 0);
  const firstClose = candles.length ? (candles[0][4] as number) : null;
  const winPct = firstClose && lastClose ? ((lastClose / firstClose) - 1) * 100 : null;

  // map engine bar-index -> candle ts.
  // candles is the last-N window of `bars`; candle i covers idx = bars - len + i.
  const offset = (s.bars ?? 0) - candles.length;
  const idxTime = (idx: unknown): number | null => {
    const i = (typeof idx === 'number' ? idx : NaN) - offset;
    if (!Number.isInteger(i) || i < 0 || i >= candles.length) return null;
    return candles[i][0] as number;
  };

  // chart markers from gate.opened / gate.closed signals
  const markers = useMemo<ChartMarker[]>(() => {
    const out: ChartMarker[] = [];
    for (const sig of s.signals ?? []) {
      const b = sig.body ?? {};
      if (sig.topic === 'gate.opened') {
        const t = idxTime(b.entry_idx);
        if (t) {
          const short = b.side === 'short';
          out.push({
            time: t / 1000,
            position: short ? 'aboveBar' : 'belowBar',
            color: short ? '#ef4444' : '#22c55e',
            shape: short ? 'arrowDown' : 'arrowUp',
            text: 'ورود',
          });
        }
      } else if (sig.topic === 'gate.closed') {
        const t = idxTime(b.exit_idx);
        if (t) {
          out.push({
            time: t / 1000,
            position: 'aboveBar',
            color: typeof b.pnl === 'number' && b.pnl < 0 ? '#ef4444' : '#22c55e',
            shape: 'square',
            text: '✕',
          });
        }
      }
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [s.signals, offset, candles.length]);

  const position = s.position ?? null;
  const gate = s.gate;
  const feed = s.feed;

  // fovea debug chips — only keys that actually exist (handles missing keys gracefully)
  const debugChips: { key: string; label: string; value: string; tone?: 'up' | 'down' | 'muted' }[] = [];
  for (const [k, v] of Object.entries(s.fovea?.debug ?? {})) {
    if (v === null || v === undefined) continue;
    // per-judge adaptive weight / payoff maps — compact summary, not a number
    if (typeof v === 'object') {
      const parts = Object.entries(v as Record<string, unknown>)
        .filter(([, x]) => x !== null && x !== undefined)
        .map(([kk, x]) => `${kk}:${typeof x === 'number' ? x.toFixed(2) : String(x)}`);
      if (parts.length)
        debugChips.push({ key: k, label: DEBUG_FA[k] ?? k, value: parts.join(' '), tone: 'muted' });
      continue;
    }
    if (!Number.isFinite(v)) continue;
    const label = DEBUG_FA[k] ?? k;
    if (PRICE_DEBUG_KEYS.has(k)) debugChips.push({ key: k, label, value: fmtPrice(v, prec) });
    else if (RATIO_DEBUG_KEYS.has(k)) debugChips.push({ key: k, label, value: `${(v * 100).toFixed(1)}%` });
    else if (XTF_DEBUG_KEYS.has(k))
      debugChips.push({
        key: k,
        label,
        value: v > 0 ? '▲ +1' : v < 0 ? '▼ -1' : '• 0',
        tone: v > 0 ? 'up' : v < 0 ? 'down' : 'muted',
      });
    else if (BPS_DEBUG_KEYS.has(k)) debugChips.push({ key: k, label, value: `${v.toFixed(1)} bps` });
    else if (SIGNED_DEBUG_KEYS.has(k))
      debugChips.push({
        key: k,
        label,
        value: `${v > 0 ? '+' : ''}${v.toFixed(2)}`,
        tone: v > 0 ? 'up' : v < 0 ? 'down' : 'muted',
      });
    else debugChips.push({ key: k, label, value: String(v) });
  }

  return (
    <div className="flex flex-col gap-3">
      {/* price head strip */}
      <section className="glass rise flex flex-wrap items-center gap-x-6 gap-y-3 rounded-2xl px-4 py-3">
        <div className="flex items-end gap-4" dir="ltr">
          <div>
            <div className="text-[10px] text-faint">{sym} · آخرین قیمت بسته</div>
            <div className="grad-num text-3xl font-black leading-9 tabular-nums">{fmtPrice(lastClose, prec)}</div>
          </div>
          {winPct !== null ? (
            <div className={`pb-1.5 text-sm font-black tabular-nums ${pnlCls(winPct)}`}>
              <span dir="ltr">
                {winPct > 0 ? '▲' : winPct < 0 ? '▼' : '•'} {fmtSigned(winPct, 2)}%
              </span>
              <div className="text-[9px] font-normal text-faint">تغییر پنجره ({candles.length} کندل)</div>
            </div>
          ) : null}
        </div>
        <div className="ms-auto flex flex-wrap items-center gap-1.5">
          <Chip tone={gate?.state === 'open' ? 'up' : 'muted'}>گیت: {gate?.state === 'open' ? 'باز' : 'مسطح'}</Chip>
          <Chip tone={candles.length ? 'muted' : 'warn'}>پنجره {candles.length}/240</Chip>
          <Chip tone="muted">نوار {fmtInt(s.bars)}</Chip>
          <Chip tone={s.alive ? 'up' : 'down'}>{s.alive ? 'فید زنده' : 'فید قطع'}</Chip>
          <Chip tone="muted" dir="ltr" title="منبع داده">
            {feed?.source ?? '—'}
          </Chip>
        </div>
      </section>

      {/* chart */}
      <Card
        title={`نمودار ${sym} — کندل ۱دقیقه‌ای`}
        sub="کندل‌های بسته‌شده · حجم در مقیاس جداگانه · خطوط: ورود (سفیدِ خط‌چین)، حد ضرر (قرمز)، حد سود (سبز)"
        right={<Chip tone="muted">زمان‌ها به ساعت تهران</Chip>}
      >
        {candles.length ? (
          <PriceChart candles={candles} position={position} markers={markers} precision={prec} />
        ) : (
          <EmptyState>در حال گرم‌کردن… هنوز کندلی در پنجره نیست</EmptyState>
        )}
      </Card>

      {/* position + fovea debug */}
      <div className="grid gap-3 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <PositionCard position={position} prec={prec} />
        </div>
        <Card title="داده‌های خام فووِیا" sub="معیارهای زیر ساختار تشخیص">
          {debugChips.length ? (
            <div className="flex flex-wrap gap-1.5">
              {debugChips.map((c) => (
                <span
                  key={c.key}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-edge bg-sunken px-2 py-1 text-[10px]"
                >
                  <span className="text-faint">{c.label}</span>
                  <b
                    dir="ltr"
                    className={`tabular-nums ${c.tone === 'up' ? 'text-up' : c.tone === 'down' ? 'text-down' : 'text-ink'}`}
                  >
                    {c.value}
                  </b>
                </span>
              ))}
            </div>
          ) : (
            <EmptyState>داده‌ای نیست</EmptyState>
          )}
        </Card>
      </div>

      {/* signals */}
      <SignalsList signals={s.signals ?? []} fmtP={(v) => fmtPrice(v, prec)} />
    </div>
  );
}
