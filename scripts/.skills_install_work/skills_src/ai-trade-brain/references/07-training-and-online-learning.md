# 07 — Model Training & Online Learning

This file covers the meta-layer: how to train models properly, validate them rigorously, and update them online as new data arrives. Without proper training and validation, even the best feature engineering and model architecture will produce overfit garbage.

## Table of Contents

1. Training Data Construction
2. Walk-Forward Training Protocol
3. Cross-Validation for Time Series
4. Hyperparameter Tuning
5. Online Learning
6. Model Monitoring in Production
7. A/B Testing Models

---

## 1. Training Data Construction

### Labeling: the triple-barrier method

The standard labeling approach (next-bar return > 0 → LONG) is naive. The triple-barrier method (Marcos López de Prado) is better:

```python
def triple_barrier_labeling(df, horizon=20, up_barrier=0.02, down_barrier=0.01):
    """Label bars using triple-barrier method.
    
    Three barriers:
    1. Upper: +up_barrier return → LONG
    2. Lower: -down_barrier return → SHORT
    3. Time: horizon bars → label based on final return
    
    Args:
        df: OHLCV DataFrame
        horizon: max bars to hold
        up_barrier: positive return threshold (e.g., 0.02 = 2%)
        down_barrier: negative return threshold (absolute, e.g., 0.01 = 1%)
    
    Returns:
        Series of labels: 1 (LONG), -1 (SHORT), 0 (WAIT/timed out)
    """
    labels = pd.Series(0, index=df.index)
    
    for i in range(len(df) - horizon):
        entry_price = df['close'].iloc[i]
        
        # Check each future bar
        for j in range(1, horizon + 1):
            if i + j >= len(df):
                break
            
            future_high = df['high'].iloc[i + j]
            future_low = df['low'].iloc[i + j]
            
            # Did we hit upper barrier?
            if future_high >= entry_price * (1 + up_barrier):
                labels.iloc[i] = 1  # LONG
                break
            
            # Did we hit lower barrier?
            if future_low <= entry_price * (1 - down_barrier):
                labels.iloc[i] = -1  # SHORT
                break
        
        # If we exited via time, label based on final return
        if labels.iloc[i] == 0 and i + horizon < len(df):
            final_return = (df['close'].iloc[i + horizon] - entry_price) / entry_price
            if final_return > 0:
                labels.iloc[i] = 1
            elif final_return < 0:
                labels.iloc[i] = -1
    
    return labels
```

### Why triple-barrier is better

- **Captures path dependency:** A bar that hit the upper barrier on bar 3 is different from one that hit it on bar 20
- **Matches trading reality:** Trades exit on stop, target, or time — not just at horizon
- **Allows asymmetric R:R:** Set up_barrier = 0.02, down_barrier = 0.01 to match a 2:1 R:R strategy

### Meta-labeling (secondary model)

After labeling with triple-barrier, train a secondary model (meta-model) that decides whether to take the trade:

```python
def train_meta_model(features, primary_predictions, actual_outcomes):
    """Train a meta-model to filter primary model predictions.
    
    Primary model: "Is this a LONG or SHORT setup?"
    Meta model: "Should we take this trade?"
    
    The meta model learns when the primary model is reliable.
    """
    # Label: did the primary prediction match the outcome?
    correct = (primary_predictions == actual_outcomes).astype(int)
    
    from sklearn.ensemble import RandomForestClassifier
    meta_model = RandomForestClassifier(
        n_estimators=200, max_depth=6, class_weight='balanced', random_state=42
    )
    meta_model.fit(features, correct)
    
    return meta_model
```

---

## 2. Walk-Forward Training Protocol

```python
import pandas as pd
import numpy as np
from sklearn.metrics import accuracy_score, log_loss

def walk_forward_train(X, y, model_factory, train_window=500, test_window=50, gap=10):
    """Walk-forward training and validation.
    
    Args:
        X: features DataFrame
        y: labels Series
        model_factory: function that returns a fresh model
        train_window: bars to use for training
        test_window: bars to test on
        gap: bars between train end and test start (purge)
    
    Returns:
        List of (model, train_period, test_period, metrics) tuples
    """
    results = []
    
    n = len(X)
    n_folds = (n - train_window) // test_window
    
    for fold in range(n_folds):
        train_start = fold * test_window
        train_end = train_start + train_window
        test_start = train_end + gap  # purge
        test_end = test_start + test_window
        
        if test_end > n:
            break
        
        X_train = X.iloc[train_start:train_end]
        y_train = y.iloc[train_start:train_end]
        X_test = X.iloc[test_start:test_end]
        y_test = y.iloc[test_start:test_end]
        
        # Train fresh model
        model = model_factory()
        model.fit(X_train, y_train)
        
        # Evaluate
        preds = model.predict(X_test)
        probs = model.predict_proba(X_test)
        
        accuracy = accuracy_score(y_test, preds)
        loss = log_loss(y_test, probs, labels=model.classes_)
        
        results.append({
            'fold': fold,
            'model': model,
            'train_period': (X_train.index[0], X_train.index[-1]),
            'test_period': (X_test.index[0], X_test.index[-1]),
            'train_size': len(X_train),
            'test_size': len(X_test),
            'accuracy': accuracy,
            'log_loss': loss,
        })
        
        print(f"Fold {fold}: acc={accuracy:.3f}, loss={loss:.3f}")
    
    return results


def summarize_walk_forward(results):
    """Summarize walk-forward results."""
    accuracies = [r['accuracy'] for r in results]
    losses = [r['log_loss'] for r in results]
    
    print(f"Walk-Forward Summary ({len(results)} folds)")
    print(f"  Accuracy:  mean={np.mean(accuracies):.3f}, std={np.std(accuracies):.3f}")
    print(f"  Log loss:  mean={np.mean(losses):.3f}, std={np.std(losses):.3f}")
    print(f"  Best fold: acc={max(accuracies):.3f}")
    print(f"  Worst fold: acc={min(accuracies):.3f}")
    
    # Stability: low std is good
    stability = 1 - np.std(accuracies) / (np.mean(accuracies) + 1e-10)
    print(f"  Stability: {stability:.3f}")
    
    return {
        'mean_accuracy': float(np.mean(accuracies)),
        'std_accuracy': float(np.std(accuracies)),
        'mean_log_loss': float(np.mean(losses)),
        'stability': float(stability),
    }
```

---

## 3. Cross-Validation for Time Series

Standard K-fold CV leaks future data. Use time-series-aware CV instead.

### Purged K-fold

```python
def purged_time_series_cv(X, y, n_splits=5, purge_size=10):
    """Purged K-fold CV for time series.
    
    The purge removes bars around the train/test boundary to prevent
    label leakage from overlapping horizons.
    """
    n = len(X)
    fold_size = n // n_splits
    indices = np.arange(n)
    
    for i in range(n_splits):
        test_start = i * fold_size
        test_end = (i + 1) * fold_size if i < n_splits - 1 else n
        
        test_idx = indices[test_start:test_end]
        
        # Purge: remove `purge_size` bars before and after test set
        train_idx = np.concatenate([
            indices[:max(0, test_start - purge_size)],
            indices[min(n, test_end + purge_size):]
        ])
        
        yield train_idx, test_idx
```

### Combinatorial Purged CV (advanced)

For more thorough validation, use combinatorial purged CV (multiple test sets per fold). See López de Prado's "Advances in Financial Machine Learning" for details.

---

## 4. Hyperparameter Tuning

### Bayesian optimization with Optuna

```python
import optuna

def tune_hyperparameters(X_train, y_train, X_val, y_val, n_trials=50):
    """Bayesian hyperparameter optimization."""
    
    def objective(trial):
        # Define hyperparameter search space
        params = {
            'n_estimators': trial.suggest_int('n_estimators', 100, 500),
            'max_depth': trial.suggest_int('max_depth', 4, 10),
            'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.3, log=True),
            'subsample': trial.suggest_float('subsample', 0.6, 1.0),
            'colsample_bytree': trial.suggest_float('colsample_bytree', 0.6, 1.0),
            'min_child_weight': trial.suggest_int('min_child_weight', 10, 100),
            'gamma': trial.suggest_float('gamma', 0, 5),
        }
        
        import xgboost as xgb
        model = xgb.XGBClassifier(
            **params,
            objective='multi:softprob',
            num_class=3,
            random_state=42,
            n_jobs=-1
        )
        
        model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)
        preds = model.predict(X_val)
        
        return accuracy_score(y_val, preds)
    
    study = optuna.create_study(direction='maximize')
    study.optimize(objective, n_trials=n_trials)
    
    print(f"Best trial: {study.best_trial.value:.3f}")
    print(f"Best params: {study.best_params}")
    
    return study.best_params
```

### Why not grid search?

Grid search is wasteful: it tries all combinations, including bad ones. Bayesian optimization (Optuna, Hyperopt) focuses on promising regions of the hyperparameter space.

---

## 5. Online Learning

Update models as new data arrives, without full retraining.

### Incremental retraining schedule

```python
class IncrementalRetrainer:
    """Retrain model on a schedule with rolling window."""
    
    def __init__(self, model_factory, retrain_every=100, window_size=2000):
        self.model_factory = model_factory
        self.retrain_every = retrain_every
        self.window_size = window_size
        
        self.model = None
        self.bars_since_retrain = 0
        self.recent_data = []
    
    def update(self, new_features, new_label):
        """Add new observation and retrain if needed."""
        self.recent_data.append((new_features, new_label))
        
        # Keep window size
        if len(self.recent_data) > self.window_size:
            self.recent_data = self.recent_data[-self.window_size:]
        
        self.bars_since_retrain += 1
        
        # Retrain if scheduled
        if self.bars_since_retrain >= self.retrain_every and len(self.recent_data) >= 200:
            self._retrain()
    
    def _retrain(self):
        """Retrain model on recent data."""
        X = pd.DataFrame([d[0] for d in self.recent_data])
        y = pd.Series([d[1] for d in self.recent_data])
        
        self.model = self.model_factory()
        self.model.fit(X, y)
        
        self.bars_since_retrain = 0
        print(f"Model retrained on {len(self.recent_data)} samples")
    
    def predict(self, features):
        """Predict using current model."""
        if self.model is None:
            return None
        return self.model.predict_proba([features])[0]
```

### SGD-based online updates

For models that support partial_fit (SGDClassifier, PassiveAggressiveClassifier):

```python
from sklearn.linear_model import SGDClassifier

class OnlineSGDModel:
    """SGD classifier with online updates."""
    
    def __init__(self, n_classes=3):
        self.model = SGDClassifier(
            loss='log_loss',  # logistic regression
            learning_rate='adaptive',
            eta0=0.01,
            random_state=42
        )
        self.classes = list(range(n_classes))
        self.initialized = False
    
    def partial_fit(self, X, y):
        """Update model with new data."""
        if not self.initialized:
            self.model.partial_fit(X, y, classes=self.classes)
            self.initialized = True
        else:
            self.model.partial_fit(X, y)
    
    def predict_proba(self, X):
        """Predict probabilities."""
        if not self.initialized:
            return np.array([[1/len(self.classes)] * len(self.classes)])
        return self.model.predict_proba(X)
```

---

## 6. Model Monitoring in Production

### Prediction drift

```python
def detect_prediction_drift(recent_predictions, baseline_predictions, threshold=0.1):
    """Detect drift in model predictions.
    
    Compares the distribution of recent predictions to a baseline.
    Significant drift indicates the model is encountering data
    different from what it was trained on.
    """
    from scipy.stats import ks_2samp
    
    # Compare distributions
    stat, p_value = ks_2samp(recent_predictions, baseline_predictions)
    
    drift = p_value < 0.05  # significant difference
    
    return {
        'drift_detected': drift,
        'ks_statistic': stat,
        'p_value': p_value,
        'threshold': threshold,
    }
```

### Feature drift

```python
def detect_feature_drift(recent_features, baseline_features):
    """Detect drift in feature distributions."""
    drift_report = {}
    
    for col in recent_features.columns:
        if col in baseline_features.columns:
            stat, p_value = ks_2samp(recent_features[col], baseline_features[col])
            drift_report[col] = {
                'drift': p_value < 0.05,
                'ks_statistic': stat,
                'p_value': p_value,
            }
    
    return drift_report
```

### Performance decay monitoring

```python
class PerformanceDecayMonitor:
    """Monitor model performance over time."""
    
    def __init__(self, baseline_accuracy, decay_threshold=0.1):
        self.baseline_accuracy = baseline_accuracy
        self.decay_threshold = decay_threshold
        self.recent_accuracy = None
    
    def update(self, recent_predictions, recent_actuals):
        """Update with recent performance."""
        from sklearn.metrics import accuracy_score
        self.recent_accuracy = accuracy_score(recent_actuals, recent_predictions)
    
    @property
    def decay_detected(self):
        """Has performance decayed significantly?"""
        if self.recent_accuracy is None:
            return False
        return (self.baseline_accuracy - self.recent_accuracy) > self.decay_threshold
    
    def get_status(self):
        return {
            'baseline_accuracy': self.baseline_accuracy,
            'current_accuracy': self.recent_accuracy,
            'decay': self.baseline_accuracy - (self.recent_accuracy or 0),
            'decay_detected': self.decay_detected,
        }
```

---

## 7. A/B Testing Models

Test new models against the production model in shadow mode before promoting.

```python
class ModelABTest:
    """A/B test between two models.
    
    Both models make predictions. Only model A (production) is traded.
    Model B (challenger) is recorded for comparison.
    """
    
    def __init__(self, model_a, model_b, min_samples=100):
        self.model_a = model_a  # production
        self.model_b = model_b  # challenger
        self.min_samples = min_samples
        
        self.predictions_a = []
        self.predictions_b = []
        self.actuals = []
    
    def record(self, features, actual):
        """Record predictions from both models."""
        pred_a = self.model_a.predict([features])[0]
        pred_b = self.model_b.predict([features])[0]
        
        self.predictions_a.append(pred_a)
        self.predictions_b.append(pred_b)
        self.actuals.append(actual)
    
    def evaluate(self):
        """Compare performance of both models."""
        from sklearn.metrics import accuracy_score
        
        if len(self.actuals) < self.min_samples:
            return {'status': 'insufficient_samples', 'count': len(self.actuals)}
        
        acc_a = accuracy_score(self.actuals, self.predictions_a)
        acc_b = accuracy_score(self.actuals, self.predictions_b)
        
        return {
            'status': 'complete',
            'samples': len(self.actuals),
            'accuracy_a': acc_a,
            'accuracy_b': acc_b,
            'difference': acc_b - acc_a,
            'recommendation': 'promote_b' if acc_b > acc_a + 0.02 else 'keep_a',
        }
```

---

## Final notes

Model training and online learning are the meta-layer of the AI Trade Brain. Without proper walk-forward validation and online monitoring, even the best feature engineering will produce overfit models that fail in production.

The next file (`references/08-explainability.md`) covers the final piece: making AI decisions interpretable so that humans can trust (or refuse) the model's recommendations.
