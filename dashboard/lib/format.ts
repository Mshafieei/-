// Formatting helpers — LATIN digits everywhere (en-US grouping),
// datetimes in Asia/Tehran via the fa-IR locale (Persian calendar, Latin digits).

const TZ = 'Asia/Tehran';
const FA_LATN = 'fa-IR-u-nu-latn'; // Persian locale + Latin numbering system

const clockFmt = new Intl.DateTimeFormat(FA_LATN, { timeZone: TZ, hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' });
const hmFmt = new Intl.DateTimeFormat(FA_LATN, { timeZone: TZ, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const dateFmt = new Intl.DateTimeFormat(FA_LATN, { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' });
const fullFmt = new Intl.DateTimeFormat(FA_LATN, {
  timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
});

const n = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

const loc = (v: number, min: number, max: number) => v.toLocaleString('en-US', { minimumFractionDigits: min, maximumFractionDigits: max });

/** Price precision by magnitude: >=1000 -> 1, >=10 -> 2, >=1 -> 3, else 5. */
export function pricePrecision(p: unknown): number {
  const v = n(p);
  if (v === null) return 2;
  const a = Math.abs(v);
  if (a >= 1000) return 1;
  if (a >= 10) return 2;
  if (a >= 1) return 3;
  return 5;
}

export function fmtPrice(v: unknown, prec?: number): string {
  const x = n(v);
  if (x === null) return '—';
  const d = prec ?? pricePrecision(x);
  return loc(x, d, d);
}

export function fmtMoney(v: unknown, digits = 2): string {
  const x = n(v);
  return x === null ? '—' : loc(x, digits, digits);
}

export function fmtQty(v: unknown): string {
  const x = n(v);
  return x === null ? '—' : x.toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 4 });
}

export function fmtInt(v: unknown): string {
  const x = n(v);
  return x === null ? '—' : Math.round(x).toLocaleString('en-US');
}

export function fmtDec(v: unknown, digits = 2): string {
  const x = n(v);
  return x === null ? '—' : loc(x, digits, digits);
}

/** ratio (0..1) -> "33.3%" */
export function fmtPctOf(v: unknown, digits = 1): string {
  const x = n(v);
  return x === null ? '—' : `${loc(x * 100, digits, digits)}%`;
}

/** value already expressed in percent -> "0.23%" */
export function fmtPctRaw(v: unknown, digits = 2): string {
  const x = n(v);
  return x === null ? '—' : `${loc(x, digits, digits)}%`;
}

export function fmtSigned(v: unknown, digits = 2): string {
  const x = n(v);
  if (x === null) return '—';
  const s = x > 0 ? '+' : x < 0 ? '-' : '';
  return s + loc(Math.abs(x), digits, digits);
}

export type Tone = 'up' | 'down' | 'flat';
export function toneOf(v: unknown): Tone {
  const x = n(v);
  if (x === null || x === 0) return 'flat';
  return x > 0 ? 'up' : 'down';
}
export function pnlCls(v: unknown): string {
  const t = toneOf(v);
  return t === 'up' ? 'text-up' : t === 'down' ? 'text-down' : 'text-muted';
}

export function fmtClock(ms: unknown): string {
  const x = n(ms);
  return x === null ? '—' : clockFmt.format(new Date(x));
}
export function fmtHM(ms: unknown): string {
  const x = n(ms);
  return x === null ? '—' : hmFmt.format(new Date(x));
}
export function fmtDate(ms: unknown): string {
  const x = n(ms);
  return x === null ? '—' : dateFmt.format(new Date(x));
}
export function fmtFull(ms: unknown): string {
  const x = n(ms);
  return x === null ? '—' : fullFmt.format(new Date(x));
}

/** HH:mm in Tehran for lightweight-charts tick marks (t = unix seconds). */
export const chartTickFormatter = (t: number): string => hmFmt.format(new Date(t * 1000));

/** Age of the last bar: "81s" / "3m 12s" / "1h 4m". */
export function fmtBarAge(secs: unknown): string {
  const x = n(secs);
  if (x === null) return '—';
  const s = Math.max(0, Math.round(x));
  if (s < 120) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${s % 60}s`;
  return `${Math.floor(m / 60)}h ${m % 60}m`;
}

/** "h:mm:ss" uptime. */
export function fmtUptime(secs: unknown): string {
  const x = n(secs);
  if (x === null) return '—';
  const s = Math.max(0, Math.floor(x));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const ss = s % 60;
  const pad = (v: number) => String(v).padStart(2, '0');
  return `${h}:${pad(m)}:${pad(ss)}`;
}
