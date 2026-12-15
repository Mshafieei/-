"use client";

/* ------------------------------------------------------------------ *
 * VRC-SCALP v1.5.0 — کارت یک موتور زنده (honest_BTC / honest_SOL /
 * honest_DOGE / exectest_BTC). هر فیلد ممکن است غایب باشد — همه‌جا دفاعی.
 * ------------------------------------------------------------------ */

import {
  AlertTriangle,
  Crosshair,
  Gauge,
  OctagonAlert,
  Scale,
  ScanSearch,
  ShieldCheck,
  Timer,
} from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { Progress } from "@/components/ui/progress";
import { AliveDot, Chip, Num, SideBadge, StatBox } from "@/components/dashboard/bits";
import { DecisionsStream } from "@/components/dashboard/decisions-stream";
import { TradesTable } from "@/components/dashboard/trades-table";
import { WeaknessPanel } from "@/components/dashboard/weakness-panel";
import {
  asNum,
  fmt,
  fmtPrice,
  gateReasonFa,
  holdFa,
  money,
  moneySigned,
  parseTs,
  pnlTone,
  uptimeFa,
  type EngineEntry,
} from "@/components/dashboard/lib";
import { cn } from "@/lib/utils";

export function EngineCard({
  profile,
  symbol,
  entry,
  nowMs,
}: {
  profile: string;
  symbol: string;
  entry: EngineEntry | null;
  nowMs: number;
}) {
  const st = entry?.state ?? null;
  const engine = st?.engine ?? null;
  const paper = st?.paper ?? null;
  const honest = profile === "honest";
  const alive = Boolean(entry?.alive);

  const startEq = asNum(st?.start_equity) ?? 10000;
  const booked = asNum(paper?.booked_equity);
  const mtm = asNum(paper?.equity);
  const engEq = asNum(engine?.equity);
  const fees = asNum(paper?.fees_paid);
  const tradesClosed = asNum(engine?.trades_closed) ?? 0;
  const paperN = asNum(paper?.n_trades) ?? 0;
  const pnl = booked === null ? null : booked - startEq;

  /* ---------------- پوزیشن باز (ادغام engine + paper) ---------------- */
  const epos = engine?.position ?? null;
  const ppos = paper?.position ?? null;
  const posSide = asNum(epos?.side ?? ppos?.side);
  const posEntry = asNum(epos?.entry_price ?? ppos?.px);
  const posSize = asNum(epos?.size_usd ?? ppos?.size_usd);
  const posStopBps = asNum(epos?.stop_bps);
  const posTpBps = asNum(epos?.tp_bps);
  const posStopPx = asNum(ppos?.stop_px);
  const posTpPx = asNum(ppos?.tp_px);
  const posMfe = asNum(epos?.mfe_bps);
  const trailArmed = Boolean(epos?.trail_armed);
  const tpModeRaw =
    (typeof epos?.tp_mode === "string" ? epos.tp_mode : null) ??
    (typeof ppos?.mode === "string" ? ppos.mode : null);
  const tpMode =
    tpModeRaw === "maker"
      ? "میکر (پسیو)"
      : tpModeRaw === "taker"
        ? "تیکر"
        : null;
  const confirmN = asNum(epos?.entry_confirm_n);
  const entryTsMs = parseTs(ppos?.entry_ts);
  const holdS =
    asNum(epos?.hold_s) ??
    (entryTsMs !== null ? (nowMs - entryTsMs) / 1000 : null);
  const hasPos = posSide !== null && posSide !== 0;

  /* ---------------- چرا معامله نمی‌کند؟ ---------------- */
  const trades = Array.isArray(entry?.trades) ? entry.trades : [];
  let lastExitMs: number | null = null;
  for (const t of trades.slice(0, 4)) {
    const ms = parseTs(t?.exit_ts);
    if (ms !== null) {
      lastExitMs = ms;
      break;
    }
  }
  const recentTrade =
    lastExitMs !== null && nowMs - lastExitMs < 15 * 60 * 1000;
  const showWhyNot = alive && !hasPos && !recentTrade;
  const gates = Object.entries(st?.gate_rejections_last400 ?? {})
    .map(([k, v]) => ({ k, n: asNum(v) ?? 0 }))
    .filter((g) => g.n > 0)
    .sort((a, b) => b.n - a.n)
    .slice(0, 6);
  const totalGates = gates.reduce((s, g) => s + g.n, 0);

  /* ---------------- کالیبراسیون ---------------- */
  const cal = engine?.calibration ?? null;
  const calRatio = asNum(cal?.cal_ratio);
  const calN = asNum(cal?.cal_n);
  const pWin = asNum(cal?.p_win);
  const brStop = asNum(cal?.br_stop_bps);
  const brTp = asNum(cal?.br_tp_bps);
  const calState = typeof cal?.state === "string" ? cal.state : null;

  /* ---------------- فید ---------------- */
  const feedAge = asNum(st?.feed?.last_quote_age_s);
  const feedOk = st?.feed?.ok ?? (feedAge !== null ? feedAge < 10 : null);
  const quote = paper?.last_quote ?? null;
  const pendingEntry = Boolean(engine?.pending_entry);

  /* ---------------- v1.7.0: اُراکل EV + قفل نوسان ---------------- */
  const oracle = (engine as { race_oracle?: Record<string, unknown> } | null)
    ?.race_oracle ?? null;
  const oN = asNum(oracle?.n_ring) ?? 0;
  const oRealized = asNum(oracle?.realized_p);
  const oModel = asNum(oracle?.model_p);
  const oSideEv = (oracle?.side_ev ?? null) as
    | Record<string, unknown>
    | null;
  const lockoutUntilMs = parseTs(
    (engine as { vol_lockout_until?: unknown } | null)
      ?.vol_lockout_until ?? null,
  );
  const lockoutActive =
    lockoutUntilMs !== null && lockoutUntilMs > nowMs - 60_000;
  const hasOraclePanel = oN > 0 || lockoutActive;

  /* ---------------- v1.5.0: فیدبک براکت + وضعیت ضرر ---------------- */
  const bf = (st as { bracket_feedback?: Record<string, unknown> } | null)
    ?.bracket_feedback ?? null;
  const runner = (st as { runner?: Record<string, unknown> } | null)
    ?.runner ?? null;
  const floorMult = asNum(bf?.stop_floor_mult);
  const pStopTrail = asNum(bf?.p_stop_trailing);
  const bfN = asNum(bf?.n_window);
  const consecStops = asNum(runner?.consec_stops);
  const sizeMult = asNum(runner?.size_mult);
  const cooldownUntil = asNum(runner?.cooldown_until);
  const cooldownLeftS =
    cooldownUntil && cooldownUntil > nowMs / 1000
      ? cooldownUntil - nowMs / 1000
      : null;
  const hasLossState =
    floorMult !== null ||
    pStopTrail !== null ||
    (consecStops !== null && consecStops > 0) ||
    (sizeMult !== null && sizeMult < 1) ||
    cooldownLeftS !== null;

  return (
    <Card
      className={cn(
        "min-w-0 flex flex-col gap-3 rounded-xl border py-4",
        alive ? "border-zinc-800 bg-zinc-900/50" : "border-zinc-800/60 bg-zinc-900/25",
      )}
    >
      <section aria-label={`موتور ${profile} ${symbol}`} className="contents">
        <CardHeader className="gap-2 px-4 py-0">
          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5">
            <div className="flex items-center gap-2">
              {honest ? (
                <ShieldCheck className="size-4.5 text-emerald-400" aria-hidden="true" />
              ) : (
                <Crosshair className="size-4.5 text-amber-400" aria-hidden="true" />
              )}
              <CardTitle className="text-sm font-bold">
                {honest ? "صادقانه" : "تشخیصی"}
                <span className="mx-1.5 text-zinc-600" aria-hidden="true">·</span>
                <Num className="text-zinc-200">{symbol}</Num>
              </CardTitle>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge variant="outline" className="gap-1 font-mono text-[11px] text-zinc-300">
                {typeof st?.venue === "string" && st.venue ? st.venue : "—"}
              </Badge>
              <span
                className={cn(
                  "flex items-center gap-1.5 text-[11px]",
                  alive ? "text-emerald-400" : "text-red-400",
                )}
              >
                <AliveDot alive={alive} />
                {alive ? "زنده" : st ? "متوقف" : "در انتظار داده"}
              </span>
              {st ? (
                <Badge variant="outline" className="gap-1 text-[11px] text-zinc-400">
                  <Timer className="size-3" aria-hidden="true" />
                  {uptimeFa(st.uptime_s)}
                </Badge>
              ) : null}
              {feedAge !== null ? (
                <Badge
                  variant="outline"
                  className={cn(
                    "gap-1 font-mono text-[11px]",
                    feedOk === false || feedAge >= 10
                      ? "border-red-900/70 text-red-400"
                      : "border-emerald-900/70 text-emerald-400",
                  )}
                >
                  فید {fmt(feedAge, 1)}s
                </Badge>
              ) : null}
            </div>
          </div>
          {st ? (
            <p className="text-[11px] leading-5 text-zinc-500">
              {honest
                ? "گیت‌های تولیدی فعال — ایستادن کنار وقتی مزیت، هزینه را نمی‌پردازد رفتار درست موتور است."
                : "ابزار تشخیص چرخهٔ اجرا؛ گیت‌ها شل است و ضرر انتظار می‌رود."}
            </p>
          ) : null}
        </CardHeader>

        {st ? (
          <CardContent className="flex flex-1 flex-col gap-3 px-4 py-0">
            {/* هشدار دائمی پروفایل تشخیصی */}
            {!honest ? (
              <div
                role="note"
                className="flex items-center gap-2 rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 text-[11px] leading-5 text-amber-400"
              >
                <AlertTriangle className="size-3.5 shrink-0" aria-hidden="true" />
                پروفایل تشخیصی — گیت‌ها باز است؛ ادعای سود نیست
              </div>
            ) : null}

            {/* توقف موتور */}
            {engine?.halted ? (
              <div
                role="alert"
                className="flex items-center gap-2 rounded-md border border-red-800 bg-red-950/40 px-3 py-1.5 text-[11px] leading-5 text-red-400"
              >
                <OctagonAlert className="size-3.5 shrink-0" aria-hidden="true" />
                موتور متوقف است
                {engine.halt_reason ? ` — ${engine.halt_reason}` : ""}
                {asNum(engine?.consecutive_losses) ? (
                  <span className="ms-1">
                    (ضررهای متوالی:{" "}
                    <Num className="text-red-300">
                      {fmt(engine?.consecutive_losses, 0)}
                    </Num>
                    )
                  </span>
                ) : null}
              </div>
            ) : null}

            {/* بلوک سرمایه */}
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              <StatBox
                label="اکوییتی موتور"
                value={money(engEq)}
                hint={`شروع ${money(startEq, 0)}`}
              />
              <StatBox
                label="پیپر (بسته‌شده)"
                value={money(booked)}
                hint={
                  pnl === null ? undefined : (
                    <Num className={pnlTone(pnl)}>{moneySigned(pnl)}</Num>
                  )
                }
              />
              <StatBox
                label="پیپر MTM"
                value={money(mtm)}
                hint="با ارزش‌گذاری لحظه‌ای"
              />
              <StatBox
                label="کارمزد پرداختی"
                value={money(fees)}
                tone="text-amber-400"
                hint="نشتی هزینهٔ اجرا"
              />
              <StatBox
                label="معاملات بسته‌شده"
                value={<Num>{fmt(tradesClosed, 0)}</Num>}
                hint="شمارش موتور"
              />
              <StatBox
                label="اجراهای پیپر"
                value={<Num>{fmt(paperN, 0)}</Num>}
                hint="شمارش بروکر کاغذی"
              />
            </div>

            {/* کوت لحظه‌ای */}
            {quote ? (
              <p className="text-[11px] leading-5 text-zinc-500">
                کوت:{" "}
                <Num className="text-emerald-400">{fmtPrice(quote.bid)}</Num>
                {" / "}
                <Num className="text-red-400">{fmtPrice(quote.ask)}</Num>
                {" — اسپرد "}
                <Num className="text-zinc-300">
                  {fmt(quote.spread_bps, 3)} bps
                </Num>
              </p>
            ) : null}

            {/* پوزیشن باز */}
            <div
              className={cn(
                "rounded-lg border p-3",
                hasPos
                  ? "border-emerald-900/70 bg-emerald-950/20"
                  : "border-zinc-800 bg-zinc-950/60",
              )}
            >
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-[11px] font-bold text-zinc-400">
                  پوزیشن باز
                </h4>
                {pendingEntry ? (
                  <Chip className="border-amber-700/60 text-amber-400">
                    سفارش ورود در صف
                  </Chip>
                ) : null}
              </div>
              {hasPos ? (
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <StatBox
                    label="سمت / ورود"
                    value={
                      <span className="flex items-center gap-1.5">
                        <SideBadge side={posSide} />
                        <Num>{fmtPrice(posEntry)}</Num>
                      </span>
                    }
                  />
                  <StatBox
                    label="حجم"
                    value={<Num>${fmt(posSize, 0)}</Num>}
                    hint={tpMode ? `خروج ${tpMode}` : undefined}
                  />
                  <StatBox
                    label="استاپ / تی‌پی"
                    value={
                      <span className="flex flex-col">
                        <span>
                          <Num className="text-red-400">
                            {posStopBps !== null
                              ? `${fmt(posStopBps, 1)} bps`
                              : posStopPx !== null
                                ? fmtPrice(posStopPx)
                                : "—"}
                          </Num>
                        </span>
                        <span>
                          <Num className="text-emerald-400">
                            {posTpBps !== null
                              ? `${fmt(posTpBps, 1)} bps`
                              : posTpPx !== null
                                ? fmtPrice(posTpPx)
                                : "—"}
                          </Num>
                        </span>
                      </span>
                    }
                  />
                  <StatBox
                    label="نگه‌داشت / MFE"
                    value={
                      <span className="flex items-center gap-1.5">
                        <Num className="text-zinc-200">{holdFa(holdS)}</Num>
                        <Num className="text-zinc-500">
                          {posMfe !== null ? `MFE ${fmt(posMfe, 1)}` : ""}
                        </Num>
                      </span>
                    }
                    hint={
                      <span className="flex flex-wrap items-center gap-1.5">
                        {tpMode ? (
                          <span className="text-zinc-400">{tpMode}</span>
                        ) : null}
                        {trailArmed ? (
                          <span className="rounded bg-amber-500/15 px-1.5 text-amber-400">
                            تریل مسلح
                          </span>
                        ) : null}
                        {confirmN !== null ? (
                          <span className="text-zinc-500">
                            تأیید {fmt(confirmN, 0)}
                          </span>
                        ) : null}
                      </span>
                    }
                  />
                </div>
              ) : (
                <p className="text-xs leading-5 text-zinc-500">
                  پوزیشنی باز نیست.
                </p>
              )}
            </div>

            {/* چرا معامله نمی‌کند؟ */}
            {showWhyNot ? (
              <div className="rounded-lg border border-zinc-700/70 bg-zinc-950/80 p-3">
                <h4 className="flex items-center gap-1.5 text-[11px] font-bold text-zinc-300">
                  <ScanSearch className="size-3.5 text-amber-400" aria-hidden="true" />
                  چرا معامله نمی‌کند؟
                </h4>
                <p className="mt-1 text-[11px] leading-5 text-zinc-500">
                  موتور زنده است ولی گیت‌ها سیگنال‌ها را رد می‌کنند — ایستادن کنار
                  شفاف است، نه سیاه‌چاله:
                </p>
                {gates.length > 0 ? (
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">
                    {gates.map((g) => (
                      <Chip
                        key={g.k}
                        title={`${gateReasonFa(g.k)}: ${fmt(g.n, 0)} رد`}
                        className="border-zinc-600/70"
                      >
                        <span>{gateReasonFa(g.k)}</span>
                        <Num className="font-bold text-amber-400">
                          {fmt(g.n, 0)}
                        </Num>
                      </Chip>
                    ))}
                    <span className="text-[11px] text-zinc-500">
                      جمعاً{" "}
                      <Num className="text-zinc-300">{fmt(totalGates, 0)}</Num>{" "}
                      رد در ۴۰۰ تصمیم اخیر
                    </span>
                  </div>
                ) : (
                  <p className="mt-2 text-[11px] leading-5 text-zinc-500">
                    هنوز ردی ثبت نشده — موتور در حال اسکن بازار است.
                  </p>
                )}
              </div>
            ) : null}

            {/* کالیبراسیون */}
            {cal ? (
              <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
                <h4 className="flex items-center gap-1.5 text-[11px] font-bold text-zinc-400">
                  <Gauge className="size-3.5" aria-hidden="true" />
                  کالیبراسیون
                </h4>
                <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-zinc-500">
                  <span>
                    نسبت{" "}
                    <Num className="text-zinc-200">{fmt(calRatio, 2)}</Num>
                  </span>
                  <span>
                    n=<Num className="text-zinc-200">{fmt(calN, 0)}</Num>
                  </span>
                  {calState ? (
                    <Badge
                      variant="outline"
                      className="font-mono text-[10px] text-zinc-300"
                    >
                      {calState}
                    </Badge>
                  ) : null}
                  {pWin !== null ? (
                    <span>
                      p_win{" "}
                      <Num className="text-zinc-200">{fmt(pWin * 100, 1)}%</Num>
                    </span>
                  ) : null}
                  {brStop !== null ? (
                    <span>
                      بریک‌ایون استاپ{" "}
                      <Num className="text-zinc-200">{fmt(brStop, 1)} bps</Num>
                    </span>
                  ) : null}
                  {brTp !== null ? (
                    <span>
                      تی‌پی{" "}
                      <Num className="text-zinc-200">{fmt(brTp, 1)} bps</Num>
                    </span>
                  ) : null}
                </div>
                {calRatio !== null ? (
                  <Progress
                    value={Math.max(0, Math.min(100, calRatio * 100))}
                    className="mt-2 h-1.5 bg-zinc-800 [&>div]:bg-emerald-500"
                    aria-label="نسبت کالیبراسیون"
                  />
                ) : null}
              </div>
            ) : null}

            {/* v1.7.0: اُراکل EV + قفل نوسان */}
            {hasOraclePanel ? (
              <div
                className={cn(
                  "rounded-lg border p-3",
                  lockoutActive
                    ? "border-red-900/70 bg-red-950/20"
                    : "border-zinc-800 bg-zinc-950/60",
                )}
              >
                <h4 className="flex items-center gap-1.5 text-[11px] font-bold text-zinc-400">
                  <Scale className="size-3.5" aria-hidden="true" />
                  اُراکل شانس (v1.7.0) — مدل در برابر واقعیت
                </h4>
                {lockoutActive ? (
                  <p className="mt-1 flex items-center gap-1.5 text-[11px] font-bold leading-5 text-red-400">
                    <OctagonAlert className="size-3.5 shrink-0" aria-hidden="true" />
                    قفل نوسان فعال — نویز افق، استاپ را فراتر از سقف می‌خواهد؛
                    معامله تا عادی‌شدن نوار متوقف است.
                  </p>
                ) : null}
                {oN > 0 && oRealized !== null && oModel !== null ? (
                  <>
                    <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-zinc-500">
                      <span>
                        نرخ برد واقعی{" "}
                        <Num
                          className={cn(
                            "font-bold",
                            oRealized < oModel * 0.6
                              ? "text-red-400"
                              : "text-emerald-400",
                          )}
                        >
                          {fmt(oRealized * 100, 1)}%
                        </Num>
                      </span>
                      <span>
                        شانس مدل{" "}
                        <Num className="text-zinc-200">
                          {fmt(oModel * 100, 1)}%
                        </Num>
                      </span>
                      <span>
                        نمونه‌ها{" "}
                        <Num className="text-zinc-200">{fmt(oN, 0)}</Num>
                      </span>
                    </div>
                    <p className="mt-1 text-[10px] leading-4 text-zinc-600">
                      {oRealized < oModel * 0.6
                        ? "اُراکل: مدل خوش‌بین‌تر از واقعیت است — گیت EV شانس‌ها را صادقانه اصلاح می‌کند و ورودها را متوقف می‌سازد."
                        : "اُراکل: شانس مدل با واقعیت هم‌خوان است — معامله با شانس‌های اصلاح‌شده ادامه دارد."}
                    </p>
                  </>
                ) : (
                  <p className="mt-1 text-[11px] leading-5 text-zinc-500">
                    حلقهٔ اُراکل هنوز گرم نشده — پس از اولین خروج‌های استاپ/تی‌پی
                    شانس واقعی محاسبه می‌شود.
                  </p>
                )}
                {oSideEv ? (
                  <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-zinc-500">
                    {Object.entries(oSideEv).map(([side, v]) => {
                      const ev = asNum(v);
                      if (ev === null) return null;
                      return (
                        <span key={side}>
                          {side === "1" ? "EV لانگ" : "EV شورت"}{" "}
                          <Num
                            className={cn(
                              "font-bold",
                              pnlTone(ev * 1000),
                            )}
                          >
                            {fmt(ev, 1)} bps
                          </Num>
                        </span>
                      );
                    })}
                  </div>
                ) : null}
              </div>
            ) : null}

            {/* v1.5.0: فیدبک براکت + وضعیت ضرر (کنترلر زنده) */}
            {hasLossState ? (
              <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
                <h4 className="flex items-center gap-1.5 text-[11px] font-bold text-zinc-400">
                  <Gauge className="size-3.5" aria-hidden="true" />
                  فیدبک براکت و وضعیت ضرر
                </h4>
                <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-zinc-500">
                  {floorMult !== null ? (
                    <span>
                      ضریب کف استاپ {" "}
                      <Num
                        className={
                          floorMult > 1.001
                            ? "font-bold text-amber-400"
                            : "text-zinc-200"
                        }
                      >
                        ×{fmt(floorMult, 2)}
                      </Num>
                    </span>
                  ) : null}
                  {pStopTrail !== null ? (
                    <span>
                      نرخ استاپ اخیر{" "}
                      <Num
                        className={
                          pStopTrail > 0.55
                            ? "font-bold text-red-400"
                            : "text-zinc-200"
                        }
                      >
                        {fmt(pStopTrail * 100, 1)}%
                      </Num>
                      {bfN ? (
                        <span className="text-zinc-600"> (n={fmt(bfN, 0)})</span>
                      ) : null}
                    </span>
                  ) : null}
                  {consecStops !== null && consecStops > 0 ? (
                    <span>
                      استاپ‌های متوالی{" "}
                      <Num className="font-bold text-red-400">
                        {fmt(consecStops, 0)}
                      </Num>
                    </span>
                  ) : null}
                  {sizeMult !== null && sizeMult < 0.999 ? (
                    <span>
                      سایز ضد‌مارتینگل{" "}
                      <Num className="font-bold text-amber-400">
                        ×{fmt(sizeMult, 2)}
                      </Num>
                    </span>
                  ) : null}
                  {cooldownLeftS !== null ? (
                    <span>
                      کولداون ضرر{" "}
                      <Num className="text-zinc-200">
                        {fmt(cooldownLeftS, 0)}s
                      </Num>
                    </span>
                  ) : null}
                </div>
                {floorMult !== null && floorMult > 1.001 ? (
                  <p className="mt-1 text-[10px] leading-4 text-zinc-600">
                    کنترلر فیدبک کف استاپ را پس داده است: نرخ استاپ بالا بود و
                    براکت عریان‌تر شد (نویز، نه سیگنال، استاپ‌ها را می‌زد).
                  </p>
                ) : null}
              </div>
            ) : null}

            <Separator className="bg-zinc-800/70" />

            {/* جریان تصمیم‌ها */}
            <div>
              <h4 className="mb-1.5 text-[11px] font-bold text-zinc-400">
                آخرین تصمیم‌ها
              </h4>
              <DecisionsStream decisions={st?.decisions_last ?? []} />
            </div>

            {/* جدول معاملات */}
            <div>
              <h4 className="mb-1.5 text-[11px] font-bold text-zinc-400">
                معاملات بسته‌شده (۱۲ اخیر)
              </h4>
              <TradesTable trades={trades} />
            </div>

            {/* پنل ضعف‌یابی */}
            {entry?.weakness ? <WeaknessPanel w={entry.weakness} /> : null}
          </CardContent>
        ) : (
          <CardContent className="flex flex-1 flex-col px-4 py-0">
            <p className="text-xs leading-6 text-zinc-500">
              هنوز فایل وضعیت این موتور دریافت نشده است — به‌محض راه‌اندازی
              فرایند، داده همین‌جا ظاهر می‌شود.
            </p>
          </CardContent>
        )}
      </section>
    </Card>
  );
}
