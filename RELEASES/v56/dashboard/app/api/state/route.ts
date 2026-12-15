// GET /api/state — reads the ENNEAD live state file on every request.
//
// Single origin of truth: /home/z/my-project/ennead/live/state.json
// (replaced atomically by the engine every ~2s — never modified here).
//
// v4.0 (DEBUG-W2 D1): FRESHNESS GATE. The engine writes the file every ~2s
// while alive; a file older than STALE_MS means the engine is DOWN (a
// sandbox recycle SIGKILLs it and the frozen file kept saying
// engine_status "running" for 19 hours). The route now stats the file and
// returns { ...data, stale: true, age_secs } when it is too old — the
// client shows the red «قطع» badge while keeping the last good data.
//
// Read errors / partial reads also return HTTP 200 with { error, stale: true }.

import { readFile, stat } from 'node:fs/promises';
import { NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const STATE_PATH = '/home/z/my-project/ennead/live/state.json';

/** Engine writes every ~2s; a bar interval is 60s. 20s of silence = dead. */
const STALE_MS = 20_000;

const NO_STORE = { 'Cache-Control': 'no-store' } as const;

export async function GET() {
  try {
    const [raw, st] = await Promise.all([
      readFile(STATE_PATH, 'utf8'),
      stat(STATE_PATH),
    ]);
    const data: unknown = JSON.parse(raw);
    if (!data || typeof data !== 'object' || Array.isArray(data)) {
      throw new Error('state file is not a JSON object');
    }
    const ageMs = Date.now() - st.mtimeMs;
    const ageSecs = Math.max(0, Math.round(ageMs / 1000));
    if (ageMs > STALE_MS) {
      return NextResponse.json(
        { ...(data as Record<string, unknown>), stale: true, age_secs: ageSecs },
        { headers: NO_STORE },
      );
    }
    return NextResponse.json(
      { ...(data as Record<string, unknown>), age_secs: ageSecs },
      { headers: NO_STORE },
    );
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: message, stale: true }, { headers: NO_STORE });
  }
}
