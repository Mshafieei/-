// Shared VRC types + Persian label maps for the VRC-SCALP engine panel.
//
// VRC-SCALP v1.9.9 is a separate paper-scalp stack (Bybit public REST):
// 4 engine processes (3× honest + 1× exectest), each with its own $10k paper
// account. State lives in realdata/state/{profile}_{symbol}.json (rewritten
// ~every 10s) plus *_weakness.json analytics and *_trades*.csv era files.
// The API route /api/vrc reads those; this module holds the types + fa maps.

// ---------- types (trimmed to what the panel renders) ----------

export interface VrcGateRejections {
  [reason: string]: number;
}

export interface VrcDecision {
  ts?: string;
  action?: string;
  reason?: string;
  side?: number;
  price?: number | null;
  size_usd?: number;
  stop_bps?: number;
  tp_bps?: number;
  pnl_usd?: number | null;
  equity?: number | null;
  detail?: string;
  score?: number;
}

export interface VrcRecentTrade {
  exit_ts: string;
  side: number;
  entry_price: number;
  exit_price: number;
  net_bps: number;
  pnl_usd: number;
  reason: string;
  hold_s: number | null;
  exit_mode: string | null;
  engine: string;
}

export interface VrcPosition {
  side: number;
  px: number;
  size_usd: number;
  entry_ts: string;
  stop_px: number;
  tp_px: number;
  mode: string;
  tp_mode: string;
}

export interface VrcRunner {
  size_mult?: number;
  any_size_mult?: number;
  consec_stops?: number;
  consec_any?: number;
  cooldown_until?: number;
  any_cooldown_until?: number;
  post_exit_until?: number;
  maker_exit?: { reason: string } | null;
}

export interface VrcWeakness {
  trades_total?: number;
  win_rate?: number;
  net_usd?: number;
  true_net_usd?: number;
  gross_usd?: number;
  fees_usd?: number;
  cost_drag_bps?: number;
  worst_streak?: number;
  by_reason?: { [reason: string]: { n: number; net_usd: number } };
  hold_buckets?: { [bucket: string]: { n: number; net_usd: number } };
}

export interface VrcEngine {
  id: string;
  profile: 'honest' | 'exectest' | string;
  symbol: string;
  alive: boolean;
  error?: string;
  ts?: string;
  uptime_s?: number;
  start_equity?: number;
  equity?: number;
  net?: number;
  feed_ok?: boolean;
  quote_age_s?: number;
  halted?: boolean;
  halt_reason?: string | null;
  consec_losses?: number;
  position?: VrcPosition | null;
  runner?: VrcRunner;
  calibration_ratio?: number | null;
  calibration_n?: number | null;
  vol_lockout_left_s?: number;
  standdown_left_s?: number;
  trades_closed?: number;
  gate_rejections?: VrcGateRejections;
  last_decision?: VrcDecision | null;
  recent_decisions?: VrcDecision[];
  recent_trades?: VrcRecentTrade[];
  weakness?: VrcWeakness;
}

export interface VrcAggregate {
  engines: number;
  alive: number;
  equity: number | null;
  start_equity: number | null;
  /** whole-book net (equity - start), all history */
  net: number | null;
  /** current-era net from the weakness analytics */
  era_net?: number | null;
  trades: number;
  wins: number;
  losses: number;
  win_rate: number | null;
  fees: number | null;
  open_positions: number;
  halted: number;
  weakness_missing?: number;
}

export interface VrcState {
  ok: boolean;
  ts: number;
  engines: VrcEngine[];
  aggregate: VrcAggregate;
}

// ---------- fa labels ----------

export const VRC_PROFILE_FA: Record<string, string> = {
  honest: 'صادق',
  exectest: 'آزمون-اجرا',
};
export function vrcProfileFa(p: string): string {
  return VRC_PROFILE_FA[p] ?? p;
}

/** Host + package veto reasons (why the engine is standing aside). */
export const VRC_REASON_FA: Record<string, string> = {
  confirm_wait: 'در انتظار تأیید دوم',
  confirm_reset: 'باطل‌شدن تأیید',
  edge_below_cost: 'لبه زیر هزینه',
  edge_below_min: 'لبه زیر حداقل',
  below_min_edge: 'لبه زیر حداقل',
  z_below_min: 'امتیاز z پایین',
  counter_drift: 'دریفت مخالف',
  vol_lockout: 'قفل ولاتیلیتی',
  cooldown: 'کول‌داون',
  standdown: 'استند-داون',
  halted: 'هالت ریسک',
  entry_gap: 'فاصلهٔ حداقلی ورود',
  min_entry_gap: 'فاصلهٔ حداقلی ورود',
  post_exit: 'کول‌داون پس از خروج',
  spread_wide: 'اسپرد باز',
  ic_block: 'بلوک IC',
  flow_extreme_ti5: 'جریان افراطی',
  tape_drift: 'دریفت تِیپ',
  flow_chop: 'چاپِ جریان',
  regime_honest: 'رژیم ناهم‌سو',
  cost_gate: 'گیت هزینه',
  min_ev: 'EV منفی',
  no_trade: 'بی‌معامله',
  idle: 'بی‌سیگنال',
  kill_switch: 'کیل-سوییچ',
  admission_veto: 'وتوی پذیرش',
  race: 'گیت مسابقه',
  barrier: 'گیت برخورد',
  participation: 'سقف مشارکت',
  depth: 'عمق ناکافی',
};
export function vrcReasonFa(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—';
  const k = String(v);
  return VRC_REASON_FA[k] ?? k;
}

/** VRC exit reasons (paper book + engine-side). */
export const VRC_EXIT_FA: Record<string, string> = {
  stop_loss: 'برخورد استاپ',
  tp: 'برخورد تارگت',
  trail: 'تریلینگ',
  edge_flip: 'فلیپ لبه',
  utility_gone: 'رفتن یوتیلیتی',
  opportunity_expired: 'انقضای فرصت',
  time_stop: 'توقف زمانی',
  thesis_dead: 'مرگ تز',
  early_scratch: 'اسکرچ زودهنگام',
  scratch_not_paying: 'اسکرچ بی‌پاسخ',
  signal_flip: 'فلیپ سیگنال',
  invalidation: 'باطل‌شدن تز',
  maestro_halt: 'هالت اجباری',
  force: 'خروج اجباری',
  exchange_stop: 'استاپ صرافی',
};
export function vrcExitFa(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—';
  const k = String(v);
  return VRC_EXIT_FA[k] ?? k;
}

export const VRC_MODE_FA: Record<string, string> = {
  maker: 'میکر',
  taker: 'تیکر',
};
export function vrcModeFa(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—';
  return VRC_MODE_FA[String(v)] ?? String(v);
}
