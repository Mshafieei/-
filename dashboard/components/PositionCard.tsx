'use client';

// Open-position card (subdued «پوزیشن باز نیست» when flat).

import type { Position } from '@/lib/types';
import { fmtClock, fmtDec, fmtInt, fmtPctRaw, fmtPrice, fmtQty, fmtSigned, pnlCls } from '@/lib/format';
import { Card, Chip, EmptyState } from '@/components/ui';

function Box({
  label,
  value,
  sub,
  cls = 'text-ink',
  ltr = true,
}: {
  label: string;
  value: React.ReactNode;
  sub?: React.ReactNode;
  cls?: string;
  ltr?: boolean;
}) {
  return (
    <div className="min-w-0 rounded-lg border border-edge/70 bg-sunken/60 px-3 py-2">
      <div className="text-[10px] text-faint">{label}</div>
      <div className={`mt-0.5 truncate text-sm font-black tabular-nums ${cls}`} dir={ltr ? 'ltr' : undefined}>
        {value}
      </div>
      {sub ? <div className="mt-0.5 truncate text-[9px] text-faint">{sub}</div> : null}
    </div>
  );
}

export default function PositionCard({ position, prec }: { position: Position | null; prec: number }) {
  if (!position) {
    return (
      <Card title="پوزیشن" sub="گیتکیپر — تنها لمس‌کننده‌ی پول">
        <EmptyState>پوزیشن باز نیست — گیت مسطح است</EmptyState>
      </Card>
    );
  }

  const b = position.brackets ?? {};
  const side = position.side === 'short' ? 'short' : position.side === 'long' ? 'long' : null;

  return (
    <Card
      title="پوزیشن باز"
      sub="گیتکیپر — تنها لمس‌کننده‌ی پول"
      right={<Chip tone={side === 'short' ? 'down' : 'up'}>{side === 'short' ? 'شورت' : 'لانگ'}</Chip>}
    >
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Box label="مقدار" value={fmtQty(position.qty)} />
        <Box label="قیمت ورود" value={fmtPrice(position.entry_price, prec)} />
        <Box label="مارک" value={fmtPrice(position.mark, prec)} />
        <Box
          label="سود/زیان معلق"
          value={fmtSigned(position.uPnL)}
          cls={pnlCls(position.uPnL)}
          sub={<>{fmtDec(position.uPnL_r, 2)}R</>}
        />
        <Box label="حد ضرر (SL)" value={fmtPrice(b.sl, prec)} cls="text-down" sub={fmtPctRaw(b.sl_pct)} />
        <Box label="حد سود (TP)" value={fmtPrice(b.tp, prec)} cls="text-up" sub={fmtPctRaw(b.tp_pct)} />
        <Box
          label="مهاجرت براکت"
          value={fmtInt(b.migrations)}
          sub={b.forced ? 'براکت اجباری' : 'براکت معمولی'}
        />
        <Box
          label="باز شدن"
          value={fmtClock(position.opened_ts)}
          ltr
          cls="text-muted"
          sub={<>{fmtInt(b.bars_held)} کندل نگهداری</>}
        />
      </div>
    </Card>
  );
}
