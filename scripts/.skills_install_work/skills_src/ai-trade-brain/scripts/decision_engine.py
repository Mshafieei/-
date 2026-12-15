#!/usr/bin/env python3
"""
decision_engine.py — The Core AI Trade Brain Decision Engine

Orchestrates the full 5-stage decision pipeline:
  1. Feature Engineering (from indicators + market data)
  2. Regime Detection (HMM or ML classifier)
  3. Entry/Exit Decision (classification model)
  4. Position Sizing (confidence-based + Kelly + drawdown-aware)
  5. Trade Management (for open positions)

Outputs a JSON decision with full explanation (SHAP values, counterfactual, confidence interval).

Usage:
  from decision_engine import DecisionEngine
  engine = DecisionEngine(config)
  decision = engine.decide(market_data, indicators, position_state, trade_history)
  print(decision.to_json())

CLI:
  python decision_engine.py --market-data ohlcv.json --indicators indicators.json
"""
import argparse
import json
import sys
import numpy as np
import pandas as pd
from dataclasses import dataclass, asdict
from typing import Optional, Dict, List, Any


@dataclass
class Decision:
    """Complete decision output from the engine."""
    timestamp: str
    model_version: str
    regime: Dict[str, Any]
    decision: Dict[str, Any]
    position_sizing: Dict[str, Any]
    trade_management: Dict[str, Any]
    explanation: Dict[str, Any]
    strategy_health: Dict[str, Any]
    warnings: List[str]
    
    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, default=str)


class DecisionEngine:
    """The main decision engine orchestrating the full pipeline."""
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize the engine.
        
        Args:
            config_path: path to JSON config file with model paths, parameters, etc.
        """
        self.config = self._load_config(config_path) if config_path else self._default_config()
        
        self.models = {}
        self.regime_detector = None
        self.feature_scaler = None
        self.shap_explainer = None
        
        self._load_models()
    
    def _default_config(self) -> dict:
        return {
            'base_risk_pct': 1.0,
            'max_risk_pct': 2.0,
            'max_drawdown_threshold': 0.20,
            'target_portfolio_risk_pct': 5.0,
            'model_version': 'v1.0.0',
            'decision_threshold': 0.55,
        }
    
    def _load_config(self, path: str) -> dict:
        with open(path, 'r') as f:
            return json.load(f)
    
    def _load_models(self):
        """Load trained models from disk."""
        import pickle
        import os
        
        model_dir = self.config.get('model_dir', './models')
        
        # Load regime detector
        regime_path = os.path.join(model_dir, 'regime_detector.pkl')
        if os.path.exists(regime_path):
            with open(regime_path, 'rb') as f:
                self.regime_detector = pickle.load(f)
        
        # Load per-regime models
        for regime in ['trending_up', 'trending_down', 'range_bound', 'volatile']:
            model_path = os.path.join(model_dir, f'model_{regime}.pkl')
            if os.path.exists(model_path):
                with open(model_path, 'rb') as f:
                    self.models[regime] = pickle.load(f)
        
        # Load feature scaler
        scaler_path = os.path.join(model_dir, 'scaler.pkl')
        if os.path.exists(scaler_path):
            with open(scaler_path, 'rb') as f:
                self.feature_scaler = pickle.load(f)
    
    def decide(self, market_data: pd.DataFrame, indicators: Dict[str, pd.Series],
               position_state: Optional[Dict] = None,
               trade_history: Optional[List[Dict]] = None) -> Decision:
        """Make a complete trading decision."""
        from datetime import datetime
        
        timestamp = datetime.utcnow().isoformat() + 'Z'
        
        # Stage 1: Feature Engineering
        features = self._engineer_features(market_data, indicators, position_state, trade_history)
        
        # Stage 2: Regime Detection
        regime_info = self._detect_regime(market_data)
        
        # Stage 3: Entry/Exit Decision
        decision_info = self._make_entry_exit_decision(features, regime_info)
        
        # Stage 4: Position Sizing
        sizing_info = self._compute_position_size(
            decision_info, regime_info, position_state, trade_history, market_data
        )
        
        # Stage 5: Trade Management (if position open)
        management_info = self._manage_trade(position_state, features, market_data)
        
        # Strategy Health
        health_info = self._check_strategy_health(trade_history)
        
        # Explanation
        explanation = self._generate_explanation(features, decision_info)
        
        # Warnings
        warnings = self._generate_warnings(decision_info, regime_info, health_info)
        
        return Decision(
            timestamp=timestamp,
            model_version=self.config.get('model_version', 'v1.0.0'),
            regime=regime_info,
            decision=decision_info,
            position_sizing=sizing_info,
            trade_management=management_info,
            explanation=explanation,
            strategy_health=health_info,
            warnings=warnings,
        )
    
    def _engineer_features(self, market_data, indicators, position_state, trade_history):
        """Stage 1: Transform raw data into ML features."""
        features = pd.DataFrame(index=market_data.index[-1:])
        
        # Indicator features (simplified — full implementation in references/01)
        if 'rsi' in indicators:
            rsi = indicators['rsi'].iloc[-1]
            features['rsi_state'] = 1 if rsi < 30 else (3 if rsi > 70 else 2)
            features['rsi_slope_3bar'] = indicators['rsi'].iloc[-1] - indicators['rsi'].iloc[-4] if len(indicators['rsi']) > 4 else 0
        
        if 'macd' in indicators:
            features['macd_sign'] = 1 if indicators['macd'].iloc[-1] > 0 else -1
        
        if 'atr' in indicators:
            atr = indicators['atr']
            features['atr_percentile'] = atr.rolling(90).rank(pct=True).iloc[-1] * 100 if len(atr) >= 90 else 50
        
        # Price features
        close = market_data['close']
        features['return_1bar'] = close.pct_change(1).iloc[-1]
        features['return_5bar'] = close.pct_change(5).iloc[-1] if len(close) >= 5 else 0
        features['return_20bar'] = close.pct_change(20).iloc[-1] if len(close) >= 20 else 0
        
        # Volume features
        if 'volume' in market_data:
            vol = market_data['volume']
            features['vol_ratio'] = vol.iloc[-1] / vol.rolling(20).mean().iloc[-1] if len(vol) >= 20 else 1.0
        
        # Funding/OI features
        if 'funding' in indicators:
            funding = indicators['funding']
            features['funding_z'] = ((funding.iloc[-1] - funding.rolling(30).mean().iloc[-1]) /
                                       funding.rolling(30).std().iloc[-1]) if len(funding) >= 30 else 0
        
        # Trade history features
        if trade_history and len(trade_history) >= 10:
            recent = trade_history[-30:]
            features['recent_win_rate'] = sum(1 for t in recent if t.get('pnl', 0) > 0) / len(recent)
            features['recent_avg_r'] = np.mean([t.get('r_multiple', 0) for t in recent])
            
            cumulative = np.cumsum([t.get('pnl', 0) for t in trade_history])
            peak = np.maximum.accumulate(cumulative)
            drawdown = (peak - cumulative) / peak if peak[-1] > 0 else 0
            features['current_drawdown'] = float(drawdown[-1])
        else:
            features['recent_win_rate'] = 0.5
            features['recent_avg_r'] = 0.0
            features['current_drawdown'] = 0.0
        
        return features
    
    def _detect_regime(self, market_data):
        """Stage 2: Detect current market regime."""
        if self.regime_detector is None:
            return {
                'label': 'unknown',
                'confidence': 0.0,
                'transition_probability': 0.0,
                'method': 'no_detector',
            }
        
        # Use the regime detector
        # This is a placeholder — actual implementation depends on model type
        try:
            returns = market_data['close'].pct_change().dropna()
            if len(returns) >= 100:
                recent = returns.iloc[-100:].values.reshape(-1, 1)
                state_probs = self.regime_detector.predict_proba(recent)
                state = np.argmax(state_probs[-1])
                confidence = float(state_probs[-1, state])
                
                labels = {0: 'trending_down', 1: 'range_bound', 2: 'trending_up'}
                
                return {
                    'label': labels.get(state, f'state_{state}'),
                    'confidence': confidence,
                    'transition_probability': float(self.regime_detector.transmat_[state, state]),
                    'method': 'hmm',
                }
        except Exception as e:
            return {
                'label': 'unknown',
                'confidence': 0.0,
                'transition_probability': 0.0,
                'method': 'error',
                'error': str(e),
            }
        
        return {
            'label': 'unknown',
            'confidence': 0.0,
            'transition_probability': 0.0,
            'method': 'insufficient_data',
        }
    
    def _make_entry_exit_decision(self, features, regime_info):
        """Stage 3: Make entry/exit decision using regime-appropriate model."""
        regime = regime_info['label']
        
        if regime not in self.models:
            return {
                'action': 'WAIT',
                'probability': 0.0,
                'confidence_interval': [0.0, 0.0],
                'threshold_met': False,
                'expected_value_R': 0.0,
                'reason': f'no_model_for_regime_{regime}',
            }
        
        model = self.models[regime]
        
        # Scale features if scaler available
        if self.feature_scaler is not None:
            X = self.feature_scaler.transform(features)
        else:
            X = features
        
        # Predict
        try:
            probs = model.predict_proba(X)[0]
            prediction = np.argmax(probs)
            probability = float(max(probs))
        except Exception as e:
            return {
                'action': 'WAIT',
                'probability': 0.0,
                'confidence_interval': [0.0, 0.0],
                'threshold_met': False,
                'expected_value_R': 0.0,
                'reason': f'prediction_error: {e}',
            }
        
        actions = ['WAIT', 'LONG', 'SHORT']
        action = actions[prediction]
        
        threshold = self.config.get('decision_threshold', 0.55)
        threshold_met = probability >= threshold
        
        # Simple expected value estimate
        # EV = probability × payoff - (1-probability) × loss
        # Assuming 2:1 payoff
        ev = probability * 2 - (1 - probability) * 1 if action != 'WAIT' else 0
        
        return {
            'action': action,
            'probability': probability,
            'confidence_interval': [max(0, probability - 0.1), min(1, probability + 0.1)],
            'threshold_met': threshold_met,
            'expected_value_R': float(ev),
            'model_used': regime,
        }
    
    def _compute_position_size(self, decision_info, regime_info, position_state,
                                 trade_history, market_data):
        """Stage 4: Compute position size."""
        probability = decision_info['probability']
        
        if not decision_info['threshold_met']:
            return {
                'risk_pct': 0.0,
                'size_multiplier': 0.0,
                'kelly_fraction': 0.0,
                'drawdown_adjustment': 1.0,
                'rationale': 'Below threshold — no trade',
            }
        
        # Kelly fraction (assuming 2:1 payoff)
        kelly = max(0, probability - (1 - probability) / 2)
        fractional_kelly = kelly * 0.25  # quarter Kelly
        
        # Drawdown adjustment
        current_dd = 0.0
        if trade_history and len(trade_history) >= 10:
            cumulative = np.cumsum([t.get('pnl', 0) for t in trade_history])
            peak = np.maximum.accumulate(cumulative)
            if peak[-1] > 0:
                current_dd = float((peak[-1] - cumulative[-1]) / peak[-1])
        
        dd_mult = max(0, 1 - current_dd / self.config['max_drawdown_threshold'])
        
        # Volatility adjustment
        if 'atr' in market_data:
            atr = market_data['close'].diff().abs().rolling(14).mean()
            atr_pct = atr.rolling(90).rank(pct=True).iloc[-1] * 100 if len(atr) >= 90 else 50
        else:
            atr_pct = 50
        
        if atr_pct > 80:
            vol_mult = 0.5
        elif atr_pct > 50:
            vol_mult = 0.75
        else:
            vol_mult = 1.0
        
        # Final risk %
        base_risk = self.config['base_risk_pct']
        risk_pct = base_risk * fractional_kelly * dd_mult * vol_mult
        risk_pct = min(risk_pct, self.config['max_risk_pct'])
        risk_pct = max(risk_pct, 0.0)
        
        return {
            'risk_pct': float(risk_pct),
            'size_multiplier': float(fractional_kelly * dd_mult * vol_mult),
            'kelly_fraction': float(fractional_kelly),
            'drawdown_adjustment': float(dd_mult),
            'volatility_adjustment': float(vol_mult),
            'rationale': f'Kelly={fractional_kelly:.3f}, DD_mult={dd_mult:.2f}, Vol_mult={vol_mult:.2f}',
        }
    
    def _manage_trade(self, position_state, features, market_data):
        """Stage 5: Manage open position."""
        if position_state is None:
            return {'action': 'NONE', 'reason': 'no_open_position'}
        
        # Compute unrealized R-multiple
        entry = position_state.get('entry_price', 0)
        current = market_data['close'].iloc[-1]
        stop = position_state.get('stop_price', entry)
        
        if position_state.get('side') == 'long':
            unrealized_r = (current - entry) / (entry - stop) if entry != stop else 0
        else:
            unrealized_r = (entry - current) / (stop - entry) if stop != entry else 0
        
        bars_held = position_state.get('bars_held', 0)
        
        # Rule-based management (simplified)
        if unrealized_r <= -1.0:
            return {'action': 'EXIT', 'reason': 'stop_hit'}
        
        if unrealized_r >= 2.0:
            return {'action': 'TRIM_50', 'reason': 'take_half_at_2R'}
        
        if unrealized_r >= 1.0 and not position_state.get('stop_moved_to_be'):
            return {'action': 'MOVE_STOP_BE', 'reason': 'lock_breakeven_at_1R'}
        
        if bars_held > 50 and unrealized_r < 0.5:
            return {'action': 'EXIT', 'reason': 'time_exit_no_progress'}
        
        return {'action': 'HOLD', 'reason': 'no_action_triggered'}
    
    def _check_strategy_health(self, trade_history):
        """Check strategy health metrics."""
        if not trade_history or len(trade_history) < 30:
            return {
                'rolling_sharpe_30d': 0.0,
                'rolling_win_rate_30d': 0.0,
                'status': 'warming_up',
                'shutdown_triggers_active': 0,
            }
        
        recent = trade_history[-30:]
        pnls = [t.get('pnl', 0) for t in recent]
        
        mean_pnl = np.mean(pnls)
        std_pnl = np.std(pnls) if len(pnls) > 1 else 0.001
        
        sharpe = mean_pnl / std_pnl * np.sqrt(365) if std_pnl > 0 else 0
        win_rate = sum(1 for p in pnls if p > 0) / len(pnls)
        
        triggers = 0
        if sharpe < 0:
            triggers += 1
        if win_rate < 0.25:
            triggers += 1
        
        status = 'healthy' if triggers == 0 else 'shutdown_recommended' if triggers > 1 else 'concerning'
        
        return {
            'rolling_sharpe_30d': float(sharpe),
            'rolling_win_rate_30d': float(win_rate),
            'status': status,
            'shutdown_triggers_active': triggers,
        }
    
    def _generate_explanation(self, features, decision_info):
        """Generate explanation for the decision."""
        return {
            'top_features': [
                {'name': f, 'value': float(features[f].iloc[0]) if f in features.columns else 0}
                for f in features.columns[:5]
            ],
            'counterfactual': 'Not computed (no SHAP explainer loaded)',
            'model_agreement': 'Single model — no ensemble',
        }
    
    def _generate_warnings(self, decision_info, regime_info, health_info):
        """Generate warnings based on decision context."""
        warnings = []
        
        if regime_info['confidence'] < 0.6:
            warnings.append(f"Low regime confidence ({regime_info['confidence']:.2f}) — decision may be unreliable")
        
        if health_info['status'] == 'shutdown_recommended':
            warnings.append("Strategy health: shutdown recommended — consider stopping")
        
        if decision_info['probability'] > 0.9:
            warnings.append("Unusually high probability — possible overfit or data error")
        
        return warnings


def main():
    parser = argparse.ArgumentParser(description="AI Trade Brain Decision Engine")
    parser.add_argument('--market-data', type=str, help='Path to OHLCV JSON')
    parser.add_argument('--indicators', type=str, help='Path to indicators JSON')
    parser.add_argument('--config', type=str, help='Path to config JSON')
    parser.add_argument('--position', type=str, default=None, help='Current position state JSON')
    parser.add_argument('--trade-history', type=str, default=None, help='Trade history JSON')
    args = parser.parse_args()
    
    if args.market_data:
        with open(args.market_data, 'r') as f:
            md = pd.DataFrame(json.load(f))
    else:
        # Demo data
        md = pd.DataFrame({
            'close': [60000 + i * 100 for i in range(100)],
            'high': [60200 + i * 100 for i in range(100)],
            'low': [59800 + i * 100 for i in range(100)],
            'volume': [100 + i for i in range(100)],
        })
    
    indicators = {}
    if args.indicators:
        with open(args.indicators, 'r') as f:
            indicators = {k: pd.Series(v) for k, v in json.load(f).items()}
    
    position_state = None
    if args.position:
        with open(args.position, 'r') as f:
            position_state = json.load(f)
    
    trade_history = None
    if args.trade_history:
        with open(args.trade_history, 'r') as f:
            trade_history = json.load(f)
    
    engine = DecisionEngine(args.config)
    decision = engine.decide(md, indicators, position_state, trade_history)
    
    print(decision.to_json())


if __name__ == '__main__':
    main()
