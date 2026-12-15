"use client";

/* ------------------------------------------------------------------ *
 * VRC-SCALP v1.5.0 — اجزای کوچک مشترک داشبورد
 * ------------------------------------------------------------------ */

import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** عدد با جهت چپ‌به‌راست و فونت مونو (اعداد جدولی) */
export function Num({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <span dir="ltr" className={cn("font-mono tabular-nums", className)}>
      {children}
    </span>
  );
}

/** نقطهٔ زنده — سبز تپنده یا قرمز ثابت */
export function AliveDot({ alive }: { alive: boolean }) {
  return alive ? (
    <span className="relative flex size-2.5" aria-hidden="true">
      <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
      <span className="relative inline-flex size-2.5 rounded-full bg-emerald-400" />
    </span>
  ) : (
    <span
      className="inline-flex size-2.5 rounded-full bg-red-500"
      aria-hidden="true"
    />
  );
}

/** نقطهٔ تپنده با رنگ دلخواه (وضعیت اتصال و…) */
export function PulseDot({
  className = "bg-emerald-400",
}: {
  className?: string;
}) {
  return (
    <span className="relative flex size-2" aria-hidden="true">
      <span
        className={cn(
          "absolute inline-flex h-full w-full animate-ping rounded-full opacity-60",
          className,
        )}
      />
      <span className={cn("relative inline-flex size-2 rounded-full", className)} />
    </span>
  );
}

/** نشان سمت پوزیشن: L سبز / S قرمز */
export function SideBadge({
  side,
  tiny = false,
}: {
  side: number | null;
  tiny?: boolean;
}) {
  if (side === null || side === 0) {
    return <span className="text-zinc-500">—</span>;
  }
  const long = side > 0;
  return (
    <span
      className={cn(
        "inline-flex items-center rounded px-1.5 font-mono font-bold",
        tiny ? "text-[10px]" : "text-xs",
        long
          ? "bg-emerald-500/15 text-emerald-400"
          : "bg-red-500/15 text-red-400",
      )}
    >
      {long ? "L" : "S"}
    </span>
  );
}

/** جعبهٔ آمار کوچک برای داخل کارت موتور */
export function StatBox({
  label,
  value,
  hint,
  tone,
}: {
  label: ReactNode;
  value: ReactNode;
  hint?: ReactNode;
  tone?: string;
}) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-2.5">
      <div className="text-[11px] leading-4 text-zinc-400">{label}</div>
      <div className={cn("mt-0.5 font-mono text-sm font-bold tabular-nums", tone)}>
        {value}
      </div>
      {hint ? <div className="mt-0.5 text-[10px] text-zinc-500">{hint}</div> : null}
    </div>
  );
}

/** تراشهٔ کوچک با متن و شمارنده */
export function Chip({
  children,
  className,
  title,
}: {
  children: ReactNode;
  className?: string;
  title?: string;
}) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex items-center gap-1 rounded-md border border-zinc-700/80 bg-zinc-900/80 px-2 py-0.5 text-[11px] leading-5 text-zinc-300",
        className,
      )}
    >
      {children}
    </span>
  );
}

/** کلاس مشترک اسکرول‌بار نازک برای لیست‌های محدود */
export const thinScroll =
  "overflow-y-auto [scrollbar-width:thin] [scrollbar-color:#3f3f46_transparent] [&::-webkit-scrollbar]:w-1 [&::-webkit-scrollbar-track]:bg-transparent [&::-webkit-scrollbar-thumb]:rounded-full [&::-webkit-scrollbar-thumb]:bg-zinc-700";
