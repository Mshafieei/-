'use client';

// KPI hero band: equity, PnL, trades, win rate, fees, open positions, immune alerts.
// Handles every null/missing aggregate field with «—».

import type { EnneadState } from '@/lib/types';
import { fmtInt, fmtMoney, fmtSigned, pnlCls } from '@/lib/format';
import React from 'react';

function Kpi({
  label,
  value,
  sub,
  valueCls = 'text-ink',
  grad = false,
  icon,
}: {
  label: string;
  value: React.ReactNode;
  sub?: React.ReactNode;
  valueCls?: string;
  grad?: boolean;
  icon?: React.ReactNode;
}) {
  return (
    <div className="glass group relative overflow-hidden rounded-2xl px-3.5 py-2.5">
      <span
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-l from-transparent via-teal/50 to-transparent opacity-70"
      />
      <div className="flex items-center gap-1.5 text-[10px] text-faint">
        {icon ? <span className="text-[11px] leading-none opacity-80">{icon}</span> : null}
        {label}
      </div>
      <div
        className={`mt-1 truncate text-lg font-black leading-7 tabular-nums ${grad ? 'grad-num' : ''} ${valueCls}`}
      >
        {value}
      </div>
      {sub ? <div className="mt-0.5 truncate text-[10px] leading-4 text-faint">{sub}</div> : null}
    </div>
  );
}

export default function KpiStrip({ data }: { data: EnneadState }) {
  const a = data.aggregate ?? {};
  const wr = typeof a.win_rate === 'number' ? a.win_rate : null;
  const trades = a.trades ?? null;
  const alerts = a.immune_alerts ?? 0;

  const openSyms = data.per_symbol
    ? Object.entries(data.per_symbol)
        .filter(([, s]) => s?.position)
        .map(([sym]) => sym)
    : [];

  return (
    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-7">
      <Kpi
        label="سرمایه (Equity)"
        icon="◈"
        value={`$${fmtMoney(a.equity)}`}
        grad
        sub={<>ابتدای نشست: {fmtMoney(a.initial_equity)}</>}
      />
      <Kpi
        label="سود/زیان نشست"
        icon="⇅"
        value={fmtSigned(a.pnl)}
        valueCls={pnlCls(a.pnl)}
        sub={<span className={pnlCls(a.pnl_pct)}>{fmtSigned(a.pnl_pct)}%</span>}
      />
      <Kpi
        label="معاملات بسته‌شده (کل)"
        icon="⇄"
        value={fmtInt(trades)}
        sub={
          <>
            <span className="text-up">{fmtInt(a.wins)} برد</span>
            {' · '}
            <span className="text-down">{fmtInt(a.losses)} باخت</span>
            <span className="text-faint"> · این نشست {fmtInt(a.trades_session ?? 0)}</span>
          </>
        }
      />
      <Kpi
        label="نرخ برد"
        icon="◎"
        value={wr === null ? '—' : `${(wr * 100).toFixed(1)}%`}
        valueCls={wr === null ? 'text-faint' : wr >= 0.5 ? 'text-up' : 'text-muted'}
        sub={trades ? 'از معاملات بسته‌شده (کل)' : 'هنوز معامله‌ای بسته نشده'}
      />
      <Kpi label="کارمزد کل" icon="✂" value={fmtMoney(a.fees_total)} valueCls="text-warn" sub="کارمزد و لغزش نشست" />
      <Kpi
        label="پوزیشن باز"
        icon="⬚"
        value={fmtInt(a.open_positions)}
        valueCls={(a.open_positions ?? 0) > 0 ? 'text-teal' : 'text-ink'}
        sub={openSyms.length ? <span className="text-teal">{openSyms.join('، ')}</span> : 'گیت همه‌ی نمادها مسطح'}
      />
      <Kpi
        label="هشدار ایمنی"
        icon="⚠"
        value={fmtInt(alerts)}
        valueCls={alerts > 0 ? 'text-down' : 'text-faint'}
        sub={alerts > 0 ? 'نیاز به بررسی فوری' : 'بدون هشدار'}
      />
    </div>
  );
}
