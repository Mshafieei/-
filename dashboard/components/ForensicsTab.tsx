'use client';

// Forensics tab («کالبدشکافی»):
// coroner ledger bar chart, certificates, immune alerts + heartbeat ages,
// maestro halt/patch events and per-symbol feed health.

import { useMemo } from 'react';
import type { Certificate, EnneadState, Heartbeat } from '@/lib/types';
import { isNum } from '@/lib/types';
import { fmtClock, fmtDec, fmtFull, fmtInt, fmtPrice, fmtSigned, pnlCls } from '@/lib/format';
import { COD_SYNDROME, codDesc, codFa, codUniverse, exitFa, haltFa, topicFa } from '@/lib/labels';
import { summarizeSignal } from '@/lib/signals';
import { Card, Chip, EmptyState } from '@/components/ui';

/** One coroner-ledger row: code + label + description, bar, fleet count.
 *  Zero counts render subdued (dim, no bar); engine syndromes (190..192)
 *  get their own bar color — they have no trade corpse. */
function LedgerRow({ code, n, max }: { code: number; n: number; max: number }) {
  const syn = COD_SYNDROME.has(code);
  const dead = n <= 0;
  const bar =
    code === 104 || code === 199
      ? 'bg-down/70'
      : syn
        ? code === 192
          ? 'bg-up/60'
          : 'bg-violet/60'
        : 'bg-warn/60';
  const desc = codDesc(code);
  return (
    <div className={`flex items-center gap-2.5 ${dead ? 'opacity-40 saturate-50' : ''}`}>
      <span
        className="w-44 shrink-0 text-[10px] leading-3.5 text-muted"
        title={`${codFa(code)}${desc ? ` — ${desc}` : ''}${syn ? ' · سیندرمِ موتور (بدون لاشه‌ی معامله)' : ''}`}
      >
        <b className={dead ? 'text-faint' : syn ? 'text-violet' : 'text-down'} dir="ltr">
          {code}
        </b>{' '}
        <span className={dead ? 'text-faint' : ''}>{codFa(code)}</span>
        {desc ? <span className="mt-0.5 block truncate text-[9px] text-faint">{desc}</span> : null}
      </span>
      <div className="h-3 flex-1 overflow-hidden rounded-md bg-sunken">
        <div
          className={`h-full rounded-md ${bar}`}
          style={{ width: dead ? '0%' : `${Math.max(2, (n / max) * 100)}%` }}
        />
      </div>
      <span
        className={`w-10 text-end text-xs font-black tabular-nums ${dead ? 'text-faint' : 'text-ink'}`}
        dir="ltr"
      >
        ×{fmtInt(n)}
      </span>
    </div>
  );
}

export default function ForensicsTab({ state }: { state: EnneadState }) {
  const entries = useMemo(() => Object.entries(state.per_symbol ?? {}), [state]);
  const bots = state.bots ?? [];
  const botFa = (id: string) => bots.find((b) => b.id === id)?.fa ?? id;

  /* ---- coroner ledger bar chart (full v5.3 code table; zeros subdued) ---- */
  const ledger = useMemo(() => {
    // Full universe: the known code table UNION every cod_XXX key actually
    // present in the data — codes the engine adds later render without a
    // dashboard redeploy (labeled via the codFa fallback).
    const codes = codUniverse(entries.map(([, s]) => s?.ledger));
    const rows = codes.map((code) => ({
      code,
      n: entries.reduce((acc, [, s]) => acc + (s?.ledger?.[`cod_${code}`] ?? 0), 0),
    }));
    const max = Math.max(1, ...rows.map((x) => x.n));
    const total = rows.reduce((acc, x) => acc + x.n, 0);
    return { rows, max, total };
  }, [entries]);

  /* ---- v5.2/v5.3 honesty: fleet breath vetoes + fovea calibration ---- */
  const honesty = useMemo(() => {
    let vetoes = 0;
    let seen = false;
    const cal: { sym: string; ratio: number | null; n: number | null; shadow: number | null }[] = [];
    for (const [sym, s] of entries) {
      const bm = s?.bot_metrics;
      if (!bm) continue;
      seen = true;
      const v = bm.breath?.breath_vetoes;
      if (isNum(v)) vetoes += v;
      const fv = bm.fovea ?? {};
      cal.push({
        sym,
        ratio: isNum(fv.vrc_cal_ratio) ? fv.vrc_cal_ratio : null,
        n: isNum(fv.vrc_cal_n) ? fv.vrc_cal_n : null,
        shadow: isNum(fv.shadow_published) ? fv.shadow_published : null,
      });
    }
    return { vetoes, seen, cal };
  }, [entries]);

  /* ---- certificates (worst PnL first) ---- */
  const certs = useMemo(() => {
    const out: { sym: string; c: Certificate }[] = [];
    for (const [sym, s] of entries) for (const c of s?.certificates ?? []) out.push({ sym, c });
    out.sort((a, b) => (a.c.pnl ?? 0) - (b.c.pnl ?? 0));
    return out;
  }, [entries]);

  /* ---- immune: alerts + heartbeat ages ---- */
  const alerts = useMemo(
    () => entries.flatMap(([sym, s]) => Object.entries(s?.health?.alerts ?? {}).map(([p, c]) => ({ sym, p, c: c ?? 0 }))),
    [entries]
  );
  const hearts = useMemo(() => {
    const out: { sym: string; bot: string; hb: Heartbeat }[] = [];
    for (const [sym, s] of entries)
      for (const [bot, hb] of Object.entries(s?.health?.heartbeat_ages ?? {})) out.push({ sym, bot, hb });
    out.sort((a, b) => (b.hb?.age_bars ?? 0) - (a.hb?.age_bars ?? 0));
    return out;
  }, [entries]);

  /* ---- maestro: current halts + halt/resume/patch events ---- */
  const haltedNow = useMemo(
    () => entries.flatMap(([sym, s]) => (s?.halted ? [{ sym, halted: s.halted }] : [])),
    [entries]
  );
  const maestroEvents = useMemo(() => {
    const out: { sym: string; seq: number; ts: number; topic: string; text: string }[] = [];
    for (const [sym, s] of entries)
      for (const sg of s?.signals ?? [])
        if ((sg.topic ?? '').startsWith('maestro.'))
          out.push({
            sym,
            seq: sg.seq ?? 0,
            ts: sg.ts ?? 0,
            topic: sg.topic ?? '',
            text: summarizeSignal(sg, (v) => fmtPrice(v)).text,
          });
    out.sort((a, b) => b.seq - a.seq);
    return out;
  }, [entries]);

  const th = 'px-2 py-2 text-start font-medium';
  const td = 'px-2 py-2 whitespace-nowrap';

  return (
    <div className="grid gap-3 xl:grid-cols-2">
      {/* coroner ledger */}
      <Card
        title="دفترِ نشتی‌ها — پزشکِ قانونی"
        sub={`مجموع گواهی‌های مرگ در تمام نمادها · ${fmtInt(ledger.total)} گواهی · کدهای 190–192 سیندرمِ موتورند، نه لاشه‌ی معامله`}
      >
        {entries.length ? (
          <div className="space-y-2.5">
            {ledger.rows.map(({ code, n }) => (
              <LedgerRow key={code} code={code} n={n} max={ledger.max} />
            ))}
          </div>
        ) : (
          <EmptyState>گواهی صادر نشده</EmptyState>
        )}
      </Card>

      {/* certificates */}
      <Card title="گواهی‌های اخیر" sub={`${certs.length} گواهی · مرتب بر اساس زیان (بدترین در بالا)`}>
        {certs.length ? (
          <div className="max-h-80 overflow-auto scroll-thin">
            <table className="w-full min-w-[640px] text-xs">
              <thead className="sticky top-0 bg-panel">
                <tr className="border-b border-edge text-[10px] text-faint">
                  <th className={th}>نماد</th>
                  <th className={th}>پوزیشن</th>
                  <th className={th}>COD اصلی</th>
                  <th className={th}>سایر COD</th>
                  <th className={th}>دلیل</th>
                  <th className={th}>سود/زیان</th>
                  <th className={th}>R</th>
                  <th className={th}>کندل</th>
                </tr>
              </thead>
              <tbody>
                {certs.map(({ sym, c }, i) => (
                  <tr
                    key={`${sym}-${c.position_id ?? i}`}
                    className="border-b border-edge/50 transition-colors last:border-0 hover:bg-sunken/40"
                  >
                    <td className={`${td} font-bold`} dir="ltr">
                      {sym}
                    </td>
                    <td className={`${td} font-mono text-[10px] text-muted`} dir="ltr">
                      {c.position_id ?? '—'}
                    </td>
                    <td className={td}>
                      <Chip tone="down">
                        <span dir="ltr">{c.primary ?? '—'}</span> {codFa(c.primary ?? -1)}
                      </Chip>
                    </td>
                    <td className={`${td} tabular-nums text-muted`} dir="ltr">
                      {c.secondary?.length ? c.secondary.join(' +') : '—'}
                    </td>
                    <td className={`${td} text-muted`}>{exitFa(c.exit_reason)}</td>
                    <td className={`${td} font-black tabular-nums ${pnlCls(c.pnl)}`} dir="ltr">
                      {fmtSigned(c.pnl)}
                    </td>
                    <td className={`${td} tabular-nums ${pnlCls(c.pnl_r)}`} dir="ltr">
                      {fmtDec(c.pnl_r, 2)}
                    </td>
                    <td className={`${td} tabular-nums text-muted`} dir="ltr">
                      {fmtInt(c.bars_held)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState>گواهی صادر نشده</EmptyState>
        )}
      </Card>

      {/* immune: alerts + heartbeats */}
      <Card title="ایمنی — هشدارها و ضربان" sub="گشت‌ها، پاتوژن‌ها و کهنگی ضربان هر بات">
        <div className="mb-3 flex flex-wrap gap-1.5">
          {alerts.length ? (
            alerts.map((a) => (
              <Chip key={`${a.sym}-${a.p}`} tone="down">
                {a.sym} · {a.p} ×{fmtInt(a.c)}
              </Chip>
            ))
          ) : (
            <Chip tone="up">هشداری ثبت نشده</Chip>
          )}
        </div>
        {hearts.length ? (
          <div className="max-h-64 overflow-auto scroll-thin">
            <table className="w-full min-w-[480px] text-xs">
              <thead className="sticky top-0 bg-panel">
                <tr className="border-b border-edge text-[10px] text-faint">
                  <th className={th}>نماد</th>
                  <th className={th}>ربات</th>
                  <th className={th}>عمر (کندل)</th>
                  <th className={th}>وضعیت</th>
                </tr>
              </thead>
              <tbody>
                {hearts.map(({ sym, bot, hb }) => {
                  const ok = hb?.status === 'ok';
                  return (
                    <tr
                      key={`${sym}-${bot}`}
                      className="border-b border-edge/50 transition-colors last:border-0 hover:bg-sunken/40"
                      title={fmtFull(hb?.ts)}
                    >
                      <td className={`${td} font-bold`} dir="ltr">
                        {sym}
                      </td>
                      <td className={`${td} text-muted`}>{botFa(bot)}</td>
                      <td className={`${td} tabular-nums ${ok ? 'text-muted' : 'text-warn'}`} dir="ltr">
                        {fmtInt(hb?.age_bars)}
                      </td>
                      <td className={td}>
                        <Chip tone={ok ? 'up' : 'warn'}>{ok ? 'سالم' : (hb?.status ?? '—')}</Chip>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState>داده‌ی ضربان نیست</EmptyState>
        )}
      </Card>

      {/* maestro */}
      <Card title="ماسترو — سیاست نشست" sub="هالت‌های فعال و رویدادهای زنده‌پچ">
        <div className="mb-3 flex flex-wrap gap-1.5">
          {haltedNow.length ? (
            haltedNow.map(({ sym, halted }) => (
              <Chip key={sym} tone="down">
                {sym} · هالت: {haltFa(halted?.reason)}
              </Chip>
            ))
          ) : (
            <Chip tone="up">هالت فعال نیست</Chip>
          )}
        </div>
        {maestroEvents.length ? (
          <ul className="max-h-56 divide-y divide-edge/60 overflow-y-auto scroll-thin" role="list">
            {maestroEvents.map((ev) => (
              <li key={`${ev.sym}-${ev.seq}`} className="flex items-start gap-2.5 py-2">
                <time className="w-16 shrink-0 pt-0.5 text-[10px] tabular-nums text-faint" title={fmtFull(ev.ts)} dir="ltr">
                  {fmtClock(ev.ts)}
                </time>
                <Chip tone="warn" className="shrink-0">
                  {topicFa(ev.topic)}
                </Chip>
                <span className="min-w-0 flex-1 text-[11px] leading-5 text-muted">
                  <b className="text-ink" dir="ltr">{ev.sym}</b> · {ev.text}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState>رویدادی ثبت نشده</EmptyState>
        )}
      </Card>

      {/* v5.2/v5.3 honesty strip: fleet breath vetoes + fovea calibration */}
      <Card
        className="xl:col-span-2"
        title="صداقتِ v5.2/v5.3 — وتوی نفس و کالیبراسیون فووِیا"
        sub="جمع وتوهای باتِ نفس در کل ناوگان + نسبت کالیبراسیونِ VRC هر نماد (bot_metrics؛ نسبت زیر 0.26 یعنی کالیبراسیونِ مرده — CoD-191)"
      >
        {!honesty.seen ? (
          <EmptyState>متریکِ بات در state غایب است — موتور هنوز با v5.2/v5.3 ری‌استارت نشده</EmptyState>
        ) : (
          <div className="flex flex-wrap items-center gap-2.5">
            <div
              className="flex shrink-0 items-center gap-2 rounded-lg border border-warn/30 bg-warn/5 px-3 py-1.5"
              title="دفعاتی که باتِ نفس براکتِ پیشنهادی را وتو کرده — جمع همه‌ی نمادها (bot_metrics.breath.breath_vetoes)"
            >
              <span className="text-xl font-black leading-none tabular-nums text-warn" dir="ltr">
                ×{fmtInt(honesty.vetoes)}
              </span>
              <span className="text-[10px] leading-4 text-muted">
                وتویِ نفس
                <br />
                (کل ناوگان)
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {honesty.cal.map((c) => {
                const tone: 'teal' | 'warn' | 'down' | 'muted' =
                  c.ratio === null ? 'muted' : c.ratio >= 1 ? 'teal' : c.ratio >= 0.26 ? 'warn' : 'down';
                return (
                  <Chip
                    key={c.sym}
                    tone={tone}
                    title={`vrc_cal_ratio (بریده‌نشده) و تعداد نمونه‌های حلقه‌ی کالیبراسیون${
                      c.shadow !== null ? ` · تشخیص‌های سایه‌ای منتشرشده: ${fmtInt(c.shadow)}` : ''
                    }`}
                  >
                    <span dir="ltr" className="font-bold">
                      {c.sym}
                    </span>
                    <span>کالیبراسیون</span>
                    <b dir="ltr" className="tabular-nums">
                      {c.ratio === null ? '—' : fmtDec(c.ratio, 2)}
                    </b>
                    {c.n === null ? null : (
                      <span dir="ltr" className="text-faint">
                        · {fmtInt(c.n)} نمونه
                      </span>
                    )}
                    {c.shadow === null ? null : (
                      <span dir="ltr" className="text-faint">
                        · سایه ×{fmtInt(c.shadow)}
                      </span>
                    )}
                  </Chip>
                );
              })}
            </div>
          </div>
        )}
      </Card>

      {/* feed health */}
      <Card className="xl:col-span-2" title="سلامت فید" sub="وضعیت دریافت کندل به تفکیک نماد">
        <div className="overflow-x-auto scroll-thin">
          <table className="w-full min-w-[820px] text-xs">
            <thead>
              <tr className="border-b border-edge text-[10px] text-faint">
                <th className={th}>نماد</th>
                <th className={th}>منبع</th>
                <th className={th}>کندل‌ها</th>
                <th className={th}>گرم‌کردن</th>
                <th className={th}>گپ</th>
                <th className={th}>خطا</th>
                <th className={th}>خطای متوالی</th>
                <th className={th}>وضعیت</th>
                <th className={th}>آخرین دریافت موفق</th>
              </tr>
            </thead>
            <tbody>
              {entries.map(([sym, s]) => {
                const f = s?.feed;
                const consec = f?.consecutive_errors ?? 0;
                return (
                  <tr
                    key={sym}
                    className="border-b border-edge/50 transition-colors last:border-0 hover:bg-sunken/40"
                    title={f?.error ?? undefined}
                  >
                    <td className={`${td} font-bold`} dir="ltr">
                      {sym}
                    </td>
                    <td className={`${td} text-muted`} dir="ltr">
                      {f?.source ?? '—'}
                    </td>
                    <td className={`${td} tabular-nums text-muted`} dir="ltr">
                      {fmtInt(f?.bars_yielded)}
                    </td>
                    <td className={`${td} tabular-nums text-muted`} dir="ltr">
                      {fmtInt(f?.warmup_bars)}
                    </td>
                    <td className={`${td} tabular-nums ${(f?.gaps ?? 0) > 0 ? 'text-warn' : 'text-muted'}`} dir="ltr">
                      {fmtInt(f?.gaps)}
                    </td>
                    <td className={`${td} tabular-nums ${(f?.fetch_errors ?? 0) > 0 ? 'text-warn' : 'text-muted'}`} dir="ltr">
                      {fmtInt(f?.fetch_errors)}
                    </td>
                    <td className={td}>
                      {consec > 0 ? (
                        <Chip tone="down" dir="ltr">
                          ×{fmtInt(consec)}
                        </Chip>
                      ) : (
                        <span className="text-faint" dir="ltr">
                          0
                        </span>
                      )}
                    </td>
                    <td className={td}>
                      <Chip tone={f?.stopped ? 'warn' : 'up'}>{f?.stopped ? 'متوقف' : 'فعال'}</Chip>
                    </td>
                    <td className={`${td} tabular-nums text-faint`} title={fmtFull(f?.last_fetch_ok_ts)} dir="ltr">
                      {fmtClock(f?.last_fetch_ok_ts)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
