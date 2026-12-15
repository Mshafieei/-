/* ------------------------------------------------------------------ *
 * VRC-SCALP v1.4.0 — داشبورد زنده: تایپ‌ها، قالب‌بندی و برچسب‌های فارسی
 * هر فیلدی از موتور ممکن است غایب باشد — همه‌جا دفاعی می‌خوانیم.
 * ------------------------------------------------------------------ */

export interface CalInfo {
  cal_ratio?: number | null;
  cal_n?: number | null;
  p_stop?: number | null;
  p_win?: number | null;
  br_stop_bps?: number | null;
  br_tp_bps?: number | null;
  state?: string | null;
  [k: string]: unknown;
}

export interface EnginePos {
  side?: number | null;
  entry_price?: number | null;
  size_usd?: number | null;
  stop_bps?: number | null;
  tp_bps?: number | null;
  mfe_bps?: number | null;
  trail_armed?: boolean | null;
  tp_mode?: string | null;
  hold_s?: number | null;
  entry_confirm_n?: number | null;
  [k: string]: unknown;
}

export interface PaperPos {
  side?: number | string | null;
  px?: number | null;
  size_usd?: number | null;
  entry_ts?: string | null;
  stop_px?: number | null;
  tp_px?: number | null;
  mode?: string | null;
  [k: string]: unknown;
}

export interface LastQuote {
  bid?: number | null;
  ask?: number | null;
  mid?: number | null;
  spread_bps?: number | null;
  [k: string]: unknown;
}

export interface Decision {
  ts?: string | null;
  action?: string | null;
  reason?: string | null;
  side?: number | null;
  price?: number | null;
  size_usd?: number | null;
  size?: number | null;
  entry_mode?: string | null;
  stop_bps?: number | null;
  tp_bps?: number | null;
  pnl_usd?: number | null;
  score?: number | null;
  e_move?: number | null;
  u?: number | null;
  lcb?: number | null;
  state?: string | null;
  [k: string]: unknown;
}

export interface LastDecision extends Decision {
  equity?: number | null;
}

export interface EngineStateJson {
  profile?: string | null;
  symbol?: string | null;
  venue?: string | null;
  start_equity?: number | null;
  ts_utc?: string | null;
  uptime_s?: number | null;
  version?: string | null;
  engine?: {
    equity?: number | null;
    halted?: boolean | null;
    halt_reason?: string | null;
    consecutive_losses?: number | null;
    position?: EnginePos | null;
    pending_entry?: boolean | null;
    trades_closed?: number | null;
    buffers?: Record<string, number> | null;
    calibration?: CalInfo | null;
    [k: string]: unknown;
  } | null;
  paper?: {
    equity?: number | null;
    booked_equity?: number | null;
    fees_paid?: number | null;
    position?: PaperPos | null;
    n_trades?: number | null;
    n_quotes?: number | null;
    n_tape_trades?: number | null;
    n_polls?: number | null;
    last_quote?: LastQuote | null;
    [k: string]: unknown;
  } | null;
  feed?: {
    last_quote_age_s?: number | null;
    ok?: boolean | null;
    [k: string]: unknown;
  } | null;
  gate_rejections_last400?: Record<string, number> | null;
  decisions_last?: Decision[] | null;
  last_decision?: LastDecision | null;
  [k: string]: unknown;
}

export interface TradeRow {
  exit_ts?: string | null;
  side?: number | string | null;
  entry_price?: number | string | null;
  exit_price?: number | string | null;
  size_usd?: number | string | null;
  gross_bps?: number | string | null;
  net_bps?: number | string | null;
  pnl_usd?: number | string | null;
  reason?: string | null;
  entry_ts?: string | null;
  entry_mode?: string | null;
  hold_s?: number | string | null;
  engine_pnl_usd?: number | string | null;
  [k: string]: unknown;
}

export interface WeaknessByReason {
  n?: number | null;
  net_usd?: number | null;
  gross_bps_avg?: number | null;
  med_hold_s?: number | null;
  [k: string]: unknown;
}

export interface WeaknessBucket {
  n?: number | null;
  net_usd?: number | null;
  [k: string]: unknown;
}

export interface WeaknessInfo {
  trades_total?: number | null;
  win_rate?: number | null;
  net_usd?: number | null;
  gross_usd?: number | null;
  fees_usd?: number | null;
  cost_drag_bps?: number | null;
  worst_streak?: number | null;
  by_reason?: Record<string, WeaknessByReason> | null;
  hold_buckets?: Record<string, WeaknessBucket> | null;
  [k: string]: unknown;
}

export interface EngineEntry {
  profile?: string | null;
  symbol?: string | null;
  alive?: boolean | null;
  state?: EngineStateJson | null;
  trades?: TradeRow[] | null;
  weakness?: WeaknessInfo | null;
  [k: string]: unknown;
}

export interface ApiResponse {
  ok?: boolean | null;
  ts?: string | null;
  engines?: EngineEntry[] | null;
  [k: string]: unknown;
}

/* ------------------------------------------------------------------ *
 * قالب‌بندی — مستقل از locale تا Mismatch هیدرشن نداشته باشیم
 * ------------------------------------------------------------------ */

/** تبدیل ایمن هرچیز به عدد؛ نامعتبر => null */
export const asNum = (n: unknown): number | null => {
  if (typeof n === "number") return Number.isFinite(n) ? n : null;
  if (typeof n === "string" && n.trim() !== "") {
    const x = Number(n);
    return Number.isFinite(x) ? x : null;
  }
  return null;
};

/** عدد با جداکننده هزارگان لاتین و منفی واقعی (−)؛ نامعتبر => — */
export const fmt = (n: unknown, d = 2): string => {
  const x = asNum(n);
  if (x === null) return "—";
  const [i, f] = Math.abs(x).toFixed(d).split(".");
  const gi = i.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return (x < 0 ? "−" : "") + gi + (f ? "." + f : "");
};

/** عدد علامت‌دار (+/−) */
export const fmtSigned = (n: unknown, d = 2): string => {
  const x = asNum(n);
  if (x === null) return "—";
  return (x > 0 ? "+" : x < 0 ? "−" : "") + fmt(Math.abs(x), d);
};

/** پول دلاری */
export const money = (n: unknown, d = 2): string => {
  const x = asNum(n);
  return x === null ? "—" : `$${fmt(x, d)}`;
};

/** پول علامت‌دار */
export const moneySigned = (n: unknown, d = 2): string => {
  const x = asNum(n);
  return x === null ? "—" : `${x >= 0 ? "+" : "−"}$${fmt(Math.abs(x), d)}`;
};

/** ارقام اعشار قیمت بر اساس بزرگی نماد (BTC=1 رقم، DOGE=4-6 رقم) */
export const priceDec = (p: number): number =>
  p >= 1000 ? 1 : p >= 10 ? 2 : p >= 1 ? 3 : p >= 0.01 ? 4 : 6;

export const fmtPrice = (n: unknown): string => {
  const x = asNum(n);
  return x === null ? "—" : fmt(x, priceDec(Math.abs(x)));
};

/** تبدیل ارقام لاتین به فارسی (فقط برای شمارنده‌های متنی) */
export const toFaDigits = (s: string | number): string =>
  String(s).replace(/\d/g, (dg) => "۰۱۲۳۴۵۶۷۸۹"[Number(dg)]);

/** پارس ایمن مهرزمانی مثل "2026-12-03 23:28:31.163000107+00:00" */
export const parseTs = (s: unknown): number | null => {
  if (typeof s !== "string" || s.trim() === "") return null;
  let t = s.trim().replace(" ", "T");
  t = t.replace(/(\.\d{3})\d+/, "$1"); // میکرو/نانوثانیه را به میلی‌ثانیه کوتاه کن
  const ms = Date.parse(t);
  return Number.isFinite(ms) ? ms : null;
};

/** HH:MM:SS از میلی‌ثانیه */
export const hhmmss = (ms: number): string =>
  new Date(ms).toISOString().slice(11, 19);

/** نمایش مدت نگه‌داشت پوزیشن */
export const holdFa = (s: unknown): string => {
  const x = asNum(s);
  if (x === null || x < 0) return "—";
  if (x < 10) return `${x.toFixed(1)}s`;
  if (x < 60) return `${Math.round(x)}s`;
  if (x < 3600) return `${Math.floor(x / 60)}m${Math.round(x % 60)}s`;
  return `${(x / 3600).toFixed(1)}h`;
};

/** آپ‌تایم فارسی */
export const uptimeFa = (s: unknown): string => {
  const x = asNum(s);
  if (x === null) return "—";
  if (x < 60) return `${Math.round(x)} ثانیه`;
  if (x < 3600) return `${Math.round(x / 60)} دقیقه`;
  if (x < 86400) return `${(x / 3600).toFixed(1)} ساعت`;
  return `${(x / 86400).toFixed(1)} روز`;
};

/** کلاس رنگ سود/زیان */
export const pnlTone = (n: unknown): string => {
  const x = asNum(n);
  if (x === null) return "text-zinc-400";
  return x > 0
    ? "text-emerald-400"
    : x < 0
      ? "text-red-400"
      : "text-zinc-400";
};

/* ------------------------------------------------------------------ *
 * برچسب‌های فارسی
 * ------------------------------------------------------------------ */

/** دلایل خروج (مطابق قرارداد تسک) */
export const EXIT_REASON_FA: Record<string, string> = {
  stop_loss: "استاپ‌ضرر",
  take_profit: "تیک‌پروفیت",
  edge_flip: "فلیپ سیگنال",
  utility_gone: "از‌بین‌رفتن مزیت",
  time_stop: "تایم‌استاپ",
  trail: "تریل",
  opportunity_expired: "انقضای فرصت",
  stale_feed_kill: "قطع دیتا",
  session_end: "پایان نشست",
  stale_host: "میزبان کند",
  stop: "استاپ",
  operator: "اپراتور",
  missed_move: "قیمت فرار کرد",
  queue_missed: "نرسیدن به نوبت",
  invalid_data: "دادهٔ نامعتبر",
  book_thinned: "نازک شدن سفارش‌ها",
};

/** دلایل رد شدن گیت‌ها (چرا معامله نمی‌کند) */
export const GATE_REASON_FA: Record<string, string> = {
  below_cost: "زیر هزینه",
  confirm_wait: "انتظار تأیید",
  confirm_reset: "ریست تأیید",
  spread_too_wide: "اسپرد زیاد",
  cooldown: "دورهٔ سرد",
  halted: "موتور متوقف",
  utility_below_margin: "مطلوبیت زیر حاشیه",
  volatility_filter: "فیلتر نوسان",
  time_filter: "فیلتر زمان",
  daily_dd: "حد ضرر روزانه",
  risk: "ریسک",
  size: "حجم",
  /* v1.7.0 */
  vol_lockout: "قفل نوسان (استاپ بیرون سقف)",
  vol_lockout_cooldown: "سردشدگی پس از قفل نوسان",
  ev_negative: "EV منفی (اُراکل شانس)",
  side_ev_negative: "EV سمت منفی (ترمز جانبی)",
  race_odds: "شانس مسابقه کم",
  barrier_geometry: "هندسهٔ مانع",
  edge_below_cost: "لبه زیر هزینه",
  z_below_min: "z زیر حد",
  thin_depth: "عمق کم",
  wide_spread: "اسپرد باز",
  bracket_below_cost: "براکت زیر هزینه",
};

/** اکشن‌های جریان تصمیم */
export const ACTION_FA: Record<string, string> = {
  place_entry: "ثبت ورود",
  fill_entry: "پُر شدن ورود",
  enter: "ورود",
  place_exit: "ثبت خروج",
  exit: "خروج",
  reject: "رد",
  no_trade: "بدون معامله",
  hold: "نگه‌داشتن",
  cancel_entry: "لغو ورود",
  cancel_exit: "لغو خروج",
};

/** سطل‌های نگه‌داشت */
export const HOLD_BUCKET_FA: Record<string, string> = {
  "<10s": "زیر ۱۰ ثانیه",
  "10-30s": "۱۰ تا ۳۰ ثانیه",
  "30-60s": "۳۰ تا ۶۰ ثانیه",
  ">60s": "بالای ۶۰ ثانیه",
};

export const HOLD_BUCKET_ORDER = ["<10s", "10-30s", "30-60s", ">60s"];

export const exitReasonFa = (r: unknown): string => {
  const k = typeof r === "string" ? r : "";
  return k === "" ? "—" : (EXIT_REASON_FA[k] ?? k);
};

export const gateReasonFa = (r: unknown): string => {
  const k = typeof r === "string" ? r : "";
  return k === "" ? "—" : (GATE_REASON_FA[k] ?? k);
};

export const anyReasonFa = (r: unknown): string => {
  const k = typeof r === "string" ? r : "";
  if (k === "") return "—";
  return EXIT_REASON_FA[k] ?? GATE_REASON_FA[k] ?? k;
};

export const actionFa = (a: unknown): string => {
  const k = typeof a === "string" ? a : "";
  return k === "" ? "—" : (ACTION_FA[k] ?? k);
};
