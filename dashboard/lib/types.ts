// TypeScript types for the ENNEAD live state.json — the FROZEN data contract.
// Every field is optional/nullable on purpose: the dashboard must survive
// missing keys, null values and empty arrays at any point in time.

export type Side = 'long' | 'short';

export interface BotRoster {
  id: string;
  fa: string;
  en: string;
  role?: string;
  principle?: string;
}

export interface Aggregate {
  initial_equity?: number | null;
  equity?: number | null;
  pnl?: number | null;
  pnl_pct?: number | null;
  open_positions?: number | null;
  /** v4.2 (E5): cumulative CLOSED trades across sessions. */
  trades?: number | null;
  /** v4.2 (E5): closed trades of the CURRENT session only. */
  trades_session?: number | null;
  wins?: number | null;
  losses?: number | null;
  win_rate?: number | null;
  fees_total?: number | null;
  symbols_alive?: number | null;
  symbols_total?: number | null;
  immune_alerts?: number | null;
  last_bar_age_secs?: number | null;
}

/** [ts_ms, open, high, low, close, volume, taker_buy, trades] */
export type Candle = number[];

export interface Brackets {
  ts?: number | null;
  idx?: number | null;
  position_id?: string | null;
  side?: Side | null;
  entry?: number | null;
  sl?: number | null;
  tp?: number | null;
  sl_pct?: number | null;
  tp_pct?: number | null;
  forced?: boolean | null;
  migrations?: number | null;
  entry_idx?: number | null;
  bars_held?: number | null;
}

export interface Position {
  side?: Side | null;
  qty?: number | null;
  entry_price?: number | null;
  entry_ref?: number | null;
  mark?: number | null;
  uPnL?: number | null;
  uPnL_r?: number | null;
  brackets?: Brackets | null;
  opened_ts?: number | null;
}

export interface Fovea {
  idx?: number | null;
  ready?: boolean | null;
  focus?: number | null;
  coherence?: number | null;
  clarity?: number | null;
  side?: number | null;
  focus_prev?: number | null;
  events?: { long?: number; short?: number } | null;
  pending?: string[] | null;
  streams?: Record<string, number> | null;
  leans?: Record<string, number> | null;
  debug?: Record<string, number> | null;
  config?: { focus_threshold?: number; cooldown_bars?: number; ttl_bars?: number } | null;
}

export interface RefractorySide {
  refractory_until_ok?: boolean | null;
  fire_idx?: number | null;
}

export interface Desire {
  long?: number | null;
  short?: number | null;
  ammunition?: { long?: string[]; short?: string[] } | null;
  refractory?: { long?: RefractorySide | null; short?: RefractorySide | null } | null;
  config?: { theta_hi?: number; theta_lo?: number; refractory_bars?: number } | null;
}

export interface Echo {
  armed?: boolean | null;
  position_id?: string | null;
  side?: Side | null;
  entry_idx?: number | null;
  bars_held?: number | null;
  thesis?: Record<string, number> | null;
  last_streams?: Record<string, number> | null;
  stale_bars?: number | null;
  support_now?: number | null;
  proposed?: boolean | null;
  proposed_reason?: string | null;
  total_below?: number | null;
  consecutive_below?: number | null;
  config?: { exit_support?: number; [k: string]: unknown } | null;
}

export interface Certificate {
  position_id?: string | null;
  primary?: number | null;
  secondary?: number[] | null;
  codes?: number[] | null;
  pnl?: number | null;
  pnl_r?: number | null;
  exit_reason?: string | null;
  bars_held?: number | null;
}

export interface Heartbeat {
  idx?: number | null;
  age_bars?: number | null;
  status?: string | null;
  ts?: number | null;
}

export interface Health {
  patrols?: number | null;
  alerts?: Record<string, number> | null;
  inoculation_log?: unknown[] | null;
  heartbeat_ages?: Record<string, Heartbeat> | null;
}

export interface Signal {
  seq?: number | null;
  ts?: number | null;
  topic?: string | null;
  body?: Record<string, unknown> | null;
}

export interface Trade {
  id?: string | null;
  side?: Side | null;
  entry_idx?: number | null;
  entry_price?: number | null;
  qty?: number | null;
  opened_ts?: number | null;
  risk_amount?: number | null;
  brackets?: Record<string, number> | null;
  exit_idx?: number | null;
  exit_price?: number | null;
  fees?: number | null;
  slippage_cost?: number | null;
  pnl?: number | null;
  pnl_r?: number | null;
  exit_reason?: string | null;
  exit_detail?: { bars_held?: number; [k: string]: unknown } | null;
  cod?: number[] | null;
  closed_ts?: number | null;
}

export interface Scribe {
  journal_lines?: number | null;
  by_topic?: Record<string, number> | null;
  path?: string | null;
  session_stamp?: string | null;
}

export interface Feed {
  symbol?: string | null;
  interval?: string | null;
  source?: string | null;
  bars_yielded?: number | null;
  warmup_bars?: number | null;
  fetch_errors?: number | null;
  consecutive_errors?: number | null;
  gaps?: number | null;
  last_fetch_ok_ts?: number | null;
  last_candle_ts?: number | null;
  last_close?: number | null;
  stopped?: boolean | null;
  error?: string | null;
}

export interface Account {
  initial_equity?: number | null;
  equity?: number | null;
  session_pnl?: number | null;
  realized?: number | null;
  fees_total?: number | null;
  slippage_total?: number | null;
  open?: boolean | null;
  closed_count?: number | null;
  mark_equity?: number | null;
  drawdown_pct?: number | null;
}

export interface MaestroCadence {
  enabled?: boolean | null;
  actual_per_h?: number | null;
  target_per_h?: number | null;
  theta_hi?: number | null;
  theta_floor?: number | null;
  theta_cap?: number | null;
  reviews?: number | null;
  adjustments?: number | null;
}

/** v4.0 — the Assayer's value lens (information payback). */
export interface AssayerLens {
  idx?: number | null;
  value_multiplier?: number | null;
  long_mult?: number | null;
  short_mult?: number | null;
  info_payback_bps?: number | null;
  focus_slope_bps?: number | null;
  long_payback_bps?: number | null;
  short_payback_bps?: number | null;
  unanimity_net_bps?: number | null;
  mixed_net_bps?: number | null;
  trade_payback_r?: number | null;
  cost_bps?: number | null;
  samples?: number | null;
  matured_total?: number | null;
  verdict?: string | null;
  /** v4.2 (E2): a fasting-deadlock-breaking probe window is live. */
  probe?: boolean | null;
  /** v4.2 (E2): probes spent this session (out of the budget). */
  probes_used?: number | null;
  ts?: number | null;
  [k: string]: unknown;
}

/** v5.1+ (STATE_SCHEMA v2): per-bot live metrics bag (bot_metrics.<bot>).
 *  Values are numbers, nested learner dicts or null — always read through
 *  a number guard (isNum); the engine may not expose every key yet. */
export type BotMetricBag = Record<string, unknown>;

export interface BotMetrics {
  fovea?: BotMetricBag | null;
  breath?: BotMetricBag | null;
  [k: string]: BotMetricBag | null | undefined;
}

export interface SymbolState {
  symbol?: string | null;
  alive?: boolean | null;
  error?: string | null;
  started_ts?: number | null;
  bars?: number | null;
  last_bar_ts?: number | null;
  last_close?: number | null;
  candles?: Candle[] | null;
  account?: Account | null;
  position?: Position | null;
  gate?: { state?: string | null; position_id?: string | null } | null;
  halted?: Record<string, unknown> | null;
  maestro?: MaestroCadence | null;
  fovea?: Fovea | null;
  assayer?: AssayerLens | null;
  desire?: Desire | null;
  echo?: Echo | null;
  ledger?: Record<string, number> | null;
  certificates?: Certificate[] | null;
  health?: Health | null;
  signals?: Signal[] | null;
  trades?: Trade[] | null;
  scribe?: Scribe | null;
  bot_metrics?: BotMetrics | null;
  bus_counts?: Record<string, number> | null;
  feed?: Feed | null;
  session_dir?: string | null;
}

export interface EnneadState {
  ts?: number | null;
  mode?: string | null;
  pid?: number | null;
  started_ts?: number | null;
  uptime_secs?: number | null;
  interval?: string | null;
  symbols?: string[] | null;
  engine_status?: string | null;
  bots?: BotRoster[] | null;
  aggregate?: Aggregate | null;
  per_symbol?: Record<string, SymbolState> | null;
}

// ---- tiny runtime guards -------------------------------------------------

export function isNum(v: unknown): v is number {
  return typeof v === 'number' && Number.isFinite(v);
}
