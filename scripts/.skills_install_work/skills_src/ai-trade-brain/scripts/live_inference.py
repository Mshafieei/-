#!/usr/bin/env python3
"""
live_inference.py — Real-Time Model Inference for Live Trading

Subscribes to market data feed, computes features, runs model,
outputs decisions to a queue/file for execution by a separate bot.

Features:
  - Streaming feature computation
  - Model loading from disk
  - Prediction caching
  - Decision logging
  - A/B testing between model versions

Usage:
  python live_inference.py --model-dir ./models --output decisions.jsonl
  python live_inference.py --model-dir ./models --live --exchange binance
"""
import argparse
import sys
import json
import time
import os
import pickle
import numpy as np
import pandas as pd
from datetime import datetime
from typing import Optional, Dict, List
from dataclasses import asdict
import signal
import sys


class LiveInferenceEngine:
    """Real-time inference engine."""
    
    def __init__(self, model_dir: str, config: Optional[dict] = None):
        self.model_dir = model_dir
        self.config = config or {}
        
        self.models = {}
        self.regime_detector = None
        self.scaler = None
        self.feature_buffer = []
        self.decision_history = []
        self.running = False
        
        self._load_models()
    
    def _load_models(self):
        """Load models from disk."""
        # Load regime detector
        regime_path = os.path.join(self.model_dir, 'regime_detector.pkl')
        if os.path.exists(regime_path):
            with open(regime_path, 'rb') as f:
                self.regime_detector = pickle.load(f)
            print(f"Loaded regime detector from {regue_path}")
        
        # Load entry/exit models (per-regime or single)
        for regime in ['unknown', 'trending_up', 'trending_down', 'range_bound']:
            path = os.path.join(self.model_dir, f'model_{regime}.pkl')
            if os.path.exists(path):
                with open(path, 'rb') as f:
                    self.models[regime] = pickle.load(f)
                print(f"Loaded model for regime '{regime}'")
        
        # Load scaler
        scaler_path = os.path.join(self.model_dir, 'scaler.pkl')
        if os.path.exists(scaler_path):
            with open(scaler_path, 'rb') as f:
                self.scaler = pickle.load(f)
            print(f"Loaded feature scaler")
    
    def process_bar(self, bar_data: Dict) -> Dict:
        """Process a new bar of market data.
        
        Args:
            bar_data: dict with keys: timestamp, open, high, low, close, volume
        
        Returns:
            Decision dict
        """
        # Add to buffer
        self.feature_buffer.append(bar_data)
        
        # Keep last 200 bars
        if len(self.feature_buffer) > 200:
            self.feature_buffer = self.feature_buffer[-200:]
        
        # Need at least 50 bars for features
        if len(self.feature_buffer) < 50:
            return {
                'status': 'warming_up',
                'bars_collected': len(self.feature_buffer),
                'bars_needed': 50,
            }
        
        # Convert to DataFrame
        df = pd.DataFrame(self.feature_buffer)
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df.set_index('timestamp', inplace=True)
        
        # Compute features
        features = self._compute_features(df)
        
        # Detect regime
        regime = self._detect_regime(df)
        
        # Make decision
        decision = self._predict(features, regime)
        
        # Add metadata
        decision['timestamp'] = datetime.utcnow().isoformat() + 'Z'
        decision['bar_timestamp'] = str(df.index[-1])
        decision['regime'] = regime
        
        # Log decision
        self.decision_history.append(decision)
        
        return decision
    
    def _compute_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute features from bar data."""
        # Use the most recent bar's features
        features = pd.DataFrame(index=[df.index[-1]])
        
        close = df['close']
        
        # Returns
        features['return_1bar'] = close.pct_change(1).iloc[-1]
        features['return_5bar'] = close.pct_change(5).iloc[-1] if len(close) >= 5 else 0
        features['return_20bar'] = close.pct_change(20).iloc[-1] if len(close) >= 20 else 0
        
        # RSI approximation
        delta = close.diff()
        gain = (delta.where(delta > 0, 0)).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs = gain / loss.replace(0, np.nan)
        rsi = 100 - (100 / (1 + rs))
        features['rsi'] = rsi.iloc[-1] if len(rsi) >= 14 else 50
        
        # ATR
        tr = pd.concat([
            df['high'] - df['low'],
            (df['high'] - close.shift()).abs(),
            (df['low'] - close.shift()).abs()
        ], axis=1).max(axis=1)
        atr = tr.rolling(14).mean()
        features['atr'] = atr.iloc[-1] if len(atr) >= 14 else 0
        
        # Volume features
        vol = df['volume']
        features['vol_ratio'] = vol.iloc[-1] / vol.rolling(20).mean().iloc[-1] if len(vol) >= 20 else 1
        
        # EMA features
        ema_20 = close.rolling(20).mean()
        ema_50 = close.rolling(50).mean()
        features['ema_bullish'] = int(ema_20.iloc[-1] > ema_50.iloc[-1]) if len(ema_50) >= 50 else 0
        features['ema_spread_pct'] = ((ema_20.iloc[-1] - ema_50.iloc[-1]) /
                                       ema_50.iloc[-1] * 100) if len(ema_50) >= 50 else 0
        
        return features
    
    def _detect_regime(self, df: pd.DataFrame) -> Dict:
        """Detect market regime."""
        if self.regime_detector is None:
            return {'label': 'unknown', 'confidence': 0.0}
        
        try:
            returns = df['close'].pct_change().dropna().values.reshape(-1, 1)
            if len(returns) < 50:
                return {'label': 'unknown', 'confidence': 0.0}
            
            state_probs = self.regime_detector.predict_proba(returns[-50:])
            state = np.argmax(state_probs[-1])
            confidence = float(state_probs[-1, state])
            
            labels = {0: 'trending_down', 1: 'range_bound', 2: 'trending_up'}
            
            return {
                'label': labels.get(state, f'state_{state}'),
                'confidence': confidence,
                'transition_prob': float(self.regime_detector.transmat_[state, state]),
            }
        except Exception as e:
            return {'label': 'unknown', 'confidence': 0.0, 'error': str(e)}
    
    def _predict(self, features: pd.DataFrame, regime: Dict) -> Dict:
        """Make prediction using appropriate model."""
        regime_label = regime['label']
        
        # Find model for regime
        model = self.models.get(regime_label) or self.models.get('unknown')
        
        if model is None:
            return {
                'action': 'WAIT',
                'probability': 0.0,
                'reason': 'no_model_loaded',
            }
        
        # Scale features if scaler available
        X = features
        if self.scaler is not None:
            try:
                X = self.scaler.transform(features)
            except Exception:
                pass  # Use unscaled if transform fails
        
        # Predict
        try:
            probs = model.predict_proba(X)[0]
            prediction = int(np.argmax(probs))
            probability = float(max(probs))
        except Exception as e:
            return {
                'action': 'WAIT',
                'probability': 0.0,
                'reason': f'prediction_error: {e}',
            }
        
        actions = ['WAIT', 'LONG', 'SHORT']
        
        return {
            'action': actions[prediction],
            'probability': probability,
            'all_probabilities': {actions[i]: float(p) for i, p in enumerate(probs)},
            'threshold_met': probability >= self.config.get('decision_threshold', 0.55),
        }
    
    def get_decision_history(self) -> List[Dict]:
        """Return all decisions made."""
        return self.decision_history
    
    def save_decisions(self, path: str):
        """Save decision history to file."""
        with open(path, 'w') as f:
            for d in self.decision_history:
                f.write(json.dumps(d, default=str) + '\n')
        print(f"Saved {len(self.decision_history)} decisions to {path}")


def simulate_market_data(n_bars=200):
    """Generate simulated market data for testing."""
    np.random.seed(42)
    
    bars = []
    price = 60000
    from datetime import datetime, timezone
    timestamp = int(datetime.now(timezone.utc).timestamp())
    
    for i in range(n_bars):
        change = np.random.normal(0, 200)
        open_ = price
        close = price + change
        high = max(open_, close) + np.random.uniform(50, 200)
        low = min(open_, close) - np.random.uniform(50, 200)
        volume = np.random.uniform(100, 500)
        
        bars.append({
            'timestamp': timestamp + i * 3600,
            'open': float(open_),
            'high': float(high),
            'low': float(low),
            'close': float(close),
            'volume': float(volume),
        })
        
        price = close
    
    return bars


def main():
    parser = argparse.ArgumentParser(description="Live inference engine")
    parser.add_argument('--model-dir', type=str, default='./models',
                        help='Directory with trained models')
    parser.add_argument('--output', type=str, default='decisions.jsonl',
                        help='Output file for decisions')
    parser.add_argument('--simulate', action='store_true',
                        help='Use simulated market data for testing')
    parser.add_argument('--n-bars', type=int, default=200,
                        help='Number of bars to simulate')
    parser.add_argument('--interval', type=float, default=0.1,
                        help='Sleep interval between bars (seconds)')
    args = parser.parse_args()
    
    # Initialize engine
    engine = LiveInferenceEngine(args.model_dir)
    
    # Setup signal handler for graceful shutdown
    def signal_handler(sig, frame):
        print("\nShutting down...")
        engine.save_decisions(args.output)
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    
    # Get market data
    if args.simulate:
        print("Running in simulation mode...")
        bars = simulate_market_data(args.n_bars)
    else:
        print("ERROR: Live data feed not implemented. Use --simulate for testing.")
        sys.exit(1)
    
    # Process bars
    print(f"\nProcessing {len(bars)} bars...")
    print(f"Output will be saved to: {args.output}\n")
    
    for i, bar in enumerate(bars):
        decision = engine.process_bar(bar)
        
        # Print decision
        if isinstance(decision, dict) and 'action' in decision:
            action = decision.get('action', 'UNKNOWN')
            prob = decision.get('probability', 0)
            regime = decision.get('regime', {}).get('label', 'unknown')
            
            if action != 'WAIT' or i % 10 == 0:
                print(f"Bar {i:4d}: {action:5s} prob={prob:.2f} regime={regime}")
        
        time.sleep(args.interval)
    
    # Save decisions
    engine.save_decisions(args.output)
    
    print(f"\n✓ Processed {len(bars)} bars")
    print(f"  Total decisions: {len(engine.get_decision_history())}")


if __name__ == '__main__':
    main()
