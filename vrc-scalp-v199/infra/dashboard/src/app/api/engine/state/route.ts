import { NextResponse } from "next/server";
import { promises as fs } from "fs";
import path from "path";

export const dynamic = "force-dynamic";

const REALDATA = path.join(process.cwd(), "realdata");

// VRC-SCALP v1.4.0 engine set — keep in sync with ensure/route.ts
const ENGINES = [
  { profile: "honest", symbol: "BTCUSDT" },
  { profile: "honest", symbol: "SOLUSDT" },
  { profile: "honest", symbol: "DOGEUSDT" },
  { profile: "exectest", symbol: "BTCUSDT" },
];

async function readJson(p: string) {
  try {
    return JSON.parse(await fs.readFile(p, "utf8"));
  } catch {
    return null;
  }
}

async function readTrades(p: string, limit = 40) {
  try {
    const txt = await fs.readFile(p, "utf8");
    const lines = txt.trim().split("\n").filter(Boolean);
    if (lines.length < 2) return [];
    const header = lines[0].split(",");
    return lines
      .slice(1)
      .slice(-limit)
      .reverse()
      .map((l) => {
        const cells = l.split(",");
        const o: Record<string, string> = {};
        header.forEach((h, i) => (o[h] = cells[i]));
        return o;
      });
  } catch {
    return [];
  }
}

export async function GET() {
  const engines = [];
  for (const { profile, symbol } of ENGINES) {
    const base = `${profile}_${symbol}`;
    const st = await readJson(path.join(REALDATA, "state", `${base}.json`));
    const trades = await readTrades(
      path.join(REALDATA, "state", `${base}_trades.csv`),
    );
    const weakness = await readJson(
      path.join(REALDATA, "state", `${base}_weakness.json`),
    );
    let alive = false;
    try {
      const s = await fs.stat(path.join(REALDATA, "state", `${base}.json`));
      alive = Date.now() - s.mtimeMs < 90_000;
    } catch {
      /* not started yet */
    }
    engines.push({
      profile,
      symbol,
      alive,
      state: st,
      trades,
      weakness,
    });
  }
  const battery = await readJson(path.join(REALDATA, "out", "BATTERY.json"));
  const weaknesses = await readJson(
    path.join(REALDATA, "out", "WEAKNESSES.json"),
  );
  return NextResponse.json({
    ok: true,
    ts: new Date().toISOString(),
    engines,
    battery,
    weaknesses,
  });
}
