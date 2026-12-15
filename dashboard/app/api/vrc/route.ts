// GET /api/vrc — live snapshot of the 4 VRC-SCALP paper engines.
//
// Single origin of truth: /home/z/my-project/realdata/state/
//   {base}.json           live snapshot, rewritten ~every 10s by each engine
//   {base}_weakness.json  live weakness analytics (true-cost)
//   {base}_trades*.csv    closed paper trades, append-mode era files
//
// Liveness rule (per OPS_RUNBOOK): state file mtime within 90s ⇒ alive.
// Read errors degrade per engine (alive:false) instead of failing the whole
// response; the client keeps the last good payload on { ok:false }.

import { readFile, stat, readdir, open } from 'node:fs/promises';
import { NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const STATE_DIR = '/home/z/my-project/realdata/state';
const BASES = ['honest_BTCUSDT', 'honest_SOLUSDT', 'honest_DOGEUSDT', 'exectest_BTCUSDT'] as const;
const ALIVE_MS = 90_000;
const RECENT_TRADES = 8;
const RECENT_DECISIONS = 6;

const NO_STORE = { 'Cache-Control': 'no-store' } as const;

async function readJson(file: string): Promise<Record<string, unknown> | null> {
  try {
    const raw = await readFile(file, 'utf8');
    const data: unknown = JSON.parse(raw);
    if (data && typeof data === 'object' && !Array.isArray(data)) return data as Record<string, unknown>;
    return null;
  } catch {
    return null;
  }
}

/**
 * Era-suffix rank: the ACTIVE ledger is the unsuffixed `{base}_trades.csv`
 * (rank 0); rotated eras rank by their numeric suffix. v2.1 (AUDIT-4d F1):
 * the old mtime-only pick showed an arbitrary frozen era as "freshest"
 * (exectest displayed the OLDEST era's 23 trades instead of the newest 13).
 */
function eraRank(n: string, base: string): number {
  if (n === `${base}_trades.csv`) return 0; // the ACTIVE ledger — always newest
  const m = n.match(/_trades(?:\.v\d+)?(?:_(\d+))?\.csv$/);
  if (!m) return 999;
  const suffix = Number(m[1] ?? 1);
  // v2.1b: HIGHER suffix = NEWER era, and the unsuffixed `.v150.csv` is the
  // OLDEST rotation. Invert (1000 - suffix) so the ascending sort prefers
  // active(0) > highest suffix > ... > bare .v150 (999).
  return 1000 - Math.min(suffix, 998);
}

async function newestTradesFile(base: string): Promise<string | null> {
  try {
    const names = (await readdir(STATE_DIR)).filter((n) => n.startsWith(`${base}_trades`) && n.endsWith('.csv'));
    if (!names.length) return null;
    const withMtime = await Promise.all(
      names.map(async (n) => {
        try {
          const st = await stat(`${STATE_DIR}/${n}`);
          return { n, mt: st.mtimeMs };
        } catch {
          return { n, mt: -1 };
        }
      }),
    );
    // v2.1: prefer the ACTIVE file, else the highest numeric era; mtime and
    // name only break ties (lexicographic `_9` > `_10` is also fixed).
    withMtime.sort((a, b) => eraRank(a.n, base) - eraRank(b.n, base) || b.mt - a.mt || b.n.localeCompare(a.n));
    return `${STATE_DIR}/${withMtime[0].n}`;
  } catch {
    return null;
  }
}

/**
 * Last N rows of the active/newest era CSV. v2.1 (AUDIT-4d F8): reads only
 * the last ~4KB (positional tail) instead of the whole file — the active
 * ledger grows unboundedly through a session. Tolerant of torn rows
 * (crash mid-append): a row with the wrong column count is dropped.
 */
async function tailTrades(base: string): Promise<Record<string, string>[]> {
  const file = await newestTradesFile(base);
  if (!file) return [];
  try {
    const st = await stat(file);
    const take = Math.min(st.size, 4096);
    const fh = await open(file, 'r');
    try {
      const buf = Buffer.alloc(take);
      await fh.read(buf, 0, take, st.size - take);
      const chunk = buf.toString('utf8');
      // header from line 1 of the file (read separately, tiny)
      const hbuf = Buffer.alloc(Math.min(st.size, 2048));
      await fh.read(hbuf, 0, hbuf.length, 0);
      const header = (hbuf.toString('utf8').split('\n')[0] ?? '').split(',').map((s) => s.trim());
      if (!header.length || !header[0]) return [];
      const lines = chunk.split('\n');
      // first line of the tail chunk may be partial — skip unless it starts at 0
      const rows: Record<string, string>[] = [];
      for (let i = lines.length - 1; i >= 0 && rows.length < RECENT_TRADES; i--) {
        const line = lines[i]?.trim();
        if (!line) continue;
        const cells = line.split(',');
        if (cells.length !== header.length) continue; // torn / partial row
        const rec: Record<string, string> = {};
        header.forEach((h, j) => {
          rec[h] = cells[j];
        });
        rows.push(rec);
      }
      return rows; // newest first
    } finally {
      await fh.close();
    }
  } catch {
    return [];
  }
}

const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

function engineFromState(
  base: string,
  alive: boolean,
  err: string | null,
  st: Record<string, unknown> | null,
  wk: Record<string, unknown> | null,
  trades: Record<string, string>[],
): Record<string, unknown> {
  const [profile, symbol] = base.split('_');
  if (!st) {
    return { id: base, profile, symbol, alive, error: err ?? 'state file unreadable' };
  }
  const paper = (st.paper ?? {}) as Record<string, unknown>;
  const engine = (st.engine ?? {}) as Record<string, unknown>;
  const runner = (st.runner ?? {}) as Record<string, unknown>;
  const feed = (st.feed ?? {}) as Record<string, unknown>;
  const pos = (paper.position ?? null) as Record<string, unknown> | null;
  const lastDec = (st.last_decision ?? null) as Record<string, unknown> | null;
  const decisions = Array.isArray(st.decisions_last)
    ? (st.decisions_last as Record<string, unknown>[]).slice(-RECENT_DECISIONS).reverse()
    : [];
  const calibration = (engine.calibration ?? {}) as Record<string, unknown>;
  const nowS = Date.now() / 1000;
  const cdUntil = num(runner.cooldown_until) ?? 0;
  const sdUntil = num(engine.standdown_until) ?? 0;
  const vlUntil = num(engine.vol_lockout_until) ?? 0;

  const equity = num(paper.equity);
  const startEquity = num(st.start_equity) ?? 10_000;
  const wkTrades = num(wk?.trades_total) ?? 0;
  const wkNet = num(wk?.true_net_usd) ?? num(wk?.net_usd);
  const wkWins = num(wk?.win_rate) !== null && wkTrades ? Math.round((num(wk?.win_rate) as number) * wkTrades) : null;

  return {
    id: base,
    profile,
    symbol,
    alive,
    error: err ?? undefined,
    ts: typeof st.ts_utc === 'string' ? st.ts_utc : undefined,
    uptime_s: num(st.uptime_s) ?? undefined,
    start_equity: startEquity,
    equity: equity ?? undefined,
    net: equity !== null ? +(equity - startEquity).toFixed(2) : wkNet ?? undefined,
    feed_ok: feed.ok === true,
    quote_age_s: num(feed.last_quote_age_s) ?? undefined,
    halted: engine.halted === true,
    halt_reason: (engine.halt_reason as string | null) ?? null,
    consec_losses: num(engine.consecutive_losses) ?? 0,
    position: pos
      ? {
          side: num(pos.side) ?? 0,
          px: num(pos.px) ?? 0,
          size_usd: num(pos.size_usd) ?? 0,
          entry_ts: String(pos.entry_ts ?? ''),
          stop_px: num(pos.stop_px) ?? null,
          tp_px: num(pos.tp_px) ?? null,
          mode: String(pos.mode ?? ''),
          tp_mode: String(pos.tp_mode ?? ''),
        }
      : null,
    runner: {
      size_mult: num(runner.size_mult) ?? undefined,
      any_size_mult: num(runner.any_size_mult) ?? undefined,
      consec_stops: num(runner.consec_stops) ?? 0,
      consec_any: num(runner.consec_any) ?? 0,
      cooldown_until: num(runner.cooldown_until) ?? 0,
      any_cooldown_until: num(runner.any_cooldown_until) ?? 0,
      post_exit_until: num(runner.post_exit_until) ?? 0,
      maker_exit: (runner.maker_exit as { reason?: string } | null) ?? null,
    },
    cooldown_left_s: cdUntil > nowS ? +(cdUntil - nowS).toFixed(0) : 0,
    standdown_left_s: sdUntil > nowS ? +(sdUntil - nowS).toFixed(0) : 0,
    vol_lockout_left_s: vlUntil > nowS ? +(vlUntil - nowS).toFixed(0) : 0,
    calibration_ratio: num(calibration.cal_ratio) ?? null,
    calibration_n: num(calibration.cal_n) ?? null,
    trades_closed: num(engine.trades_closed) ?? wkTrades,
    gate_rejections: (st.gate_rejections_last400 ?? {}) as Record<string, number>,
    last_decision: lastDec
      ? {
          action: String(lastDec.action ?? ''),
          reason: String(lastDec.reason ?? ''),
          side: num(lastDec.side) ?? 0,
          price: num(lastDec.price),
          equity: num(lastDec.equity),
        }
      : null,
    recent_decisions: decisions.map((d) => ({
      ts: String(d.ts ?? ''),
      action: String(d.action ?? ''),
      reason: String(d.reason ?? ''),
      side: num(d.side) ?? 0,
      score: num(d.score),
      detail: typeof d.detail === 'string' ? d.detail : undefined,
    })),
    recent_trades: trades.map((t) => ({
      exit_ts: t.exit_ts ?? '',
      side: Number(t.side) || 0,
      entry_price: Number(t.entry_price) || 0,
      exit_price: Number(t.exit_price) || 0,
      net_bps: Number(t.net_bps) || 0,
      pnl_usd: Number(t.pnl_usd) || 0,
      reason: t.reason ?? '',
      hold_s: t.hold_s ? Number(t.hold_s) : null,
      exit_mode: t.exit_mode ?? null,
    })),
    weakness: wk
      ? {
          trades_total: num(wk.trades_total) ?? 0,
          win_rate: num(wk.win_rate) ?? null,
          net_usd: num(wk.net_usd) ?? null,
          true_net_usd: num(wk.true_net_usd) ?? null,
          fees_usd: num(wk.fees_usd) ?? null,
          cost_drag_bps: num(wk.cost_drag_bps) ?? null,
          worst_streak: num(wk.worst_streak) ?? null,
        }
      : null,
    _wins: wkWins,
  };
}

export async function GET() {
  try {
    const now = Date.now();
    const engines: Record<string, unknown>[] = [];
    for (const base of BASES) {
      const statePath = `${STATE_DIR}/${base}.json`;
      let alive = false;
      let mtimeErr: string | null = null;
      try {
        const st = await stat(statePath);
        alive = now - st.mtimeMs < ALIVE_MS;
      } catch (e) {
        mtimeErr = e instanceof Error ? e.message : String(e);
      }
      const stateJson = mtimeErr ? null : await readJson(statePath);
      const wk = await readJson(`${STATE_DIR}/${base}_weakness.json`);
      const trades = await tailTrades(base);
      engines.push(engineFromState(base, alive && !mtimeErr && !!stateJson, mtimeErr, stateJson, wk, trades));
    }

  // v2.1 (AUDIT-4d F4/F5): the aggregate keeps the two scopes SEPARATE —
  // `net` is whole-book (equity - start), `trades/win_rate` are era-scoped
  // (weakness covers the current era only). No process-local trades_closed
  // fallback: when weakness is missing the engine contributes 0 trades
  // (flagged via weakness_missing) instead of conflating scopes.
  const eqs = engines.map((e) => (typeof e.equity === 'number' ? (e.equity as number) : null));
  const starts = engines.map((e) => (typeof e.start_equity === 'number' ? (e.start_equity as number) : null));
  const nets = engines.map((e) => (typeof e.net === 'number' ? (e.net as number) : null));
  interface Wk { win_rate?: number | null; trades_total?: number | null; true_net_usd?: number | null; fees_usd?: number | null }
  const wkOf = (e: Record<string, unknown>): Wk | null => (e.weakness ?? null) as Wk | null;
  const wkTrades = engines.reduce((a, e) => a + (Number(wkOf(e)?.trades_total ?? 0) || 0), 0);
  const wkNet = engines.reduce((a, e) => a + (Number(wkOf(e)?.true_net_usd ?? 0) || 0), 0);
  const wkFees = engines.reduce((a, e) => a + (Number(wkOf(e)?.fees_usd ?? 0) || 0), 0);
  const wrEngines = engines.filter((e) => {
    const w = wkOf(e);
    return w != null && w.win_rate != null && !!w.trades_total;
  });
  const wkWins = wrEngines.reduce(
    (a, e) => a + Math.round(
      (wkOf(e)?.win_rate as number) * (wkOf(e)?.trades_total as number)), 0);
  const anyEq = eqs.some((v) => v !== null);
  const anyStart = starts.some((v) => v !== null);
  const totalStart = anyStart ? starts.reduce<number>((a, v) => a + (v ?? 0), 0) : null;

    const aggregate = {
      engines: BASES.length,
      alive: engines.filter((e) => e.alive === true).length,
      equity: anyEq ? eqs.reduce<number>((a, v) => a + (v ?? 0), 0) : null,
      start_equity: totalStart,
      net: nets.every((v) => v !== null) ? nets.reduce<number>((a, v) => a + (v as number), 0) : null,
      trades: wkTrades,
      wins: Math.min(wkWins, wkTrades),
      losses: Math.max(0, wkTrades - Math.min(wkWins, wkTrades)),
      win_rate: wkTrades ? +(Math.min(wkWins, wkTrades) / wkTrades).toFixed(4) : null,
      fees: wkFees || null,
      era_net: +wkNet.toFixed(2),
      open_positions: engines.filter((e) => e.position != null).length,
      halted: engines.filter((e) => e.halted === true).length,
      weakness_missing: engines.filter((e) => e.weakness == null).length,
    };

    return NextResponse.json({ ok: true, ts: now, engines, aggregate }, { headers: NO_STORE });
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ ok: false, error: message, stale: true }, { headers: NO_STORE });
  }
}
