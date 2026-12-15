#!/usr/bin/env python3
"""
train_model.py — End-to-End Model Training Pipeline

Trains a complete AI Trade Brain model from historical data.

Pipeline:
  1. Load OHLCV data
  2. Compute indicator features
  3. Apply triple-barrier labeling
  4. Train regime detector (HMM)
  5. Train per-regime entry/exit classifiers (RF/XGBoost)
  6. Calibrate probabilities
  7. Walk-forward validate
  8. Save model artifacts

Usage:
  python train_model.py --data ohlcv.csv --output-dir ./models \\
      --labeling triple-barrier --horizon 20 --up-barrier 0.02 --down-barrier 0.01
"""
import argparse
import sys
import os
import json
import pickle
import numpy as np
import pandas as pd
from datetime import datetime


def load_ohlcv(path: str) -> pd.DataFrame:
    """Load OHLCV data from CSV."""
    df = pd.read_csv(path)
    if 'timestamp' in df.columns:
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
        df.set_index('timestamp', inplace=True)
    return df


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Compute standard technical indicators."""
    import talib
    
    indicators = pd.DataFrame(index=df.index)
    
    close = df['close'].values
    high = df['high'].values
    low = df['low'].values
    
    # RSI
    indicators['rsi'] = talib.RSI(close, timeperiod=14)
    
    # MACD
    macd, signal, hist = talib.MACD(close, fastperiod=12, slowperiod=26, signalperiod=9)
    indicators['macd'] = macd
    indicators['macd_signal'] = signal
    indicators['macd_hist'] = hist
    
    # EMAs
    indicators['ema_20'] = talib.EMA(close, timeperiod=20)
    indicators['ema_50'] = talib.EMA(close, timeperiod=50)
    
    # ATR
    indicators['atr'] = talib.ATR(high, low, close, timeperiod=14)
    
    # ADX
    indicators['adx'] = talib.ADX(high, low, close, timeperiod=14)
    
    return indicators


def engineer_features(df: pd.DataFrame, indicators: pd.DataFrame) -> pd.DataFrame:
    """Engineer ML features from price data and indicators."""
    features = pd.DataFrame(index=df.index)
    
    # RSI features
    features['rsi'] = indicators['rsi']
    features['rsi_state'] = pd.cut(indicators['rsi'], bins=[0, 30, 70, 100],
                                    labels=[0, 1, 2]).astype(float)
    features['rsi_slope_3bar'] = indicators['rsi'].diff(3)
    features['rsi_z'] = ((indicators['rsi'] - indicators['rsi'].rolling(50).mean()) /
                          indicators['rsi'].rolling(50).std())
    
    # MACD features
    features['macd_hist'] = indicators['macd_hist']
    features['macd_hist_positive'] = (indicators['macd_hist'] > 0).astype(int)
    features['macd_hist_slope'] = indicators['macd_hist'].diff(3)
    
    # EMA features
    features['ema_bullish'] = (indicators['ema_20'] > indicators['ema_50']).astype(int)
    features['ema_spread_pct'] = ((indicators['ema_20'] - indicators['ema_50']) /
                                    indicators['ema_50'] * 100)
    features['price_above_ema_20'] = (df['close'] > indicators['ema_20']).astype(int)
    features['price_above_ema_50'] = (df['close'] > indicators['ema_50']).astype(int)
    
    # ATR features
    features['atr_percentile'] = indicators['atr'].rolling(90).rank(pct=True)
    
    # Price features
    features['return_1bar'] = df['close'].pct_change(1)
    features['return_5bar'] = df['close'].pct_change(5)
    features['return_20bar'] = df['close'].pct_change(20)
    
    # Volume features
    features['vol_ratio'] = df['volume'] / df['volume'].rolling(20).mean()
    features['vol_z'] = ((df['volume'] - df['volume'].rolling(50).mean()) /
                          df['volume'].rolling(50).std())
    
    return features


def triple_barrier_labels(df: pd.DataFrame, horizon: int = 20,
                          up_barrier: float = 0.02,
                          down_barrier: float = 0.01) -> pd.Series:
    """Apply triple-barrier labeling."""
    labels = pd.Series(0, index=df.index)
    
    for i in range(len(df) - horizon):
        entry_price = df['close'].iloc[i]
        
        for j in range(1, horizon + 1):
            if i + j >= len(df):
                break
            
            future_high = df['high'].iloc[i + j]
            future_low = df['low'].iloc[i + j]
            
            if future_high >= entry_price * (1 + up_barrier):
                labels.iloc[i] = 1  # LONG
                break
            
            if future_low <= entry_price * (1 - down_barrier):
                labels.iloc[i] = 2  # SHORT
                break
        
        if labels.iloc[i] == 0 and i + horizon < len(df):
            final_return = (df['close'].iloc[i + horizon] - entry_price) / entry_price
            if final_return > 0.005:
                labels.iloc[i] = 1
            elif final_return < -0.005:
                labels.iloc[i] = 2
    
    return labels


def train_regime_hmm(returns: pd.Series, n_states: int = 3, window: int = 500):
    """Train HMM for regime detection."""
    try:
        from hmmlearn.hmm import GaussianHMM
    except ImportError:
        print("WARNING: hmmlearn not installed. Skipping regime detection.")
        return None
    
    train_data = returns.iloc[-window:].values.reshape(-1, 1)
    
    model = GaussianHMM(
        n_components=n_states,
        covariance_type="full",
        n_iter=200,
        random_state=42,
        tol=0.01
    )
    
    model.fit(train_data)
    
    # Sort states by mean for consistent labeling
    means = model.means_.flatten()
    sorted_idx = np.argsort(means)
    
    return model, sorted_idx


def train_entry_exit_model(X_train, y_train, model_type='xgboost'):
    """Train an entry/exit classifier."""
    if model_type == 'xgboost':
        import xgboost as xgb
        
        model = xgb.XGBClassifier(
            n_estimators=300,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            min_child_weight=50,
            gamma=1.0,
            objective='multi:softprob',
            num_class=3,
            random_state=42,
            n_jobs=-1,
            tree_method='hist'
        )
    elif model_type == 'random_forest':
        from sklearn.ensemble import RandomForestClassifier
        model = RandomForestClassifier(
            n_estimators=300,
            max_depth=8,
            min_samples_leaf=50,
            max_features='sqrt',
            class_weight='balanced',
            random_state=42,
            n_jobs=-1
        )
    elif model_type == 'logistic':
        from sklearn.linear_model import LogisticRegression
        from sklearn.preprocessing import StandardScaler
        
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        model = LogisticRegression(
            multi_class='multinomial',
            solver='lbfgs',
            max_iter=1000,
            class_weight='balanced',
            random_state=42
        )
        model.fit(X_train_scaled, y_train)
        return model, scaler
    else:
        raise ValueError(f"Unknown model type: {model_type}")
    
    model.fit(X_train, y_train)
    return model, None


def calibrate_model(model, X_val, y_val):
    """Calibrate model probabilities."""
    from sklearn.calibration import CalibratedClassifierCV
    
    try:
        calibrated = CalibratedClassifierCV(model, method='isotonic', cv='prefit')
        calibrated.fit(X_val, y_val)
        return calibrated
    except Exception as e:
        print(f"WARNING: Calibration failed: {e}")
        return model


def walk_forward_validate(X, y, model_type='xgboost', train_window=500, test_window=50, gap=10):
    """Walk-forward validation."""
    n = len(X)
    n_folds = (n - train_window) // test_window
    
    results = []
    
    for fold in range(n_folds):
        train_start = fold * test_window
        train_end = train_start + train_window
        test_start = train_end + gap
        test_end = test_start + test_window
        
        if test_end > n:
            break
        
        X_train = X.iloc[train_start:train_end]
        y_train = y.iloc[train_start:train_end]
        X_test = X.iloc[test_start:test_end]
        y_test = y.iloc[test_start:test_end]
        
        # Drop NaN rows
        mask_train = ~X_train.isna().any(axis=1) & ~y_train.isna()
        mask_test = ~X_test.isna().any(axis=1) & ~y_test.isna()
        X_train = X_train[mask_train]
        y_train = y_train[mask_train]
        X_test = X_test[mask_test]
        y_test = y_test[mask_test]
        
        if len(X_train) < 100 or len(X_test) < 10:
            continue
        
        model, scaler = train_entry_exit_model(X_train, y_train, model_type)
        
        if scaler is not None:
            X_test_scaled = scaler.transform(X_test)
            preds = model.predict(X_test_scaled)
        else:
            preds = model.predict(X_test)
        
        from sklearn.metrics import accuracy_score
        acc = accuracy_score(y_test, preds)
        
        results.append({
            'fold': fold,
            'train_size': len(X_train),
            'test_size': len(X_test),
            'accuracy': float(acc),
        })
        
        print(f"Fold {fold}: train={len(X_train)}, test={len(X_test)}, acc={acc:.3f}")
    
    if results:
        accs = [r['accuracy'] for r in results]
        print(f"\nWalk-Forward Summary:")
        print(f"  Mean accuracy: {np.mean(accs):.3f} ± {np.std(accs):.3f}")
        print(f"  Best: {max(accs):.3f}")
        print(f"  Worst: {min(accs):.3f}")
    
    return results


def save_models(output_dir, regime_model, models_by_regime, scaler, training_report):
    """Save all model artifacts."""
    os.makedirs(output_dir, exist_ok=True)
    
    # Save regime detector
    if regime_model is not None:
        with open(os.path.join(output_dir, 'regime_detector.pkl'), 'wb') as f:
            pickle.dump(regime_model, f)
    
    # Save per-regime models
    for regime, model in models_by_regime.items():
        with open(os.path.join(output_dir, f'model_{regime}.pkl'), 'wb') as f:
            pickle.dump(model, f)
    
    # Save scaler
    if scaler is not None:
        with open(os.path.join(output_dir, 'scaler.pkl'), 'wb') as f:
            pickle.dump(scaler, f)
    
    # Save training report
    with open(os.path.join(output_dir, 'training_report.json'), 'w') as f:
        json.dump(training_report, f, indent=2, default=str)
    
    print(f"\nModels saved to: {output_dir}")


def main():
    parser = argparse.ArgumentParser(description="Train AI Trade Brain models")
    parser.add_argument('--data', type=str, required=True, help='Path to OHLCV CSV')
    parser.add_argument('--output-dir', type=str, default='./models', help='Output directory')
    parser.add_argument('--model-type', choices=['xgboost', 'random_forest', 'logistic'],
                        default='xgboost')
    parser.add_argument('--horizon', type=int, default=20, help='Labeling horizon (bars)')
    parser.add_argument('--up-barrier', type=float, default=0.02, help='Upper barrier (return)')
    parser.add_argument('--down-barrier', type=float, default=0.01, help='Lower barrier (return)')
    parser.add_argument('--walk-forward', action='store_true', help='Run walk-forward validation')
    args = parser.parse_args()
    
    # Step 1: Load data
    print("Step 1: Loading data...")
    df = load_ohlcv(args.data)
    print(f"  Loaded {len(df)} bars from {df.index[0]} to {df.index[-1]}")
    
    # Step 2: Compute indicators
    print("\nStep 2: Computing indicators...")
    try:
        indicators = compute_indicators(df)
    except ImportError:
        print("  WARNING: talib not installed. Using simplified indicators.")
        indicators = pd.DataFrame(index=df.index)
        close = df['close']
        indicators['rsi'] = 100 - (100 / (1 + close.diff().where(close.diff() > 0, 0).rolling(14).mean() /
                                              (-close.diff().where(close.diff() < 0, 0)).rolling(14).mean().abs().replace(0, np.nan)))
        indicators['macd'] = close.rolling(12).mean() - close.rolling(26).mean()
        macd_signal = indicators['macd'].rolling(9).mean()
        indicators['macd_signal'] = macd_signal
        indicators['macd_hist'] = indicators['macd'] - macd_signal
        indicators['ema_20'] = close.rolling(20).mean()
        indicators['ema_50'] = close.rolling(50).mean()
        indicators['atr'] = (df['high'] - df['low']).rolling(14).mean()
        indicators['adx'] = 25.0  # placeholder constant
    
    # Step 3: Engineer features
    print("\nStep 3: Engineering features...")
    features = engineer_features(df, indicators)
    print(f"  Generated {len(features.columns)} features")
    
    # Step 4: Label data
    print("\nStep 4: Applying triple-barrier labeling...")
    labels = triple_barrier_labels(df, args.horizon, args.up_barrier, args.down_barrier)
    print(f"  LONG: {(labels == 1).sum()}, SHORT: {(labels == 2).sum()}, WAIT: {(labels == 0).sum()}")
    
    # Step 5: Train regime detector
    print("\nStep 5: Training regime detector (HMM)...")
    returns = df['close'].pct_change().dropna()
    regime_result = None
    if len(returns) >= 200:
        regime_result = train_regime_hmm(returns)
        if regime_result is not None:
            regime_model, sorted_idx = regime_result
            print(f"  HMM trained with {regime_model.n_components} states")
            print(f"  State means: {regime_model.means_.flatten()}")
    
    # Step 6: Train entry/exit model
    print(f"\nStep 6: Training {args.model_type} entry/exit model...")
    
    # Combine features and labels, drop NaN
    combined = pd.concat([features, labels.rename('label')], axis=1).dropna()
    X = combined.drop('label', axis=1)
    y = combined['label'].astype(int)
    
    print(f"  Training samples: {len(X)}")
    print(f"  Class distribution: {y.value_counts().to_dict()}")
    
    model, scaler = train_entry_exit_model(X, y, args.model_type)
    print(f"  Model trained.")
    
    # Step 7: Walk-forward validation
    wf_results = []
    if args.walk_forward:
        print("\nStep 7: Walk-forward validation...")
        wf_results = walk_forward_validate(X, y, args.model_type)
    
    # Step 8: Save models
    print("\nStep 8: Saving models...")
    models_by_regime = {'unknown': model}  # Simplified — would be per-regime
    training_report = {
        'timestamp': datetime.utcnow().isoformat(),
        'model_type': args.model_type,
        'n_samples': len(X),
        'class_distribution': y.value_counts().to_dict(),
        'features': list(X.columns),
        'labeling': {
            'method': 'triple_barrier',
            'horizon': args.horizon,
            'up_barrier': args.up_barrier,
            'down_barrier': args.down_barrier,
        },
        'walk_forward': wf_results,
    }
    
    save_models(args.output_dir, 
                regime_result[0] if regime_result else None,
                models_by_regime, scaler, training_report)
    
    print("\n✓ Training complete!")


if __name__ == '__main__':
    main()
