# 03 — Entry/Exit Decision Models

This file covers the core prediction layer of the AI Trade Brain: the models that take engineered features (including regime) and produce LONG/SHORT/WAIT decisions with calibrated probabilities.

## Table of Contents

1. Problem Formulation: Classification vs Regression
2. Classical ML Models
3. Deep Learning Models
4. Handling Class Imbalance
5. Probability Calibration
6. Decision Threshold Optimization
7. Ensemble Methods
8. Walk-Forward Validation Protocol

---

## 1. Problem Formulation: Classification vs Regression

Two formulations of the trading prediction problem:

### Classification: predict direction

```
Input: features at bar t
Output: class label (LONG / SHORT / WAIT)
Loss: cross-entropy
```

**Pros:** Direct, interpretable, matches the trading decision.
**Cons:** Does not capture the magnitude of expected return.

### Regression: predict expected return

```
Input: features at bar t
Output: expected return over horizon H
Loss: MSE or quantile loss
```

**Pros:** Captures magnitude, allows for ranking trades by expected return.
**Cons:** Noisy target, harder to convert to a binary decision.

### Hybrid: predict direction + magnitude

The AI Trade Brain uses classification for the action (LONG/SHORT/WAIT) and regression for the position size (which depends on expected magnitude). This separation is cleaner than multi-task learning.

### The WAIT class

The WAIT class is critical. Most bars are WAIT (no edge). The model should predict WAIT ~70-80% of the time. If it predicts LONG/SHORT too often, it is overfitting to noise.

To enforce this, the WAIT class is oversampled during training (or LONG/SHORT classes are weighted higher) to balance the natural imbalance.

---

## 2. Classical ML Models

### Logistic Regression (interpretable baseline)

```python
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

def train_logistic_regression(X_train, y_train):
    """Train a logistic regression baseline.
    
    Pros: Fast, interpretable, well-calibrated out of the box.
    Cons: Linear only — cannot capture interactions.
    """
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
```

**Why use it:** Logistic Regression is the calibration baseline. Its probabilities are well-calibrated out of the box (unlike RF or XGBoost). Use it to verify that more complex models actually add value.

### Random Forest

```python
from sklearn.ensemble import RandomForestClassifier

def train_random_forest(X_train, y_train, n_estimators=300):
    """Train a Random Forest classifier.
    
    Pros: Handles non-linearities, robust to outliers, built-in feature importance.
    Cons: Probabilities need calibration (RF tends to push toward 0.5).
    """
    model = RandomForestClassifier(
        n_estimators=n_estimators,
        max_depth=8,                # limit depth to prevent overfit
        min_samples_leaf=50,        # require 50 samples per leaf
        max_features='sqrt',        # use sqrt(n_features) per tree
        class_weight='balanced',
        random_state=42,
        n_jobs=-1
    )
    
    model.fit(X_train, y_train)
    
    return model
```

**Hyperparameter rationale:**
- `max_depth=8` — limits tree depth; deeper trees overfit
- `min_samples_leaf=50` — prevents the tree from learning individual noisy samples
- `max_features='sqrt'` — decorrelates trees (standard RF practice)

### Gradient Boosting (XGBoost/LightGBM)

```python
import xgboost as xgb

def train_xgboost(X_train, y_train, X_val=None, y_val=None):
    """Train an XGBoost classifier.
    
    Pros: Often the best-performing tabular model.
    Cons: More hyperparameters to tune, can overfit if not careful.
    """
    # Encode labels (XGBoost requires 0-indexed integer labels)
    label_map = {'WAIT': 0, 'LONG': 1, 'SHORT': 2}
    y_train_enc = y_train.map(label_map)
    
    model = xgb.XGBClassifier(
        n_estimators=500,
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
    
    if X_val is not None:
        y_val_enc = y_val.map(label_map)
        model.fit(
            X_train, y_train_enc,
            eval_set=[(X_val, y_val_enc)],
            early_stopping_rounds=50,
            verbose=False
        )
    else:
        model.fit(X_train, y_train_enc)
    
    return model, label_map
```

**Why XGBoost wins:** Gradient boosting builds trees sequentially, each correcting the errors of the previous. This is more powerful than RF's parallel trees. With proper regularization (`min_child_weight`, `gamma`, `subsample`), it generalizes well.

---

## 3. Deep Learning Models

### Multi-Layer Perceptron (MLP)

```python
import tensorflow as tf
from tensorflow.keras import layers, models

def train_mlp(X_train, y_train, X_val, y_val, input_dim):
    """Train a simple MLP for tabular features.
    
    Use when: you have many features and want to capture interactions.
    """
    model = models.Sequential([
        layers.Input(shape=(input_dim,)),
        layers.Dense(128, activation='relu'),
        layers.BatchNormalization(),
        layers.Dropout(0.3),
        layers.Dense(64, activation='relu'),
        layers.BatchNormalization(),
        layers.Dropout(0.3),
        layers.Dense(32, activation='relu'),
        layers.Dense(3, activation='softmax')  # 3 classes: WAIT, LONG, SHORT
    ])
    
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
        loss='sparse_categorical_crossentropy',
        metrics=['accuracy']
    )
    
    # Class weights for imbalance
    class_weights = compute_class_weights(y_train)
    
    early_stopping = tf.keras.callbacks.EarlyStopping(
        monitor='val_loss', patience=20, restore_best_weights=True
    )
    
    history = model.fit(
        X_train, y_train,
        validation_data=(X_val, y_val),
        epochs=200,
        batch_size=256,
        class_weight=class_weights,
        callbacks=[early_stopping],
        verbose=0
    )
    
    return model


def compute_class_weights(y):
    """Compute class weights for imbalanced data."""
    from sklearn.utils.class_weight import compute_class_weight
    classes = np.unique(y)
    weights = compute_class_weight('balanced', classes=classes, y=y)
    return dict(zip(classes, weights))
```

### LSTM for Sequence Features

```python
def train_lstm(X_train_seq, y_train, X_val_seq, y_val, seq_length=20, n_features=30):
    """Train an LSTM for sequence features.
    
    Use when: you want the model to learn temporal dependencies
    (e.g., the last 20 bars' features as a sequence).
    
    X_train_seq shape: (samples, seq_length, n_features)
    """
    model = models.Sequential([
        layers.Input(shape=(seq_length, n_features)),
        layers.LSTM(64, return_sequences=True),
        layers.Dropout(0.3),
        layers.LSTM(32),
        layers.Dropout(0.3),
        layers.Dense(16, activation='relu'),
        layers.Dense(3, activation='softmax')
    ])
    
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
        loss='sparse_categorical_crossentropy',
        metrics=['accuracy']
    )
    
    early_stopping = tf.keras.callbacks.EarlyStopping(
        monitor='val_loss', patience=15, restore_best_weights=True
    )
    
    model.fit(
        X_train_seq, y_train,
        validation_data=(X_val_seq, y_val),
        epochs=100,
        batch_size=128,
        callbacks=[early_stopping],
        verbose=0
    )
    
    return model


def create_sequences(features, labels, seq_length=20):
    """Convert tabular features to sequences for LSTM."""
    X_seq, y_seq = [], []
    
    for i in range(seq_length, len(features)):
        X_seq.append(features.iloc[i-seq_length:i].values)
        y_seq.append(labels.iloc[i])
    
    return np.array(X_seq), np.array(y_seq)
```

### Transformer for Multi-Timeframe Attention

For advanced use: a Transformer that attends across multiple timeframes simultaneously.

```python
def train_transformer(X_train, y_train, X_val, y_val, n_features=30):
    """Train a Transformer encoder for trading decisions."""
    
    inputs = layers.Input(shape=(None, n_features))
    
    # Positional encoding
    positions = layers.Range(start=0, limit=20, delta=1)(tf.zeros_like(inputs)[:, :, 0:1])
    encoded = inputs + tf.cast(positions, inputs.dtype)
    
    # Transformer encoder
    x = layers.MultiHeadAttention(num_heads=4, key_dim=32)(encoded, encoded)
    x = layers.Dropout(0.1)(x)
    x = layers.LayerNormalization()(x + encoded)
    
    x = layers.Dense(64, activation='relu')(x)
    x = layers.GlobalAveragePooling1D()(x)
    x = layers.Dropout(0.3)(x)
    outputs = layers.Dense(3, activation='softmax')(x)
    
    model = models.Model(inputs, outputs)
    model.compile(
        optimizer='adam',
        loss='sparse_categorical_crossentropy',
        metrics=['accuracy']
    )
    
    return model
```

**When to use Transformer:** When you have multi-timeframe data (e.g., 1H, 4H, 1D features concatenated) and want the model to learn which timeframe to attend to in different regimes. Overkill for single-timeframe setups.

---

## 4. Handling Class Imbalance

Trading data is severely imbalanced: most bars are WAIT (no edge). The model trained on raw data will predict WAIT ~95% of the time, missing all trade opportunities.

### Class weights

```python
from sklearn.utils.class_weight import compute_class_weight

def get_class_weights(y):
    """Compute balanced class weights."""
    classes = np.unique(y)
    weights = compute_class_weight('balanced', classes=classes, y=y)
    return dict(zip(classes, weights))

# Usage:
class_weights = get_class_weights(y_train)
# e.g., {0: 0.4, 1: 5.2, 2: 5.1} — LONG and SHORT are upweighted

model.fit(X_train, y_train, class_weight=class_weights)
```

### SMOTE (Synthetic Minority Oversampling)

```python
from imblearn.over_sampling import SMOTE

def oversample_with_smote(X, y):
    """Oversample minority classes using SMOTE.
    
    Warning: SMOTE can create unrealistic synthetic samples in trading data.
    Use with caution and validate carefully.
    """
    smote = SMOTE(random_state=42, k_neighbors=5)
    X_resampled, y_resampled = smote.fit_resample(X, y)
    return X_resampled, y_resampled
```

**Warning:** SMOTE in trading is risky. Synthetic samples may not represent real market behavior. Prefer class weights or focal loss.

### Focal Loss (for XGBoost)

```python
def train_xgboost_focal(X_train, y_train):
    """Train XGBoost with focal loss for severe imbalance."""
    
    model = xgb.XGBClassifier(
        n_estimators=500,
        max_depth=6,
        learning_rate=0.05,
        objective='multi:softprob',
        num_class=3,
        # Focal loss parameters (requires custom objective)
        # alpha: weighting factor for rare classes
        # gamma: focusing parameter (higher = more focus on hard examples)
        random_state=42
    )
    
    # XGBoost doesn't have built-in focal loss; use sample weights as approximation
    sample_weights = np.where(y_train == 0, 1.0, 5.0)  # upweight LONG/SHORT
    model.fit(X_train, y_train, sample_weight=sample_weights)
    
    return model
```

---

## 5. Probability Calibration

Most ML models (especially RF and XGBoost) produce uncalibrated probabilities. An RF that says "80% probability" might be right only 60% of the time. This is fatal for trading — position sizing depends on accurate probabilities.

### Platt scaling (for binary or one-vs-rest)

```python
from sklearn.calibration import CalibratedClassifierCV

def calibrate_model(model, X_val, y_val):
    """Calibrate model probabilities using Platt scaling.
    
    Wraps the model in a sigmoid-calibrated version.
    """
    calibrated = CalibratedClassifierCV(model, method='sigmoid', cv='prefit')
    calibrated.fit(X_val, y_val)
    
    return calibrated
```

### Isotonic regression (more flexible)

```python
def calibrate_isotonic(model, X_val, y_val):
    """Calibrate using isotonic regression (non-parametric)."""
    calibrated = CalibratedClassifierCV(model, method='isotonic', cv='prefit')
    calibrated.fit(X_val, y_val)
    
    return calibrated
```

### Calibration check

```python
from sklearn.calibration import calibration_curve

def check_calibration(model, X_test, y_test, class_idx=1):
    """Plot calibration curve for a class."""
    import matplotlib.pyplot as plt
    
    probs = model.predict_proba(X_test)[:, class_idx]
    true_probs = (y_test == class_idx).astype(int)
    
    fraction_pos, mean_predicted = calibration_curve(true_probs, probs, n_bins=10)
    
    fig, ax = plt.subplots()
    ax.plot([0, 1], [0, 1], 'k--', label='Perfectly calibrated')
    ax.plot(mean_predicted, fraction_pos, 's-', label='Model')
    ax.set_xlabel('Predicted probability')
    ax.set_ylabel('True probability')
    ax.legend()
    ax.set_title('Calibration Curve')
    
    return fig
```

**Calibration rule:** Always calibrate. An uncalibrated RF with "80% probability" predictions is dangerous. A calibrated RF with "55% probability" predictions (when true rate is 55%) is safe to use in position sizing.

---

## 6. Decision Threshold Optimization

The default threshold (0.5 for binary, argmax for multi-class) is rarely optimal for trading. The right threshold maximizes expectancy, not accuracy.

### Expected value optimization

```python
def optimize_threshold(model, X_val, y_val, payoffs=(1.0, 1.0, -1.0)):
    """Find decision threshold that maximizes expectancy.
    
    payoffs: (long_win, short_win, loss) in R-multiples
    """
    probs = model.predict_proba(X_val)
    
    best_threshold = 0.5
    best_ev = -float('inf')
    
    for threshold in np.arange(0.3, 0.9, 0.01):
        # Apply threshold
        decisions = []
        for p in probs:
            if p[1] > threshold:  # LONG
                decisions.append(1)
            elif p[2] > threshold:  # SHORT
                decisions.append(-1)
            else:
                decisions.append(0)  # WAIT
        
        # Compute expectancy
        ev = compute_expectancy(decisions, y_val, payoffs)
        
        if ev > best_ev:
            best_ev = ev
            best_threshold = threshold
    
    return best_threshold, best_ev


def compute_expectancy(decisions, true_labels, payoffs):
    """Compute expectancy given decisions and true labels."""
    long_win, short_win, loss = payoffs
    total = 0
    n_trades = 0
    
    for decision, true in zip(decisions, true_labels):
        if decision == 1:  # LONG
            n_trades += 1
            if true == 1:  # LONG was correct
                total += long_win
            else:
                total += loss
        elif decision == -1:  # SHORT
            n_trades += 1
            if true == 2:  # SHORT was correct
                total += short_win
            else:
                total += loss
    
    return total / n_trades if n_trades > 0 else 0
```

---

## 7. Ensemble Methods

A single model has mode collapse risk. Use an ensemble of diverse models and require agreement.

### Voting ensemble

```python
from sklearn.ensemble import VotingClassifier

def build_ensemble(X_train, y_train):
    """Build a voting ensemble of diverse models."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import RandomForestClassifier
    import xgboost as xgb
    
    lr = LogisticRegression(max_iter=1000, class_weight='balanced', random_state=42)
    rf = RandomForestClassifier(n_estimators=300, max_depth=8, class_weight='balanced',
                                 random_state=42, n_jobs=-1)
    xgb_clf = xgb.XGBClassifier(n_estimators=300, max_depth=6, learning_rate=0.05,
                                random_state=42, n_jobs=-1)
    
    ensemble = VotingClassifier(
        estimators=[('lr', lr), ('rf', rf), ('xgb', xgb_clf)],
        voting='soft',  # use probabilities, not hard votes
        weights=[1, 2, 2]  # XGB and RF weighted higher
    )
    
    ensemble.fit(X_train, y_train)
    
    return ensemble
```

### Agreement filter

```python
def ensemble_decision_with_agreement(models, X, min_agreement=0.7):
    """Require model agreement before making a decision.
    
    models: list of trained models
    min_agreement: minimum fraction of models agreeing on action
    """
    predictions = []
    probabilities = []
    
    for model in models:
        probs = model.predict_proba(X)
        predictions.append(np.argmax(probs, axis=1))
        probabilities.append(probs)
    
    # Check agreement
    predictions = np.array(predictions)
    votes_for_each = np.apply_along_axis(
        lambda x: np.bincount(x, minlength=3), 0, predictions
    )
    agreement = votes_for_each.max(axis=0) / len(models)
    
    # Final decision: only act if agreement threshold met
    final_action = votes_for_each.argmax(axis=0)
    final_action[agreement < min_agreement] = 0  # default to WAIT if no agreement
    
    # Average probability across models
    avg_probs = np.mean(probabilities, axis=0)
    
    return final_action, avg_probs, agreement
```

---

## 8. Walk-Forward Validation Protocol

Standard K-fold CV leaks future data into training. For time series, use walk-forward (also called "rolling origin" or "expanding window") validation.

```python
from sklearn.model_selection import TimeSeriesSplit

def walk_forward_validation(X, y, model_fn, n_splits=5, gap=10):
    """Walk-forward validation with purged splits.
    
    Args:
        X: features DataFrame
        y: labels Series
        model_fn: function that returns a fresh model
        n_splits: number of CV splits
        gap: bars between train and test (to prevent label leakage)
    """
    tscv = TimeSeriesSplit(n_splits=n_splits, gap=gap)
    
    results = []
    
    for fold, (train_idx, test_idx) in enumerate(tscv.split(X)):
        X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
        
        # Train fresh model
        model = model_fn()
        model.fit(X_train, y_train)
        
        # Evaluate
        probs = model.predict_proba(X_test)
        preds = model.predict(X_test)
        
        accuracy = (preds == y_test).mean()
        
        # Calibration check
        from sklearn.calibration import calibration_curve
        # ... compute Brier score, log loss, etc.
        
        results.append({
            'fold': fold,
            'train_size': len(train_idx),
            'test_size': len(test_idx),
            'accuracy': accuracy,
            'train_period': (X_train.index[0], X_train.index[-1]),
            'test_period': (X_test.index[0], X_test.index[-1]),
        })
        
        print(f"Fold {fold}: train={len(train_idx)}, test={len(test_idx)}, acc={accuracy:.3f}")
    
    return results
```

### Purged K-fold (advanced)

For overlapping labels (e.g., 5-bar forward returns), use purged K-fold to prevent leakage:

```python
def purged_kfold_indices(n, k=5, purge_size=10):
    """Generate purged K-fold indices.
    
    The 'purge' removes `purge_size` bars after each training set
    to prevent label overlap with the test set.
    """
    fold_size = n // k
    indices = np.arange(n)
    
    folds = []
    for i in range(k):
        test_start = i * fold_size
        test_end = (i + 1) * fold_size if i < k - 1 else n
        
        test_idx = indices[test_start:test_end]
        train_idx = np.concatenate([
            indices[:max(0, test_start - purge_size)],
            indices[test_end + purge_size:]
        ])
        
        folds.append((train_idx, test_idx))
    
    return folds
```

---

## Final notes

The entry/exit model is the heart of the AI Trade Brain. Without proper calibration and walk-forward validation, the model's "probabilities" are meaningless numbers, not actionable intelligence.

The next file (`references/04-position-sizing-models.md`) covers how to convert these probabilities into position sizes — the second stage of the decision pipeline.
