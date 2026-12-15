#!/usr/bin/env python3
"""
scalping_signal_generator.py — The Main Signal Generator for Perp Scalper Pro

Implements the full 4-stage pipeline:
  1. Setup detection (6 setups)
  2. Filter check (5 mandatory filters)
  3. TP/SL calculation (3-tier structure)
  4. Position sizing (aggressive risk model)

Outputs JSON signal with all fields ready for automation.

Usage:
  python scalping_signal_generator.py --data ohlcv.csv --symbol BTCUSDT \\
      --exchange binance --timeframe 1m --account-equity 50000 --risk-pct 2.0
"""
import argparse
import sys
import json
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from typing import Optional, Dict, List
from dataclasses import asdict


class ScalpingSignalGenerator:
    """Main signal generator for perp-scalper-pro."""
    
    def __init__(self, risk_pct: float = 2.0, atr_period: int = 14):
        self.risk_pct = risk_pct
        self.atr_period = atr_period
    
    def generate_signal(self, df: pd.DataFrame, symbol: str, exchange: str,
                         timeframe: str, account_equity: float,
                         market_state: Optional[dict] = None,
                         account_state: Optional[dict] = None) -> dict:
        """Generate a scalping signal.
        
        Returns JSON dict with side, entry, stop, TPs, size, filters.
        """
        # Compute indicators
        df = self._compute_indicators(df)
        
        # Stage 1: Setup detection
        setup = self._detect_setups(df)
        
        if setup is None:
            return self._wait_signal(symbol, timeframe, "no_setup_detected")
        
        # Stage 2: Filter check (if market_state provided)
        filter_result = None
        if market_state and account_state:
            from filter_check import check_all_filters
            market_state['atr'] = df['atr']
            filter_result = check_all_filters(market_state, account_state)
            
            if not filter_result['all_passed']:
                return self._wait_signal(
                    symbol, timeframe,
                    f"filter_failed: {filter_result['failed_filter']}"
                )
        
        # Stage 3: TP/SL calculation
        tp_sl = self._compute_tp_sl(setup, df)
        
        # Stage 4: Position sizing
        sizing = self._compute_position_size(
            account_equity, setup['entry'], tp_sl['stop']
        )
        
        # Assemble signal
        signal = {
            'timestamp': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'symbol': symbol,
            'exchange': exchange,
            'timeframe': timeframe,
            'side': setup['side'],
            'setup_type': setup['setup_type'],
            'entry_price': float(setup['entry']),
            'stop_loss': float(tp_sl['stop']),
            'take_profits': tp_sl['take_profits'],
            'position_sizing': sizing,
            'filters_passed': filter_result['filters'] if filter_result else None,
            'confidence': float(setup.get('confidence', 0.6)),
            'rationale': setup.get('rationale', ''),
            'invalidation': setup.get('invalidation', ''),
        }
        
        return signal
    
    def _compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute ATR, EMAs, VWAP, volume average."""
        df = df.copy()
        
        # ATR (simplified)
        tr = pd.concat([
            df['high'] - df['low'],
            (df['high'] - df['close'].shift()).abs(),
            (df['low'] - df['close'].shift()).abs()
        ], axis=1).max(axis=1)
        df['atr'] = tr.rolling(self.atr_period).mean()
        
        # EMAs
        df['ema_20'] = df['close'].ewm(span=20, adjust=False).mean()
        df['ema_50'] = df['close'].ewm(span=50, adjust=False).mean()
        
        # VWAP (cumulative — in production, reset daily)
        typical_price = (df['high'] + df['low'] + df['close']) / 3
        df['vwap'] = (typical_price * df['volume']).cumsum() / df['volume'].cumsum()
        
        # Volume average
        df['vol_avg'] = df['volume'].rolling(20).mean()
        
        # ADX approximation (using EMA slope)
        df['ema_20_slope'] = df['ema_20'] - df['ema_20'].shift(10)
        df['strong_trend'] = df['ema_20_slope'].abs() > df['atr'] * 0.3
        df['range_bound'] = df['ema_20_slope'].abs() < df['atr'] * 0.1
        
        return df
    
    def _detect_setups(self, df: pd.DataFrame) -> Optional[dict]:
        """Run all 6 setup detectors. Return the highest-priority match."""
        if len(df) < 50:
            return None
        
        setups = []
        
        # Setup 1: FVG Fill
        fvg = self._detect_fvg_fill(df)
        if fvg:
            setups.append(('fvg_fill', fvg, 2))  # priority 2
        
        # Setup 2: Sweep + CHoCH
        sweep = self._detect_sweep_choch(df)
        if sweep:
            setups.append(('sweep_choch', sweep, 1))  # priority 1 (highest)
        
        # Setup 3: VWAP Reclaim
        vwap = self._detect_vwap_reclaim(df)
        if vwap:
            setups.append(('vwap_reclaim', vwap, 4))
        
        # Setup 4: Volume Breakout
        vol_break = self._detect_volume_breakout(df)
        if vol_break:
            setups.append(('volume_breakout', vol_break, 3))
        
        # Setup 5: Trend Pullback
        trend_pb = self._detect_trend_pullback(df)
        if trend_pb:
            setups.append(('trend_pullback', trend_pb, 5))
        
        # Setup 6: Range Fade
        range_fade = self._detect_range_fade(df)
        if range_fade:
            setups.append(('range_fade', range_fade, 6))
        
        if not setups:
            return None
        
        # Return highest priority (lowest number)
        setups.sort(key=lambda x: x[2])
        setup_type, setup_data, _ = setups[0]
        
        return {
            'setup_type': setup_type,
            'side': setup_data['side'],
            'entry': setup_data['entry'],
            'confidence': setup_data.get('confidence', 0.65),
            'rationale': setup_data.get('rationale', f'{setup_type} detected'),
            'invalidation': setup_data.get('invalidation', ''),
            'structural_level': setup_data.get('structural_level'),
        }
    
    def _detect_fvg_fill(self, df: pd.DataFrame) -> Optional[dict]:
        """Detect Imbalance + FVG Fill setup."""
        atr = df['atr'].iloc[-1]
        if pd.isna(atr) or atr <= 0:
            return None
        
        # Bullish FVG: candle 1 high < candle 3 low
        i = len(df) - 1
        if i < 2:
            return None
        
        bull_fvg = df['high'].iloc[i-2] < df['low'].iloc[i]
        fvg_size = df['low'].iloc[i] - df['high'].iloc[i-2]
        
        if bull_fvg and fvg_size > 0.3 * atr:
            # Check if current bar filled the FVG
            fvg_top = df['low'].iloc[i]
            fvg_bottom = df['high'].iloc[i-2]
            
            if df['low'].iloc[i] <= fvg_top and df['close'].iloc[i] > fvg_bottom:
                if df['close'].iloc[i] > df['open'].iloc[i]:  # bullish bar
                    return {
                        'side': 'LONG',
                        'entry': df['close'].iloc[i],
                        'structural_level': fvg_bottom,
                        'confidence': 0.7,
                        'rationale': f'Bullish FVG fill at {fvg_bottom:.2f}, size {fvg_size/atr:.2f} ATR',
                        'invalidation': f'1m close below {fvg_bottom - 0.1*atr:.2f}',
                    }
        
        return None
    
    def _detect_sweep_choch(self, df: pd.DataFrame) -> Optional[dict]:
        """Detect Liquidity Sweep + CHoCH setup."""
        atr = df['atr'].iloc[-1]
        if pd.isna(atr) or atr <= 0:
            return None
        
        # Swing levels
        swing_low = df['low'].rolling(20).min()
        swing_high = df['high'].rolling(20).max()
        
        i = len(df) - 1
        if i < 25:
            return None
        
        # Bullish sweep: low < prior swing low, then close back above
        bullish_sweep = (df['low'].iloc[i] < swing_low.iloc[i-1] - 0.2 * atr) and \
                        (df['close'].iloc[i] > swing_low.iloc[i-1])
        
        # CHoCH: close above recent 5-bar high
        recent_high = df['high'].iloc[i-5:i].max()
        bullish_choch = df['close'].iloc[i] > recent_high
        
        # Recent sweep (within 3 bars)
        recent_sweep = False
        sweep_low = None
        for j in range(max(0, i-3), i+1):
            if df['low'].iloc[j] < swing_low.iloc[j-1] - 0.2 * atr:
                if df['close'].iloc[j] > swing_low.iloc[j-1]:
                    recent_sweep = True
                    sweep_low = df['low'].iloc[j]
                    break
        
        if bullish_choch and recent_sweep and sweep_low:
            return {
                'side': 'LONG',
                'entry': df['close'].iloc[i],
                'structural_level': sweep_low,
                'confidence': 0.75,
                'rationale': f'Bullish sweep at {sweep_low:.2f} + CHoCH above {recent_high:.2f}',
                'invalidation': f'1m close below {sweep_low - 0.1*atr:.2f}',
            }
        
        # Bearish (symmetric)
        bearish_sweep = (df['high'].iloc[i] > swing_high.iloc[i-1] + 0.2 * atr) and \
                        (df['close'].iloc[i] < swing_high.iloc[i-1])
        recent_low = df['low'].iloc[i-5:i].min()
        bearish_choch = df['close'].iloc[i] < recent_low
        
        recent_bearish_sweep = False
        sweep_high = None
        for j in range(max(0, i-3), i+1):
            if df['high'].iloc[j] > swing_high.iloc[j-1] + 0.2 * atr:
                if df['close'].iloc[j] < swing_high.iloc[j-1]:
                    recent_bearish_sweep = True
                    sweep_high = df['high'].iloc[j]
                    break
        
        if bearish_choch and recent_bearish_sweep and sweep_high:
            return {
                'side': 'SHORT',
                'entry': df['close'].iloc[i],
                'structural_level': sweep_high,
                'confidence': 0.75,
                'rationale': f'Bearish sweep at {sweep_high:.2f} + CHoCH below {recent_low:.2f}',
                'invalidation': f'1m close above {sweep_high + 0.1*atr:.2f}',
            }
        
        return None
    
    def _detect_vwap_reclaim(self, df: pd.DataFrame) -> Optional[dict]:
        """Detect VWAP Reclaim setup."""
        i = len(df) - 1
        if i < 25 or pd.isna(df['vwap'].iloc[i]):
            return None
        
        # Count bars below VWAP
        bars_below = 0
        for j in range(i-1, max(i-10, 0), -1):
            if df['close'].iloc[j] < df['vwap'].iloc[j]:
                bars_below += 1
            else:
                break
        
        if bars_below >= 5 and df['close'].iloc[i] > df['vwap'].iloc[i]:
            if df['volume'].iloc[i] > 1.5 * df['vol_avg'].iloc[i]:
                return {
                    'side': 'LONG',
                    'entry': df['close'].iloc[i],
                    'structural_level': df['vwap'].iloc[i],
                    'confidence': 0.65,
                    'rationale': f'VWAP reclaim after {bars_below} bars below, volume {df["volume"].iloc[i]/df["vol_avg"].iloc[i]:.1f}x',
                    'invalidation': f'1m close below VWAP {df["vwap"].iloc[i]:.2f}',
                }
        
        # Bearish (symmetric)
        bars_above = 0
        for j in range(i-1, max(i-10, 0), -1):
            if df['close'].iloc[j] > df['vwap'].iloc[j]:
                bars_above += 1
            else:
                break
        
        if bars_above >= 5 and df['close'].iloc[i] < df['vwap'].iloc[i]:
            if df['volume'].iloc[i] > 1.5 * df['vol_avg'].iloc[i]:
                return {
                    'side': 'SHORT',
                    'entry': df['close'].iloc[i],
                    'structural_level': df['vwap'].iloc[i],
                    'confidence': 0.65,
                    'rationale': f'VWAP loss after {bars_above} bars above, volume {df["volume"].iloc[i]/df["vol_avg"].iloc[i]:.1f}x',
                    'invalidation': f'1m close above VWAP {df["vwap"].iloc[i]:.2f}',
                }
        
        return None
    
    def _detect_volume_breakout(self, df: pd.DataFrame) -> Optional[dict]:
        """Detect Volume Spike Breakout setup."""
        atr = df['atr'].iloc[-1]
        if pd.isna(atr) or atr <= 0:
            return None
        
        i = len(df) - 1
        if i < 15:
            return None
        
        # Consolidation: 10-bar range < 1.5 ATR
        range_high = df['high'].iloc[i-11:i-1].max()
        range_low = df['low'].iloc[i-11:i-1].min()
        range_size = range_high - range_low
        
        if range_size > 1.5 * atr:
            return None  # not consolidation
        
        # Breakout with volume
        if df['close'].iloc[i] > range_high and df['volume'].iloc[i] > 3 * df['vol_avg'].iloc[i]:
            return {
                'side': 'LONG',
                'entry': df['close'].iloc[i],
                'structural_level': df['low'].iloc[i],  # breakout bar low
                'confidence': 0.7,
                'rationale': f'Breakout of {range_size/atr:.1f} ATR range with {df["volume"].iloc[i]/df["vol_avg"].iloc[i]:.1f}x volume',
                'invalidation': f'1m close below range high {range_high:.2f}',
            }
        
        if df['close'].iloc[i] < range_low and df['volume'].iloc[i] > 3 * df['vol_avg'].iloc[i]:
            return {
                'side': 'SHORT',
                'entry': df['close'].iloc[i],
                'structural_level': df['high'].iloc[i],
                'confidence': 0.7,
                'rationale': f'Breakdown of {range_size/atr:.1f} ATR range with {df["volume"].iloc[i]/df["vol_avg"].iloc[i]:.1f}x volume',
                'invalidation': f'1m close above range low {range_low:.2f}',
            }
        
        return None
    
    def _detect_trend_pullback(self, df: pd.DataFrame) -> Optional[dict]:
        """Detect Trend Pullback Continuation setup."""
        atr = df['atr'].iloc[-1]
        if pd.isna(atr) or atr <= 0:
            return None
        
        i = len(df) - 1
        if i < 55:
            return None
        
        # Strong uptrend: EMA 20 > EMA 50
        if df['ema_20'].iloc[i] <= df['ema_50'].iloc[i]:
            return None
        
        if not df['strong_trend'].iloc[i]:
            return None
        
        # Pullback to EMA 20
        if df['low'].iloc[i] <= df['ema_20'].iloc[i] and \
           df['low'].iloc[i] > df['ema_20'].iloc[i] - 0.3 * atr:
            # Bullish bar
            if df['close'].iloc[i] > df['open'].iloc[i]:
                return {
                    'side': 'LONG',
                    'entry': df['close'].iloc[i],
                    'structural_level': df['low'].iloc[i],
                    'confidence': 0.6,
                    'rationale': f'Trend pullback to EMA20 in strong uptrend',
                    'invalidation': f'1m close below EMA20 - 0.5 ATR ({df["ema_20"].iloc[i] - 0.5*atr:.2f})',
                }
        
        # Bearish (symmetric)
        if df['ema_20'].iloc[i] >= df['ema_50'].iloc[i]:
            return None
        
        if df['high'].iloc[i] >= df['ema_20'].iloc[i] and \
           df['high'].iloc[i] < df['ema_20'].iloc[i] + 0.3 * atr:
            if df['close'].iloc[i] < df['open'].iloc[i]:
                return {
                    'side': 'SHORT',
                    'entry': df['close'].iloc[i],
                    'structural_level': df['high'].iloc[i],
                    'confidence': 0.6,
                    'rationale': 'Trend pullback to EMA20 in strong downtrend',
                    'invalidation': f'1m close above EMA20 + 0.5 ATR ({df["ema_20"].iloc[i] + 0.5*atr:.2f})',
                }
        
        return None
    
    def _detect_range_fade(self, df: pd.DataFrame) -> Optional[dict]:
        """Detect Range Extreme Fade setup."""
        atr = df['atr'].iloc[-1]
        if pd.isna(atr) or atr <= 0:
            return None
        
        i = len(df) - 1
        if i < 25:
            return None
        
        # Range-bound check
        if not df['range_bound'].iloc[i]:
            return None
        
        # Range levels
        range_low = df['low'].rolling(20).min().iloc[i-1]
        range_high = df['high'].rolling(20).max().iloc[i-1]
        
        # At range low + bullish reversal
        if df['low'].iloc[i] <= range_low + 0.1 * atr:
            if df['close'].iloc[i] > df['open'].iloc[i]:  # bullish bar
                return {
                    'side': 'LONG',
                    'entry': df['close'].iloc[i],
                    'structural_level': range_low,
                    'confidence': 0.6,
                    'rationale': f'Range fade at low {range_low:.2f} in range-bound market',
                    'invalidation': f'1m close below range low - 0.3 ATR ({range_low - 0.3*atr:.2f})',
                }
        
        # At range high + bearish reversal
        if df['high'].iloc[i] >= range_high - 0.1 * atr:
            if df['close'].iloc[i] < df['open'].iloc[i]:
                return {
                    'side': 'SHORT',
                    'entry': df['close'].iloc[i],
                    'structural_level': range_high,
                    'confidence': 0.6,
                    'rationale': f'Range fade at high {range_high:.2f} in range-bound market',
                    'invalidation': f'1m close above range high + 0.3 ATR ({range_high + 0.3*atr:.2f})',
                }
        
        return None
    
    def _compute_tp_sl(self, setup: dict, df: pd.DataFrame) -> dict:
        """Compute stop and 3 TPs."""
        from tp_sl_calculator import compute_tp_sl
        
        atr = df['atr'].iloc[-1]
        atr_percentile = df['atr'].rolling(90).rank(pct=True).iloc[-1] * 100
        
        return compute_tp_sl(
            entry=setup['entry'],
            atr=atr,
            side=setup['side'],
            setup_type=setup['setup_type'],
            atr_percentile=atr_percentile if not pd.isna(atr_percentile) else 50,
            structural_level=setup.get('structural_level'),
        )
    
    def _compute_position_size(self, equity: float, entry: float, stop: float) -> dict:
        """Compute position size from risk %."""
        stop_distance = abs(entry - stop)
        risk_dollars = equity * self.risk_pct / 100
        position_size = risk_dollars / stop_distance if stop_distance > 0 else 0
        notional = position_size * entry
        leverage = notional / equity if equity > 0 else 0
        
        return {
            'account_equity': float(equity),
            'risk_pct': float(self.risk_pct),
            'risk_dollars': float(risk_dollars),
            'stop_distance': float(stop_distance),
            'position_size_coin': float(position_size),
            'position_notional': float(notional),
            'leverage': float(leverage),
            'margin_required': float(notional / leverage) if leverage > 0 else float(notional),
        }
    
    def _wait_signal(self, symbol: str, timeframe: str, reason: str) -> dict:
        """Return a WAIT signal."""
        return {
            'timestamp': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'symbol': symbol,
            'timeframe': timeframe,
            'side': 'WAIT',
            'reason': reason,
        }


def main():
    parser = argparse.ArgumentParser(description="Perp Scalper Pro Signal Generator")
    parser.add_argument('--data', type=str, required=True, help='Path to OHLCV CSV')
    parser.add_argument('--symbol', type=str, default='BTCUSDT')
    parser.add_argument('--exchange', type=str, default='binance')
    parser.add_argument('--timeframe', type=str, default='1m', choices=['1m', '5m'])
    parser.add_argument('--account-equity', type=float, default=50000)
    parser.add_argument('--risk-pct', type=float, default=2.0)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    
    # Load data
    df = pd.read_csv(args.data)
    if 'timestamp' in df.columns:
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
        df.set_index('timestamp', inplace=True)
    
    # Generate signal
    generator = ScalpingSignalGenerator(risk_pct=args.risk_pct)
    
    # For demo, skip filters (no real-time spread/news data)
    signal = generator.generate_signal(
        df=df,
        symbol=args.symbol,
        exchange=args.exchange,
        timeframe=args.timeframe,
        account_equity=args.account_equity,
    )
    
    if args.json:
        print(json.dumps(signal, indent=2, default=str))
    else:
        print(f"\n=== SCALPING SIGNAL ===")
        print(f"Symbol: {signal.get('symbol', 'N/A')}")
        print(f"Side: {signal.get('side', 'N/A')}")
        if signal.get('side') != 'WAIT':
            print(f"Setup: {signal.get('setup_type', 'N/A')}")
            print(f"Entry: ${signal.get('entry_price', 0):,.2f}")
            print(f"Stop: ${signal.get('stop_loss', 0):,.2f}")
            tps = signal.get('take_profits', {})
            if tps:
                print(f"TP1: ${tps['tp1']['price']:,.2f} ({tps['tp1']['r_multiple']}R)")
                print(f"TP2: ${tps['tp2']['price']:,.2f} ({tps['tp2']['r_multiple']}R)")
                print(f"TP3: ${tps['tp3']['price']:,.2f} ({tps['tp3']['r_multiple']}R trailing)")
            sizing = signal.get('position_sizing', {})
            if sizing:
                print(f"\nPosition Size: {sizing['position_size_coin']:.4f} coin")
                print(f"Notional: ${sizing['position_notional']:,.2f}")
                print(f"Leverage: {sizing['leverage']:.2f}x")
                print(f"Risk: {sizing['risk_pct']}% = ${sizing['risk_dollars']:,.2f}")
            print(f"\nRationale: {signal.get('rationale', '')}")
            print(f"Invalidation: {signal.get('invalidation', '')}")
        else:
            print(f"Reason: {signal.get('reason', 'N/A')}")


if __name__ == '__main__':
    main()
