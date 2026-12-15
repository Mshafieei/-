'use client';

// Recent signals of the selected symbol — newest first, group-filterable.
// Filter state lives in this component, so it survives re-polls
// (the panel is never remounted while its tab stays active).

import { useMemo, useState } from 'react';
import type { Signal } from '@/lib/types';
import { fmtClock, fmtFull } from '@/lib/format';
import { SIGNAL_GROUPS, topicFa } from '@/lib/labels';
import { summarizeSignal } from '@/lib/signals';
import { Card, Chip, EmptyState } from '@/components/ui';

export default function SignalsList({ signals, fmtP }: { signals: Signal[]; fmtP: (v: unknown) => string }) {
  const [group, setGroup] = useState<string>('all');
  const active = SIGNAL_GROUPS.find((g) => g.key === group) ?? SIGNAL_GROUPS[0];

  const sorted = useMemo(() => {
    const arr = [...signals];
    arr.sort((a, b) => (b.seq ?? b.ts ?? 0) - (a.seq ?? a.ts ?? 0));
    return arr;
  }, [signals]);

  const rows = useMemo(() => sorted.filter((sg) => active.match(sg.topic ?? '')), [sorted, active]);

  return (
    <Card
      title="سیگنال‌های اخیر"
      sub={`${rows.length} رویداد · جدیدترین در بالا · زمان‌ها به تهران`}
      right={
        <div className="flex max-w-full flex-wrap justify-end gap-1" role="group" aria-label="فیلتر موضوع">
          {SIGNAL_GROUPS.map((g) => (
            <button
              key={g.key}
              type="button"
              onClick={() => setGroup(g.key)}
              aria-pressed={g.key === group}
              className={`rounded-md px-2 py-1 text-[10px] font-bold transition-colors ${
                g.key === group ? 'bg-teal/15 text-teal' : 'text-faint hover:bg-sunken hover:text-muted'
              }`}
            >
              {g.label}
            </button>
          ))}
        </div>
      }
    >
      {rows.length ? (
        <ul className="max-h-96 divide-y divide-edge/60 overflow-y-auto scroll-thin" role="list">
          {rows.map((sg) => {
            const sum = summarizeSignal(sg, fmtP);
            return (
              <li key={`${sg.seq ?? 's'}-${sg.ts ?? 't'}-${sg.topic ?? ''}`} className="flex items-start gap-2.5 py-2">
                <time className="w-16 shrink-0 pt-0.5 text-[10px] tabular-nums text-faint" title={fmtFull(sg.ts)} dir="ltr">
                  {fmtClock(sg.ts)}
                </time>
                <Chip tone={sum.tone} className="shrink-0">
                  {topicFa(sg.topic)}
                </Chip>
                <span className="min-w-0 flex-1 text-[11px] leading-5 text-muted">{sum.text}</span>
                <span className="hidden shrink-0 pt-0.5 text-[9px] tabular-nums text-faint sm:inline" dir="ltr" title="شماره توالی">
                  #{sg.seq ?? '—'}
                </span>
              </li>
            );
          })}
        </ul>
      ) : (
        <EmptyState>{signals.length ? 'در این دسته سیگنالی نیست' : 'سیگنالی ثبت نشده'}</EmptyState>
      )}
    </Card>
  );
}
