'use client';

// Trades tab — closed trades of all symbols merged (newest first).

import { useMemo } from 'react';
import type { EnneadState, Trade } from '@/lib/types';
import { fmtClock, fmtDec, fmtFull, fmtInt, fmtPrice, fmtQty, fmtSigned, pnlCls, pricePrecision } from '@/lib/format';
import { exitFa } from '@/lib/labels';
import { Card, Chip, EmptyState } from '@/components/ui';

interface Row {
  sym: string;
  t: Trade;
  prec: number;
}

export default function TradesTab({ state }: { state: EnneadState }) {
  const rows = useMemo<Row[]>(() => {
    const out: Row[] = [];
    for (const [sym, s] of Object.entries(state.per_symbol ?? {})) {
      const prec = pricePrecision(s?.last_close ?? s?.trades?.[0]?.entry_price ?? 0);
      for (const t of s?.trades ?? []) out.push({ sym, t, prec });
    }
    out.sort((a, b) => (b.t.closed_ts ?? b.t.opened_ts ?? 0) - (a.t.closed_ts ?? a.t.opened_ts ?? 0));
    return out;
  }, [state]);

  const th = 'px-2 py-2 text-start font-medium';
  const td = 'px-2 py-2 whitespace-nowrap';

  return (
    <Card title="معاملات بسته‌شده" sub={`${rows.length} معامله · همه‌ی نمادها · جدیدترین در بالا`}>
      {rows.length ? (
        <div className="overflow-x-auto scroll-thin">
          <table className="w-full min-w-[900px] text-xs">
            <thead>
              <tr className="border-b border-edge text-[10px] text-faint">
                <th className={th}>نماد</th>
                <th className={th}>جهت</th>
                <th className={th}>ورود</th>
                <th className={th}>خروج</th>
                <th className={th}>مقدار</th>
                <th className={th}>سود/زیان</th>
                <th className={th}>R</th>
                <th className={th}>دلیل خروج</th>
                <th className={th}>کندل</th>
                <th className={th}>زمان</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ sym, t, prec }) => (
                <tr
                  key={`${sym}-${t.id ?? t.entry_idx}-${t.closed_ts ?? 'x'}`}
                  className="border-b border-edge/50 transition-colors last:border-0 hover:bg-sunken/40"
                >
                  <td className={`${td} font-bold`} dir="ltr">
                    {sym}
                  </td>
                  <td className={td}>
                    <Chip tone={t.side === 'short' ? 'down' : 'up'}>{t.side === 'short' ? 'شورت' : 'لانگ'}</Chip>
                  </td>
                  <td className={`${td} tabular-nums`} dir="ltr">
                    {fmtPrice(t.entry_price, prec)}
                  </td>
                  <td className={`${td} tabular-nums`} dir="ltr">
                    {fmtPrice(t.exit_price, prec)}
                  </td>
                  <td className={`${td} tabular-nums text-muted`} dir="ltr">
                    {fmtQty(t.qty)}
                  </td>
                  <td className={`${td} font-black tabular-nums ${pnlCls(t.pnl)}`} dir="ltr">
                    {fmtSigned(t.pnl)}
                  </td>
                  <td className={`${td} tabular-nums ${pnlCls(t.pnl_r)}`} dir="ltr">
                    {fmtDec(t.pnl_r, 2)}
                  </td>
                  <td className={`${td} text-muted`}>{exitFa(t.exit_reason)}</td>
                  <td className={`${td} tabular-nums text-muted`} dir="ltr">
                    {fmtInt(t.exit_detail?.bars_held)}
                  </td>
                  <td className={`${td} tabular-nums text-faint`} title={fmtFull(t.closed_ts)} dir="ltr">
                    {fmtClock(t.closed_ts)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyState>معامله‌ای بسته نشده</EmptyState>
      )}
    </Card>
  );
}
