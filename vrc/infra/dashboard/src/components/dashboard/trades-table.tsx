"use client";

/* ------------------------------------------------------------------ *
 * VRC-SCALP v1.5.0 — جدول معاملات بسته‌شده (۱۲ اخیر) برای هر موتور
 * hold_s ممکن است غایب باشد — از entry_ts/exit_ts مشتق می‌کنیم.
 * ------------------------------------------------------------------ */

import { Num, SideBadge, thinScroll } from "@/components/dashboard/bits";
import {
  asNum,
  exitReasonFa,
  fmt,
  fmtPrice,
  fmtSigned,
  holdFa,
  parseTs,
  pnlTone,
  type TradeRow,
} from "@/components/dashboard/lib";
import { cn } from "@/lib/utils";

export function TradesTable({ trades }: { trades: TradeRow[] }) {
  const rows: TradeRow[] = Array.isArray(trades) ? trades.slice(0, 12) : [];
  if (rows.length === 0) {
    return (
      <p className="text-xs leading-5 text-zinc-500">
        هنوز معامله‌ای بسته نشده است.
      </p>
    );
  }
  return (
    <div
      className={cn(
        "max-h-60 overflow-auto rounded-lg border border-zinc-800 bg-zinc-950/60",
        thinScroll,
      )}
    >
      <table className="w-full min-w-[540px] text-[11px] leading-5">
        <caption className="sr-only">معاملات بسته‌شدهٔ اخیر این موتور</caption>
        <thead className="sticky top-0 z-10 bg-zinc-900 text-zinc-400">
          <tr>
            <th scope="col" className="px-2 py-1.5 text-right font-medium">
              سمت
            </th>
            <th scope="col" className="px-2 py-1.5 text-right font-medium">
              ورود
            </th>
            <th scope="col" className="px-2 py-1.5 text-right font-medium">
              خروج
            </th>
            <th scope="col" className="px-2 py-1.5 text-right font-medium">
              ناخالص bps
            </th>
            <th scope="col" className="px-2 py-1.5 text-right font-medium">
              خالص bps
            </th>
            <th scope="col" className="px-2 py-1.5 text-right font-medium">
              سود/زیان
            </th>
            <th scope="col" className="px-2 py-1.5 text-right font-medium">
              دلیل
            </th>
            <th scope="col" className="px-2 py-1.5 text-right font-medium">
              نگه‌داشت
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((t, i) => {
            const side = asNum(t?.side);
            const entry = asNum(t?.entry_price);
            const exit = asNum(t?.exit_price);
            const gross = asNum(t?.gross_bps);
            const net = asNum(t?.net_bps);
            const pnl = asNum(t?.pnl_usd);
            const hold =
              asNum(t?.hold_s) ??
              (() => {
                const a = parseTs(t?.entry_ts);
                const b = parseTs(t?.exit_ts);
                return a !== null && b !== null ? (b - a) / 1000 : null;
              })();
            return (
              <tr
                key={i}
                className="border-t border-zinc-800/60 hover:bg-zinc-900/40"
              >
                <td className="px-2 py-1">
                  <SideBadge side={side} tiny />
                </td>
                <td className="px-2 py-1">
                  <Num className="text-zinc-300">{fmtPrice(entry)}</Num>
                </td>
                <td className="px-2 py-1">
                  <Num className="text-zinc-300">{fmtPrice(exit)}</Num>
                </td>
                <td className="px-2 py-1">
                  <Num className={pnlTone(gross)}>{fmt(gross, 1)}</Num>
                </td>
                <td className="px-2 py-1">
                  <Num className={cn("font-bold", pnlTone(net))}>
                    {fmt(net, 1)}
                  </Num>
                </td>
                <td className="px-2 py-1">
                  <Num className={pnlTone(pnl)}>
                    {pnl === null ? "—" : `${fmtSigned(pnl, 2)}$`}
                  </Num>
                </td>
                <td className="px-2 py-1 text-zinc-300">
                  {exitReasonFa(t?.reason)}
                </td>
                <td className="px-2 py-1">
                  <Num className="text-zinc-400">{holdFa(hold)}</Num>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
