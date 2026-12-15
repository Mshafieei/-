'use client';

// Candlestick chart on lightweight-charts 4.2.3 (addCandlestickSeries API).
// - candles + volume histogram on a separate overlay scale
// - price lines for entry (white dashed) / SL (red) / TP (green) while a position is open
// - gate.opened / gate.closed markers (idx -> ts via the candles window offset)
//
// Updates are incremental: a stable component identity + signature-guarded
// effects mean re-polls never rebuild the chart, they just setData()/update().

import { useEffect, useRef } from 'react';
import { ColorType, CrosshairMode, LineStyle, createChart } from 'lightweight-charts';
import type { IChartApi, IPriceLine, ISeriesApi, SeriesMarker, Time, UTCTimestamp } from 'lightweight-charts';
import type { Position } from '@/lib/types';
import { chartTickFormatter } from '@/lib/format';

export interface ChartMarker {
  time: number; // unix seconds
  position: 'aboveBar' | 'belowBar';
  color: string;
  shape: 'arrowUp' | 'arrowDown' | 'square';
  text: string;
}

interface Props {
  candles: number[][];
  position: Position | null;
  markers: ChartMarker[];
  precision: number;
}

const C = {
  edge: '#1d2739',
  grid: '#151f31',
  ink: '#e7ecf5',
  muted: '#8b93a7',
  up: '#22c55e',
  down: '#ef4444',
};

type CandlePoint = { time: UTCTimestamp; open: number; high: number; low: number; close: number };
type VolPoint = { time: UTCTimestamp; value: number; color: string };

const toCandle = (c: number[]): CandlePoint => ({
  time: (c[0] / 1000) as UTCTimestamp,
  open: c[1],
  high: c[2],
  low: c[3],
  close: c[4],
});

const toVolume = (c: number[]): VolPoint => ({
  time: (c[0] / 1000) as UTCTimestamp,
  value: c[5] ?? 0,
  color: c[4] >= c[1] ? 'rgba(34,197,94,0.35)' : 'rgba(239,68,68,0.35)',
});

export default function PriceChart({ candles, position, markers, precision }: Props) {
  const box = useRef<HTMLDivElement | null>(null);
  const api = useRef<{ chart: IChartApi; candle: ISeriesApi<'Candlestick'>; vol: ISeriesApi<'Histogram'> } | null>(null);
  const priceLines = useRef<IPriceLine[]>([]);
  const candleSig = useRef('');
  const candleWin = useRef<{ first: number; len: number } | null>(null);
  const markerSig = useRef('');
  const lineSig = useRef('');

  const applyCandles = (list: number[][], force = false) => {
    const cur = api.current;
    if (!cur) return;
    if (!list.length) {
      if (!force && candleSig.current === 'empty') return;
      candleSig.current = 'empty';
      candleWin.current = null;
      cur.candle.setData([]);
      cur.vol.setData([]);
      return;
    }
    const first = list[0][0];
    const lastBar = list[list.length - 1];
    if (!lastBar || lastBar.length < 6) return;
    // v2.1 (AUDIT-4d F7): the forming bar's high/low/volume are in the
    // signature too — a candle whose close did not tick but whose wicks
    // and volume changed used to render stale until the close moved.
    const sig = `${first}|${lastBar[0]}|${list.length}|${lastBar[4]}|${lastBar[2]}|${lastBar[3]}|${lastBar[5]}`;
    if (!force && sig === candleSig.current) return;
    candleSig.current = sig;
    const win = candleWin.current;
    const incremental = !force && win !== null && win.first === first && win.len === list.length;
    if (incremental) {
      // same window, last bar mutated in place — cheap single-point update
      cur.candle.update(toCandle(lastBar));
      cur.vol.update(toVolume(lastBar));
    } else {
      const cs: CandlePoint[] = [];
      const vs: VolPoint[] = [];
      for (const c of list) {
        if (!c || c.length < 6) continue;
        cs.push(toCandle(c));
        vs.push(toVolume(c));
      }
      cur.candle.setData(cs);
      cur.vol.setData(vs);
    }
    candleWin.current = { first, len: list.length };
  };

  const applyMarkers = (list: ChartMarker[], force = false) => {
    const cur = api.current;
    if (!cur) return;
    const sig = list.map((m) => `${m.time}:${m.shape}:${m.position}:${m.text}:${m.color}`).join('|');
    if (!force && sig === markerSig.current) return;
    markerSig.current = sig;
    const sorted = [...list].sort((a, b) => a.time - b.time);
    cur.candle.setMarkers(sorted.map((m) => ({ ...m, time: m.time as UTCTimestamp }) as SeriesMarker<Time>));
  };

  const applyLines = (pos: Position | null, force = false) => {
    const cur = api.current;
    if (!cur) return;
    const b = pos?.brackets ?? null;
    const sig = pos ? JSON.stringify([pos.side, pos.entry_price, b?.sl, b?.tp]) : 'none';
    if (!force && sig === lineSig.current) return;
    lineSig.current = sig;
    for (const l of priceLines.current) {
      try {
        cur.candle.removePriceLine(l);
      } catch {
        /* line already gone */
      }
    }
    priceLines.current = [];
    if (!pos) return;
    const mk = (price: unknown, color: string, style: LineStyle, title: string) => {
      if (typeof price !== 'number' || !Number.isFinite(price)) return;
      priceLines.current.push(
        cur.candle.createPriceLine({ price, color, lineWidth: 1, lineStyle: style, axisLabelVisible: true, title })
      );
    };
    mk(pos.entry_price ?? b?.entry, C.ink, LineStyle.Dashed, 'ورود');
    mk(b?.sl, C.down, LineStyle.Solid, 'حد ضرر');
    mk(b?.tp, C.up, LineStyle.Solid, 'حد سود');
  };

  // create the chart once
  useEffect(() => {
    if (!box.current) return;
    const chart = createChart(box.current, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: 'transparent' },
        textColor: C.muted,
        fontSize: 11,
        fontFamily: 'Vazirmatn, system-ui, sans-serif',
      },
      grid: { vertLines: { color: C.grid }, horzLines: { color: C.grid } },
      rightPriceScale: { borderColor: C.edge },
      timeScale: {
        timeVisible: true,
        secondsVisible: false,
        borderColor: C.edge,
        rightOffset: 4,
        tickMarkFormatter: (t: Time) => chartTickFormatter(t as number),
      },
      crosshair: { mode: CrosshairMode.Normal },
      localization: { locale: 'en-US' },
    });

    const candle = chart.addCandlestickSeries({
      upColor: C.up,
      downColor: C.down,
      borderVisible: false,
      wickUpColor: C.up,
      wickDownColor: C.down,
      priceFormat: { type: 'price', precision, minMove: Math.pow(10, -precision) },
    });
    const vol = chart.addHistogramSeries({
      priceScaleId: 'vol',
      priceFormat: { type: 'volume' },
      color: 'rgba(45,212,191,0.35)',
    });
    chart.priceScale('vol').applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    candle.priceScale().applyOptions({ scaleMargins: { top: 0.07, bottom: 0.2 } });

    api.current = { chart, candle, vol };
    candleSig.current = '';
    candleWin.current = null;
    markerSig.current = '';
    lineSig.current = '';

    applyCandles(candles, true);
    applyMarkers(markers, true);
    applyLines(position, true);

    return () => {
      priceLines.current = [];
      api.current = null;
      chart.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // precision changes (e.g. switching BTCUSDT -> DOGEUSDT)
  useEffect(() => {
    api.current?.candle.applyOptions({
      priceFormat: { type: 'price', precision, minMove: Math.pow(10, -precision) },
    });
  }, [precision]);

  // incremental data updates on every poll
  useEffect(() => {
    applyCandles(candles);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [candles]);

  useEffect(() => {
    applyMarkers(markers);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [markers]);

  useEffect(() => {
    applyLines(position);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [position]);

  return <div ref={box} className="h-[340px] w-full sm:h-[400px]" role="img" aria-label="نمودار کندل قیمت" />;
}
