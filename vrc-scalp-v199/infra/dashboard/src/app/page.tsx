"use client";

/* ------------------------------------------------------------------ *
 * VRC-SCALP v1.9.9 — داشبورد زندهٔ پیپرترید (چهار موتور، Bybit)
 * فقط فرانت‌اند: هر ۳ ثانیه /api/engine/state را می‌خواند و
 * ضعف‌ها را شفاف نشان می‌دهد — چرا معامله می‌کند/نمی‌کند و پول
 * کجا نشتی می‌کند (کارمزد در برابر ناخالص).
 * v1.9.0: دفترچهٔ حقیقت + گرمای نوار در بوت + نردبان اسکرچ + وتوی میزبان.
 * v1.9.1: کالبدشکافی ششم — دروازهٔ خستگی دریف + گیت چاپ + اوراکل صادق (ضرر نرم +
 * سقف کهنگی + بلاک EV سمت) + MFE واقعی + بازخورد نرخ TP.
 * v1.9.6: همیشه‌فعال — واتچ‌داگ مستقل (mini-services/engine-watchdog) + پاک‌سازی pyc
 * v1.9.9: بازسازی پس از پاک‌شدن realdata — چهار گیت شکارِ ضعف (اسکرچ زودهنگام +
 *         کوچ‌دان پس از خروج + نرم‌گیت ساعت ۲۱-۲۳ UTC + نصف‌سایز لانگ‌ها) +
 *         واتچ‌داگ v2 ضد-restore (خود-ترمیمی هاست/استیت + میرر /tmp + git).
 * در همهٔ مسیرهای spawn + guardian با پنجرهٔ ۹۰ثانیه‌ای و چک /proc (alive_proc).
 * ------------------------------------------------------------------ */

import { useCallback, useEffect, useState } from "react";
import {
  CalendarCheck,
  Receipt,
  RefreshCw,
  TrendingDown,
  TrendingUp,
  WifiOff,
  Zap,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EngineCard } from "@/components/dashboard/engine-card";
import { Num, PulseDot } from "@/components/dashboard/bits";
import {
  asNum,
  fmt,
  hhmmss,
  money,
  moneySigned,
  parseTs,
  pnlTone,
  toFaDigits,
  type ApiResponse,
  type EngineEntry,
} from "@/components/dashboard/lib";
import { cn } from "@/lib/utils";

/* چهار موتور مورد انتظار — به همین ترتیب نمایش */
const EXPECTED: ReadonlyArray<{ profile: string; symbol: string }> = [
  { profile: "honest", symbol: "BTCUSDT" },
  { profile: "honest", symbol: "SOLUSDT" },
  { profile: "honest", symbol: "DOGEUSDT" },
  { profile: "exectest", symbol: "BTCUSDT" },
];

const POLL_MS = 3000;

export default function Home() {
  const [data, setData] = useState<ApiResponse | null>(null);
  const [connErr, setConnErr] = useState(false);
  const [lastOk, setLastOk] = useState<number | null>(null);
  const [nowMs, setNowMs] = useState<number | null>(null);
  const [clock, setClock] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);

  /* ساعت UTC و «الانِ» سمت کلاینت — فقط بعد از مونت، تا هیدرشن ناسازگار نشود */
  useEffect(() => {
    const tick = () => {
      const now = Date.now();
      setClock(hhmmss(now));
      setNowMs(now);
    };
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, []);

  /* خودترمیمی (v1.8.0): هر بازدید از داشبورد موتورهای مرده را زنده می‌کند —
     یک پینگ fire-and-forget به /api/engine/ensure هنگام مونت و هر ۶۰ ثانیه
     (اگر همه زنده باشند ensure کاری نمی‌کند؛ سندباکس پروسه‌ها را می‌کشد،
     بازدیدکننده نجات‌دهنده است) */
  useEffect(() => {
    const heal = () => {
      void fetch("/api/engine/ensure", { cache: "no-store" }).catch(() => {});
    };
    heal();
    const id = setInterval(heal, 60_000);
    return () => clearInterval(id);
  }, []);

  /* نظرسنجی هر ۳ ثانیه با AbortController + پاک‌سازی */
  useEffect(() => {
    let stopped = false;
    let ctrl: AbortController | null = null;
    const tick = async () => {
      ctrl = new AbortController();
      try {
        const res = await fetch("/api/engine/state", {
          cache: "no-store",
          signal: ctrl.signal,
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const json = (await res.json()) as ApiResponse;
        if (!stopped) {
          setData(json);
          setConnErr(false);
          setLastOk(Date.now());
        }
      } catch {
        if (!stopped) setConnErr(true);
      }
    };
    void tick();
    const id = setInterval(tick, POLL_MS);
    return () => {
      stopped = true;
      clearInterval(id);
      ctrl?.abort();
    };
  }, [nonce]);

  const retry = useCallback(() => setNonce((n) => n + 1), []);

  /* ---------------- خلاصه‌محاسبات (کاملاً دفاعی) ---------------- */
  const engines: EngineEntry[] = Array.isArray(data?.engines)
    ? (data?.engines as EngineEntry[])
    : [];
  const findEngine = (p: string, s: string): EngineEntry | null =>
    engines.find((e) => e?.profile === p && e?.symbol === s) ?? null;
  const cards = EXPECTED.map((x) => ({ ...x, entry: findEngine(x.profile, x.symbol) }));
  const aliveCount = engines.filter((e) => e?.alive).length;

  /* مجموع حساب‌های صادقانه در برابر شروع هرکدام */
  let honestN = 0;
  let honestStart = 0;
  let honestBooked = 0;
  for (const c of cards.filter((c) => c.profile === "honest")) {
    const st = c.entry?.state;
    if (!st) continue;
    honestN++;
    honestStart += asNum(st.start_equity) ?? 10000;
    honestBooked +=
      asNum(st.paper?.booked_equity) ?? asNum(st.start_equity) ?? 10000;
  }
  const honestPnl = honestN > 0 ? honestBooked - honestStart : null;

  /* معاملات امروز (UTC) — از آرایهٔ تریدهای هر موتور */
  const todayKey = nowMs !== null ? new Date(nowMs).toISOString().slice(0, 10) : null;
  let todayCount = 0;
  if (todayKey !== null) {
    for (const e of engines) {
      for (const t of Array.isArray(e?.trades) ? e.trades : []) {
        const ms = parseTs(t?.exit_ts);
        if (ms !== null && new Date(ms).toISOString().slice(0, 10) === todayKey)
          todayCount++;
      }
    }
  }

  /* کارمزد کل + بهترین/ضعیف‌ترین موتور */
  const feesTotal = engines.reduce(
    (s, e) => s + (asNum(e?.state?.paper?.fees_paid) ?? 0),
    0,
  );
  const deltas = engines
    .filter((e) => e?.state)
    .map((e) => {
      const st = e.state!;
      const start = asNum(st.start_equity) ?? 10000;
      const booked = asNum(st.paper?.booked_equity) ?? start;
      return {
        label: String(e?.symbol ?? "?"),
        delta: booked - start,
      };
    });
  const best =
    deltas.length > 0
      ? deltas.reduce((a, b) => (b.delta > a.delta ? b : a))
      : null;
  const worst =
    deltas.length > 0
      ? deltas.reduce((a, b) => (b.delta < a.delta ? b : a))
      : null;

  const firstLoading = data === null && !connErr;
  const fatalErr = data === null && connErr;

  /* ---------------- رندر ---------------- */
  return (
    <div className="flex min-h-screen flex-col bg-zinc-950 text-zinc-100">
      {/* سرصفحهٔ چسبان */}
      <header className="sticky top-0 z-40 border-b border-zinc-800/80 bg-zinc-950/95 backdrop-blur">
        <div className="mx-auto flex w-full max-w-7xl flex-wrap items-center gap-x-4 gap-y-1.5 px-3 py-2.5 sm:px-4">
          <h1 className="flex items-center gap-2 text-sm font-bold sm:text-base">
            <Zap className="size-4 text-amber-400" aria-hidden="true" />
            موتور اسکالپ زنده — VRC-SCALP v1.9.9
          </h1>
          <span
            role="status"
            aria-live="polite"
            aria-label="وضعیت اتصال زنده"
            className={cn(
              "flex items-center gap-1.5 text-[11px]",
              connErr ? "text-amber-400" : "text-emerald-400",
            )}
          >
            <PulseDot
              className={connErr ? "bg-amber-400" : "bg-emerald-400"}
            />
            {connErr ? "در حال اتصال مجدد…" : "در حال به‌روزرسانی زنده"}
          </span>
          <span className="text-[11px] text-zinc-400">
            موتورهای زنده:{" "}
            <Num className="font-bold text-zinc-200">
              {toFaDigits(aliveCount)}/{toFaDigits(EXPECTED.length)}
            </Num>
          </span>
          {honestPnl !== null ? (
            <span className="text-[11px] text-zinc-400">
              حساب‌های صادقانه ({toFaDigits(honestN)}):{" "}
              <Num className={cn("font-bold", pnlTone(honestPnl))}>
                {moneySigned(honestPnl)}
              </Num>{" "}
              از{" "}
              <Num className="text-zinc-300">{money(honestStart, 0)}</Num>
            </span>
          ) : (
            <span className="text-[11px] text-zinc-500">
              حساب‌های صادقانه: در انتظار داده
            </span>
          )}
          <span className="ms-auto flex items-center gap-3 text-[11px] text-zinc-500">
            <span>
              آخرین داده:{" "}
              <Num className="text-zinc-300">
                {lastOk !== null ? hhmmss(lastOk) : "—"}
              </Num>
            </span>
            <Num className="text-zinc-400">
              {clock !== null ? `${clock} UTC` : "--:--:-- UTC"}
            </Num>
          </span>
        </div>
      </header>

      {/* بدنهٔ اصلی */}
      <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-4 px-3 py-4 sm:px-4">
        {/* نوار اتصال قطع — آخرین داده معتبر می‌ماند */}
        {connErr && data !== null ? (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-400"
          >
            <WifiOff className="size-4 shrink-0" aria-hidden="true" />
            اتصال قطع شد — در حال اتصال مجدد خودکار؛ آخرین دادهٔ دریافت‌شده
            نمایش داده می‌شود.
          </div>
        ) : null}

        {/* حالت خطای کامل (هیچ داده‌ای نیست) */}
        {fatalErr ? (
          <Card className="border-red-900/60 bg-red-950/20 py-6">
            <CardContent className="flex flex-col items-center gap-3 px-6 text-center">
              <WifiOff className="size-8 text-red-400" aria-hidden="true" />
              <p className="text-sm font-bold text-red-400">
                اتصال به موتور برقرار نشد
              </p>
              <p className="text-xs leading-5 text-zinc-400">
                هر {toFaDigits(POLL_MS / 1000)} ثانیه به‌طور خودکار دوباره
                تلاش می‌شود.
              </p>
              <Button
                variant="outline"
                size="sm"
                onClick={retry}
                className="gap-1.5 border-zinc-700 bg-zinc-900 text-zinc-200 hover:bg-zinc-800"
              >
                <RefreshCw className="size-3.5" aria-hidden="true" />
                تلاش مجدد
              </Button>
            </CardContent>
          </Card>
        ) : null}

        {/* اسکلت اولین بار */}
        {firstLoading ? (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-16 w-full bg-zinc-800/70" />
              ))}
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton
                  key={i}
                  className="h-96 w-full bg-zinc-900/70"
                />
              ))}
            </div>
          </>
        ) : null}

        {/* نوار خلاصه */}
        {data !== null ? (
          <div
            role="status"
            aria-label="خلاصهٔ کلی موتورها"
            className="grid grid-cols-2 gap-3 lg:grid-cols-4"
          >
            <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3">
              <div className="flex items-center gap-1.5 text-[11px] text-zinc-400">
                <CalendarCheck className="size-3.5" aria-hidden="true" />
                معاملات امروز (UTC)
              </div>
              <div className="mt-1 font-mono text-lg font-bold tabular-nums">
                {todayKey !== null ? fmt(todayCount, 0) : "—"}
              </div>
            </div>
            <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3">
              <div className="flex items-center gap-1.5 text-[11px] text-zinc-400">
                <Receipt className="size-3.5" aria-hidden="true" />
                کارمزد کل (نشتی هزینه)
              </div>
              <div className="mt-1 font-mono text-lg font-bold tabular-nums text-amber-400">
                {money(feesTotal)}
              </div>
            </div>
            <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3">
              <div className="flex items-center gap-1.5 text-[11px] text-zinc-400">
                <TrendingUp className="size-3.5" aria-hidden="true" />
                بهترین موتور
              </div>
              <div className="mt-1 font-mono text-lg font-bold tabular-nums">
                {best ? (
                  <span className="flex flex-wrap items-baseline gap-1.5">
                    <span className="text-xs text-zinc-400">{best.label}</span>
                    <Num className="text-emerald-400">
                      {moneySigned(best.delta)}
                    </Num>
                  </span>
                ) : (
                  "—"
                )}
              </div>
            </div>
            <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3">
              <div className="flex items-center gap-1.5 text-[11px] text-zinc-400">
                <TrendingDown className="size-3.5" aria-hidden="true" />
                ضعیف‌ترین موتور
              </div>
              <div className="mt-1 font-mono text-lg font-bold tabular-nums">
                {worst ? (
                  <span className="flex flex-wrap items-baseline gap-1.5">
                    <span className="text-xs text-zinc-400">{worst.label}</span>
                    <Num className="text-red-400">
                      {moneySigned(worst.delta)}
                    </Num>
                  </span>
                ) : (
                  "—"
                )}
              </div>
            </div>
          </div>
        ) : null}

        {/* شبکهٔ کارت موتورها */}
        {data !== null ? (
          <div className="grid gap-4 lg:grid-cols-2">
            {cards.map((c) => (
              <EngineCard
                key={`${c.profile}_${c.symbol}`}
                profile={c.profile}
                symbol={c.symbol}
                entry={c.entry}
                nowMs={nowMs ?? Date.now()}
              />
            ))}
          </div>
        ) : null}

        {data !== null && engines.length === 0 ? (
          <Card className="border-zinc-800 bg-zinc-900/40 py-6">
            <CardContent className="px-6">
              <p className="text-xs leading-6 text-zinc-400">
                پاسخ موتور خالی است — فرایندها هنوز بالا نیامده‌اند. به‌محض
                نوشته‌شدن فایل وضعیت، کارت‌ها همین‌جا ظاهر می‌شوند.
              </p>
            </CardContent>
          </Card>
        ) : null}

        {data !== null ? (
          <p className="text-[11px] leading-5 text-zinc-600">
            {toFaDigits(engines.length)} موتور از سرویس state دریافت شد
            {data?.ts ? (
              <>
                {" — مُهر سرویس: "}
                <Num>{data.ts}</Num>
              </>
            ) : null}
            .
          </p>
        ) : null}
      </main>

      {/* پاصفحهٔ چسبان پایین */}
      <footer className="mt-auto sticky bottom-0 z-30 border-t border-zinc-800/80 bg-zinc-950/95 pb-[env(safe-area-inset-bottom)] backdrop-blur">
        <div className="mx-auto flex w-full max-w-7xl flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2 text-[11px] leading-5 text-zinc-500 sm:px-4">
          <Badge
            variant="outline"
            className="border-amber-800/70 text-[10px] text-amber-400"
          >
            معاملات کاغذی — بدون سفارش واقعی
          </Badge>
          <span>داده: REST عمومی Bybit</span>
          <span>نسخه 1.9.9 — واتچ‌داگ v2 ضد-restore + چهار گیت شکار ضعف + پاک‌سازی pyc</span>
          <span className="text-zinc-400">
            راهنما: TP میکر = خروج غیرفعال ارزان‌تر
          </span>
        </div>
      </footer>
    </div>
  );
}
