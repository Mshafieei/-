"use client";

/* ------------------------------------------------------------------ *
 * VRC-SCALP v1.5.0 — جریان آخرین تصمیم‌های موتور (۱۲ مورد اخیر)
 * ------------------------------------------------------------------ */

import { ScrollArea } from "@/components/ui/scroll-area";
import { Num, SideBadge } from "@/components/dashboard/bits";
import {
  actionFa,
  anyReasonFa,
  asNum,
  fmt,
  fmtPrice,
  hhmmss,
  parseTs,
  pnlTone,
  type Decision,
} from "@/components/dashboard/lib";
import { cn } from "@/lib/utils";

/** رنگ اکشن: ورود سبز، خروج قرمز، رد خاکستری */
const actionTone = (a: string): string => {
  if (a === "fill_entry" || a === "enter" || a === "place_entry")
    return "text-emerald-400";
  if (a === "exit" || a === "place_exit") return "text-red-400";
  if (a === "reject" || a === "no_trade" || a === "hold")
    return "text-zinc-400";
  return "text-amber-400";
};

export function DecisionsStream({ decisions }: { decisions: Decision[] }) {
  const rows = Array.isArray(decisions) ? decisions.slice(0, 12) : [];
  if (rows.length === 0) {
    return (
      <p className="text-xs leading-5 text-zinc-500">
        هنوز تصمیمی ثبت نشده است.
      </p>
    );
  }
  return (
    <ScrollArea className="max-h-40 rounded-lg border border-zinc-800 bg-zinc-950/60 [&_[data-radix-scroll-area-viewport]]:max-h-40">
      <ul className="divide-y divide-zinc-800/60 px-2 py-1">
        {rows.map((d, i) => {
          const act = typeof d?.action === "string" ? d.action : "";
          const side = asNum(d?.side);
          const t = parseTs(d?.ts);
          const price = asNum(d?.price);
          const size = asNum(d?.size_usd ?? d?.size);
          const pnl = asNum(d?.pnl_usd);
          const score = asNum(d?.score);
          const eMove = asNum(d?.e_move);
          const u = asNum(d?.u);
          const lcb = asNum(d?.lcb);
          const mode =
            d?.entry_mode === "maker"
              ? "میکر"
              : d?.entry_mode === "taker"
                ? "تیکر"
                : null;
          return (
            <li
              key={i}
              className="flex flex-wrap items-center gap-x-2 gap-y-0.5 py-1 text-[11px] leading-5"
            >
              <Num className="text-zinc-500">{t ? hhmmss(t) : "--:--:--"}</Num>
              <span className={cn("font-bold", actionTone(act))}>
                {actionFa(act)}
              </span>
              {side !== null && side !== 0 ? <SideBadge side={side} tiny /> : null}
              {d?.reason ? (
                <span className="text-zinc-400">{anyReasonFa(d.reason)}</span>
              ) : null}
              {price !== null ? (
                <Num className="text-zinc-300">{fmtPrice(price)}</Num>
              ) : null}
              {size !== null ? (
                <Num className="text-zinc-500">${fmt(size, 0)}</Num>
              ) : null}
              {mode ? (
                <span className="text-zinc-500">({mode})</span>
              ) : null}
              {pnl !== null ? (
                <Num className={cn("font-bold", pnlTone(pnl))}>
                  {fmt(pnl, 2)}$
                </Num>
              ) : null}
              {score !== null ? (
                <span className="text-zinc-500">
                  امتیاز <Num className="text-zinc-300">{fmt(score, 2)}</Num>
                </span>
              ) : null}
              {eMove !== null ? (
                <span className="text-zinc-500">
                  e_move{" "}
                  <Num className="text-zinc-300">{fmt(eMove, 1)}</Num>
                </span>
              ) : null}
              {u !== null ? (
                <span className="text-zinc-500">
                  u <Num className="text-zinc-300">{fmt(u, 2)}</Num>
                </span>
              ) : null}
              {lcb !== null ? (
                <span className="text-zinc-500">
                  lcb <Num className="text-zinc-300">{fmt(lcb, 2)}</Num>
                </span>
              ) : null}
              {typeof d?.state === "string" && d.state ? (
                <span className="text-zinc-600">{d.state}</span>
              ) : null}
            </li>
          );
        })}
      </ul>
    </ScrollArea>
  );
}
