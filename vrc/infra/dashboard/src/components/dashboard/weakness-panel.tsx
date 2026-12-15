"use client";

/* ------------------------------------------------------------------ *
 * VRC-SCALP v1.5.0 — «پنل ضعف‌یابی زنده»
 * (الف) نوار انتساب هزینه: ناخالص در برابر کارمزد
 * (ب) تفکیک بر اساس دلیل خروج + نت خالص و میانهٔ نگه‌داشت
 * (ج) تراشه‌های سطل‌های نگه‌داشت
 * ------------------------------------------------------------------ */

import { Stethoscope } from "lucide-react";
import { Chip, Num, thinScroll } from "@/components/dashboard/bits";
import {
  asNum,
  exitReasonFa,
  fmt,
  fmtSigned,
  holdFa,
  money,
  moneySigned,
  pnlTone,
  HOLD_BUCKET_FA,
  HOLD_BUCKET_ORDER,
  type WeaknessInfo,
} from "@/components/dashboard/lib";
import { cn } from "@/lib/utils";

export function WeaknessPanel({ w }: { w: WeaknessInfo }) {
  const gross = asNum(w?.gross_usd);
  const fees = asNum(w?.fees_usd);
  const net = asNum(w?.net_usd);
  const drag = asNum(w?.cost_drag_bps);
  const total = asNum(w?.trades_total) ?? 0;
  const wrRaw = asNum(w?.win_rate);
  const wrPct = wrRaw === null ? null : wrRaw <= 1 ? wrRaw * 100 : wrRaw;
  const streak = asNum(w?.worst_streak);

  const reasons = Object.entries(w?.by_reason ?? {})
    .map(([k, v]) => ({
      k,
      n: asNum(v?.n) ?? 0,
      net: asNum(v?.net_usd),
      grossAvg: asNum(v?.gross_bps_avg),
      hold: asNum(v?.med_hold_s),
    }))
    .filter((r) => r.n > 0 || r.net !== null)
    .sort((a, b) => (a.net ?? 0) - (b.net ?? 0)); // بدترین اول

  const bucketsRaw = w?.hold_buckets ?? {};
  const bucketKeys = [
    ...HOLD_BUCKET_ORDER.filter((k) => bucketsRaw[k]),
    ...Object.keys(bucketsRaw).filter((k) => !HOLD_BUCKET_ORDER.includes(k)),
  ];

  const gAbs = gross === null ? 0 : Math.abs(gross);
  const fAbs = fees === null ? 0 : Math.abs(fees);
  const barTotal = gAbs + fAbs;
  const wGross = barTotal > 0 ? (gAbs / barTotal) * 100 : 0;
  const wFees = barTotal > 0 ? (fAbs / barTotal) * 100 : 0;

  return (
    <section
      aria-label="پنل ضعف‌یابی زنده"
      className="rounded-lg border border-amber-900/50 bg-amber-950/10 p-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h4 className="flex items-center gap-1.5 text-xs font-bold text-amber-400">
          <Stethoscope className="size-3.5" aria-hidden="true" />
          پنل ضعف‌یابی زنده
        </h4>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-zinc-400">
          <span>
            <Num className="text-zinc-200">{fmt(total, 0)}</Num> معامله
          </span>
          {wrPct !== null ? (
            <span>
              وین‌ریت{" "}
              <Num className="text-zinc-200">{fmt(wrPct, 1)}%</Num>
            </span>
          ) : null}
          {net !== null ? (
            <span>
              نت <Num className={cn("font-bold", pnlTone(net))}>{moneySigned(net)}</Num>
            </span>
          ) : null}
          {streak !== null ? (
            <span>
              بدترین رشتهٔ ضرر{" "}
              <Num className="text-red-400">{fmt(streak, 0)}</Num>
            </span>
          ) : null}
        </div>
      </div>

      {/* (الف) انتساب هزینه */}
      <div className="mt-2.5">
        <div
          className="flex h-2.5 w-full overflow-hidden rounded-full bg-zinc-800"
          role="img"
          aria-label={`سهم ناخالص ${fmt(gross, 2)} دلار و کارمزد ${fmt(fees, 2)} دلار`}
        >
          <div
            style={{ width: `${wGross}%` }}
            className={gross !== null && gross < 0 ? "bg-red-500" : "bg-emerald-500"}
          />
          <div style={{ width: `${wFees}%` }} className="bg-amber-500" />
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-zinc-400">
          <span className="flex items-center gap-1">
            <span
              className={cn(
                "inline-block size-2 rounded-sm",
                gross !== null && gross < 0 ? "bg-red-500" : "bg-emerald-500",
              )}
              aria-hidden="true"
            />
            ناخالص{" "}
            <Num className={pnlTone(gross)}>{money(gross)}</Num>
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block size-2 rounded-sm bg-amber-500" aria-hidden="true" />
            کارمزد (نشتی){" "}
            <Num className="text-amber-400">{money(fees)}</Num>
          </span>
          {drag !== null ? (
            <span>
              درگ هزینه{" "}
              <Num className="text-amber-400">{fmt(drag, 1)} bps</Num>
            </span>
          ) : null}
        </div>
      </div>

      {/* (ب) تفکیک بر اساس دلیل خروج */}
      {reasons.length > 0 ? (
        <ul
          className={cn(
            "mt-2.5 max-h-40 divide-y divide-zinc-800/60 rounded-lg border border-zinc-800 bg-zinc-950/60",
            thinScroll,
          )}
        >
          {reasons.map((r) => (
            <li
              key={r.k}
              className="flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5 px-2.5 py-1 text-[11px]"
            >
              <span className="text-zinc-300">{exitReasonFa(r.k)}</span>
              <span className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-zinc-500">
                <span>
                  <Num className="text-zinc-300">{fmt(r.n, 0)}</Num> معامله
                </span>
                {r.hold !== null ? (
                  <span>
                    میانهٔ نگه‌داشت{" "}
                    <Num className="text-zinc-300">{holdFa(r.hold)}</Num>
                  </span>
                ) : null}
                {r.grossAvg !== null ? (
                  <span>
                    ناخالص{" "}
                    <Num className="text-zinc-300">{fmt(r.grossAvg, 1)} bps</Num>
                  </span>
                ) : null}
                <Num className={cn("font-bold", pnlTone(r.net))}>
                  {moneySigned(r.net)}
                </Num>
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-2.5 text-[11px] leading-5 text-zinc-500">
          هنوز دادهٔ کافی برای تفکیک دلایل خروج وجود ندارد.
        </p>
      )}

      {/* (ج) سطل‌های نگه‌داشت */}
      {bucketKeys.length > 0 ? (
        <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] text-zinc-500">نگه‌داشت:</span>
          {bucketKeys.map((k) => {
            const b = bucketsRaw[k] ?? {};
            const n = asNum(b?.n) ?? 0;
            const bnet = asNum(b?.net_usd);
            return (
              <Chip key={k} title={`سطل ${k}`}>
                <span>{HOLD_BUCKET_FA[k] ?? k}</span>
                <Num className="text-zinc-400">{fmt(n, 0)}</Num>
                <Num className={pnlTone(bnet)}>{fmtSigned(bnet, 1)}$</Num>
              </Chip>
            );
          })}
        </div>
      ) : null}
    </section>
  );
}
