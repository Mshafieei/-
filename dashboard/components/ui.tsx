'use client';

import React from 'react';

export type Tone = 'teal' | 'up' | 'down' | 'warn' | 'muted' | 'violet';

const CHIP_CLS: Record<Tone, string> = {
  teal: 'border-teal/40 bg-teal/10 text-teal',
  up: 'border-up/40 bg-up/10 text-up',
  down: 'border-down/45 bg-down/12 text-down',
  warn: 'border-warn/40 bg-warn/10 text-warn',
  violet: 'border-violet/40 bg-violet/12 text-violet',
  muted: 'border-edge bg-sunken text-muted',
};

const DOT_CLS: Record<Tone, string> = {
  teal: 'bg-teal',
  up: 'bg-up',
  down: 'bg-down',
  warn: 'bg-warn',
  violet: 'bg-violet',
  muted: 'bg-faint',
};

export function Chip({
  tone = 'muted',
  className = '',
  dir,
  title,
  children,
}: {
  tone?: Tone;
  className?: string;
  dir?: 'ltr' | 'rtl';
  title?: string;
  children?: React.ReactNode;
}) {
  return (
    <span
      dir={dir}
      title={title}
      className={`inline-flex max-w-full items-center gap-1 truncate rounded-md border px-1.5 py-0.5 text-[10px] font-medium leading-4 ${CHIP_CLS[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

export function Dot({ tone = 'muted' }: { tone?: Tone }) {
  return <span aria-hidden className={`inline-block h-1.5 w-1.5 shrink-0 rounded-full ${DOT_CLS[tone]}`} />;
}

export function Card({
  title,
  sub,
  right,
  className = '',
  bodyClass = '',
  children,
}: {
  title?: React.ReactNode;
  sub?: React.ReactNode;
  right?: React.ReactNode;
  className?: string;
  bodyClass?: string;
  children: React.ReactNode;
}) {
  const hasHeader = title !== undefined || sub !== undefined || right !== undefined;
  return (
    <section className={`glass rounded-2xl ${className}`}>
      {hasHeader ? (
        <header className="flex items-start justify-between gap-3 border-b border-white/[0.06] px-3.5 py-2.5">
          <div className="min-w-0">
            {title ? <h2 className="truncate text-xs font-black tracking-wide text-ink">{title}</h2> : null}
            {sub ? <p className="mt-0.5 text-[10px] leading-4 text-faint">{sub}</p> : null}
          </div>
          {right ? <div className="shrink-0 pt-0.5">{right}</div> : null}
        </header>
      ) : null}
      <div className={`px-3.5 py-3 ${bodyClass}`}>{children}</div>
    </section>
  );
}

export function EmptyState({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return (
    <div
      className={`flex min-h-24 items-center justify-center rounded-xl border border-dashed border-edge/80 bg-sunken/40 px-4 py-6 text-center text-xs leading-6 text-faint ${className}`}
    >
      {children}
    </div>
  );
}

/**
 * Horizontal 0..max gauge with threshold markers.
 * RTL: the fill grows from the right (inline start); markers are positioned from the right.
 */
export function Gauge({
  value,
  min = 0,
  max = 1,
  tone = 'teal',
  marks = [],
  className = '',
}: {
  value: number;
  min?: number;
  max?: number;
  tone?: Tone;
  marks?: { at: number; tone?: Tone }[];
  className?: string;
}) {
  const FILL: Record<Tone, string> = {
    teal: 'bg-gradient-to-l from-teal/80 to-teal',
    up: 'bg-gradient-to-l from-up/80 to-up',
    down: 'bg-gradient-to-l from-down/80 to-down',
    warn: 'bg-gradient-to-l from-warn/80 to-warn',
    violet: 'bg-gradient-to-l from-violet/80 to-violet',
    muted: 'bg-faint',
  };
  const MARK: Record<Tone, string> = { teal: 'bg-teal', up: 'bg-up', down: 'bg-down', warn: 'bg-warn', violet: 'bg-violet', muted: 'bg-edge' };
  const v = Number.isFinite(value) ? Math.min(max, Math.max(min, value)) : min;
  const span = max - min;
  const pct = span > 0 ? ((v - min) / span) * 100 : 0;
  return (
    <div className={`relative h-1.5 w-full overflow-hidden rounded-full bg-sunken ring-1 ring-white/[0.04] ${className}`}>
      <div
        className={`h-full rounded-full transition-[width] duration-500 ease-out ${FILL[tone]}`}
        style={{ width: `${Math.max(pct, v > min ? 2 : 0)}%` }}
      />
      {marks.map((m, i) => {
        const p = span > 0 ? ((m.at - min) / span) * 100 : 0;
        return <span key={i} aria-hidden className={`absolute -top-1 bottom-[-4px] w-px ${MARK[m.tone ?? 'warn']}`} style={{ right: `${p}%` }} />;
      })}
    </div>
  );
}
