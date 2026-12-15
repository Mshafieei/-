# 05 — Trade Management Models: Decisions for Open Positions

This file covers the fourth stage of the AI Trade Brain pipeline: decisions for positions that are already open. While entry decisions happen once per trade, management decisions happen continuously — every bar, the model must decide whether to HOLD, ADD, TRIM, or EXIT. This is where most retail AI systems fail because they focus only on entry.

## Table of Contents

1. The Trade Management Problem
2. State Representation
3. Action Space Definition
4. Rule-Based Management (Baseline)
5. Q-Learning for Trade Management
6. Imitation Learning from Expert Trades
7. Hybrid Rule + ML Approach
8. Trailing Stop Optimization

---

## 1. The Trade Management Problem

Trade management is fundamentally different from entry prediction:

- **Entry** is a single decision at a single point in time
- **Management** is a sequence of decisions over the trade's life, each depending on the previous

This is a sequential decision problem — the natural domain of Reinforcement Learning (RL). However, RL in trading is notoriously difficult to train (sparse rewards, non-stationary environment, long episodes). The AI Trade Brain uses a hybrid approach: rule-based for hard constraints, ML for soft decisions.

---

## 2. State Representation

The state at each bar during an open trade:

```python
def build_trade_state(current_position, market_features, bar_data):
    """Build state representation for trade management.
    
    Args:
        current_position: dict with entry_price, side, size, stop, target
        market_features: current bar's features
        bar_data: current OHLCV
    
    Returns:
        State vector
    """
    state = {
        # Position state
        'side': current_position['side'],  # 'long' or 'short'
        'entry_price': current_position['entry_price'],
        'current_price': bar_data['close'],
        'unrealized_pnl_pct': compute_unrealized_pnl_pct(current_position, bar_data['close']),
        'unrealized_r_multiple': compute_unrealized_r(current_position, bar_data['close']),
        'bars_in_trade': current_position['bars_held'],
        'time_to_target': estimate_time_to_target(current_position, bar_data),
        'distance_to_stop_pct': compute_distance_to_stop(current_position, bar_data),
        'distance_to_target_pct': compute_distance_to_target(current_position, bar_data),
        
        # Market state
        'current_atr': market_features.get('atr', 0),
        'current_rsi': market_features.get('rsi', 50),
        'current_volume_ratio': market_features.get('vol_ratio', 1.0),
        'current_funding_z': market_features.get('funding_z', 0),
        'current_regime': market_features.get('regime', 'unknown'),
        
        # Position trajectory
        'max_favorable_excursion': current_position.get('mfe', 0),
        'max_adverse_excursion': current_position.get('mae', 0),
        'pnl_trajectory_slope': compute_pnl_slope(current_position),
    }
    
    return state


def compute_unrealized_r(position, current_price):
    """Compute unrealized R-multiple."""
    stop_distance = abs(position['entry_price'] - position['stop'])
    if stop_distance == 0:
        return 0.0
    
    if position['side'] == 'long':
        pnl = current_price - position['entry_price']
    else:
        pnl = position['entry_price'] - current_price
    
    return pnl / stop_distance
```

---

## 3. Action Space Definition

```python
class TradeManagementActions:
    """Available actions for trade management."""
    
    HOLD = 'hold'           # Do nothing
    ADD_25 = 'add_25'        # Add 25% to position
    ADD_50 = 'add_50'        # Add 50% to position
    TRIM_25 = 'trim_25'      # Close 25% of position
    TRIM_50 = 'trim_50'      # Close 50% of position
    TRIM_75 = 'trim_75'      # Close 75% of position
    EXIT = 'exit'            # Close entire position
    MOVE_STOP_BE = 'move_stop_be'  # Move stop to breakeven
    MOVE_STOP_TRAIL = 'move_stop_trail'  # Trail stop by ATR
    TIGHTEN_TARGET = 'tighten_target'  # Reduce target (take profit earlier)
    
    ALL_ACTIONS = [HOLD, ADD_25, ADD_50, TRIM_25, TRIM_50, TRIM_75, EXIT, 
                   MOVE_STOP_BE, MOVE_STOP_TRAIL, TIGHTEN_TARGET]
```

---

## 4. Rule-Based Management (Baseline)

Before ML, implement a rule-based baseline. This gives you a benchmark to beat.

```python
def rule_based_management(state, position):
    """Rule-based trade management.
    
    Returns: action and parameters
    """
    r = state['unrealized_r_multiple']
    bars = state['bars_in_trade']
    
    # EXIT conditions (highest priority)
    if r <= -1.0:
        return {'action': 'exit', 'reason': 'stop_hit'}
    
    if state['current_regime'] == 'transition':
        return {'action': 'exit', 'reason': 'regime_break'}
    
    if bars > 50 and r < 0.5:
        return {'action': 'exit', 'reason': 'time_exit_no_progress'}
    
    # TRIM conditions
    if r >= 2.0:
        return {'action': 'trim_50', 'reason': 'take_half_profit_at_2R'}
    
    if r >= 3.0:
        return {'action': 'trim_75', 'reason': 'take_3/4_profit_at_3R'}
    
    # MOVE STOP conditions
    if r >= 1.0 and position.get('stop_moved_to_be', False) == False:
        return {'action': 'move_stop_be', 'reason': 'lock_in_breakeven_at_1R'}
    
    if r >= 1.5:
        return {'action': 'move_stop_trail', 'trail_atr_mult': 2.0, 
                'reason': 'trail_at_2ATR_after_1.5R'}
    
    # ADD conditions (only in strong trends)
    if (state['current_regime'] == 'trending_up' and 
        state['side'] == 'long' and
        r >= 0.5 and r <= 1.0 and
        state['pnl_trajectory_slope'] > 0):
        return {'action': 'add_25', 'reason': 'pyramid_in_winner'}
    
    # Default: HOLD
    return {'action': 'hold'}
```

---

## 5. Q-Learning for Trade Management

Q-learning learns the optimal action for each state by experiencing trades.

### The Q-learning setup

```python
import numpy as np
from collections import defaultdict

class TradeQLearning:
    """Q-learning agent for trade management.
    
    State: discretized features (R-multiple, bars in trade, regime, etc.)
    Action: HOLD / ADD / TRIM / EXIT / MOVE_STOP
    Reward: change in position value (realized + unrealized)
    """
    
    def __init__(self, n_actions=10, alpha=0.1, gamma=0.95, epsilon=0.1):
        self.n_actions = n_actions
        self.alpha = alpha       # learning rate
        self.gamma = gamma       # discount factor
        self.epsilon = epsilon   # exploration rate
        
        # Q-table: state → action values
        self.q_table = defaultdict(lambda: np.zeros(n_actions))
    
    def discretize_state(self, state):
        """Convert continuous state to discrete key."""
        r_bin = int(state['unrealized_r_multiple'] * 2)  # 0.5R bins
        bars_bin = int(state['bars_in_trade'] / 5)  # 5-bar bins
        regime = state.get('current_regime', 'unknown')
        
        return f"r_{r_bin}_bars_{bars_bin}_{regime}"
    
    def get_action(self, state, training=True):
        """Choose action using epsilon-greedy policy."""
        state_key = self.discretize_state(state)
        
        if training and np.random.random() < self.epsilon:
            # Explore: random action
            return np.random.randint(self.n_actions)
        else:
            # Exploit: best action
            return np.argmax(self.q_table[state_key])
    
    def update(self, state, action, reward, next_state, done):
        """Update Q-values using Q-learning update rule."""
        state_key = self.discretize_state(state)
        next_state_key = self.discretize_state(next_state)
        
        # Q-learning update
        if done:
            target = reward
        else:
            target = reward + self.gamma * np.max(self.q_table[next_state_key])
        
        # TD update
        self.q_table[state_key][action] += self.alpha * (target - self.q_table[state_key][action])
    
    def save(self, path):
        """Save Q-table."""
        import pickle
        with open(path, 'wb') as f:
            pickle.dump(dict(self.q_table), f)
    
    def load(self, path):
        """Load Q-table."""
        import pickle
        with open(path, 'rb') as f:
            self.q_table = defaultdict(lambda: np.zeros(self.n_actions), pickle.load(f))
```

### Training the Q-agent

```python
def train_q_agent(trade_episodes, n_episodes=1000):
    """Train Q-learning agent from trade episodes.
    
    Args:
        trade_episodes: list of trade histories (each is a list of states + actions + rewards)
    """
    agent = TradeQLearning()
    
    for episode_idx in range(n_episodes):
        episode = trade_episodes[episode_idx % len(trade_episodes)]
        
        for t in range(len(episode) - 1):
            state = episode[t]['state']
            action = episode[t]['action']
            reward = episode[t]['reward']
            next_state = episode[t + 1]['state']
            done = (t == len(episode) - 2)
            
            agent.update(state, action, reward, next_state, done)
    
    return agent
```

---

## 6. Imitation Learning from Expert Trades

If you have a dataset of trades managed by expert traders, you can use supervised learning to imitate their decisions.

```python
from sklearn.ensemble import RandomForestClassifier

def train_imitation_model(expert_trades):
    """Train a model to imitate expert trade management.
    
    Args:
        expert_trades: DataFrame with columns:
            - unrealized_r, bars_in_trade, regime, atr, rsi, etc. (features)
            - expert_action (label: HOLD/ADD/TRIM/EXIT)
    """
    feature_cols = ['unrealized_r_multiple', 'bars_in_trade', 'current_atr',
                    'current_rsi', 'current_regime', 'distance_to_stop_pct']
    X = expert_trades[feature_cols]
    y = expert_trades['expert_action']
    
    model = RandomForestClassifier(
        n_estimators=200,
        max_depth=8,
        class_weight='balanced',
        random_state=42
    )
    
    model.fit(X, y)
    
    return model


def predict_management_action(model, current_state):
    """Predict what an expert would do in this state."""
    feature_cols = ['unrealized_r_multiple', 'bars_in_trade', 'current_atr',
                    'current_rsi', 'current_regime', 'distance_to_stop_pct']
    
    X = pd.DataFrame([current_state])[feature_cols]
    
    action = model.predict(X)[0]
    probs = model.predict_proba(X)[0]
    
    return {
        'action': action,
        'confidence': max(probs),
        'all_probabilities': dict(zip(model.classes_, probs)),
    }
```

---

## 7. Hybrid Rule + ML Approach

The recommended approach: rules for hard constraints, ML for soft decisions.

```python
def hybrid_trade_management(state, position, ml_model=None):
    """Hybrid rule + ML trade management.
    
    Rules handle: stop loss, time exits, regime changes (hard constraints)
    ML handles: when to add, when to trim, when to move stop (soft decisions)
    """
    # === HARD CONSTRAINTS (rules) ===
    
    # Stop loss
    if state['unrealized_r_multiple'] <= -1.0:
        return {'action': 'exit', 'reason': 'stop_hit', 'source': 'rule'}
    
    # Regime change
    if state['current_regime'] == 'transition' and state['bars_in_trade'] > 5:
        return {'action': 'exit', 'reason': 'regime_break', 'source': 'rule'}
    
    # Time exit (no progress)
    if state['bars_in_trade'] > 50 and state['unrealized_r_multiple'] < 0.5:
        return {'action': 'exit', 'reason': 'time_exit', 'source': 'rule'}
    
    # Drawdown circuit breaker
    if state.get('account_drawdown_pct', 0) > 0.20:
        return {'action': 'exit', 'reason': 'drawdown_breaker', 'source': 'rule'}
    
    # === SOFT DECISIONS (ML) ===
    
    if ml_model is not None:
        ml_decision = predict_management_action(ml_model, state)
        
        # Validate ML decision against rules
        action = ml_decision['action']
        confidence = ml_decision['confidence']
        
        # Override ML if confidence is low
        if confidence < 0.5:
            return {'action': 'hold', 'reason': 'ml_low_confidence', 'source': 'ml_fallback'}
        
        # Override ML if it suggests adding in drawdown
        if action.startswith('add') and state.get('account_drawdown_pct', 0) > 0.10:
            return {'action': 'hold', 'reason': 'no_add_in_drawdown', 'source': 'rule_override'}
        
        return {
            'action': action,
            'reason': f'ml_confidence_{confidence:.2f}',
            'source': 'ml',
            'ml_probabilities': ml_decision['all_probabilities'],
        }
    
    # Fallback: rule-based
    return rule_based_management(state, position)
```

---

## 8. Trailing Stop Optimization

The trailing stop is the most important trade management tool. It determines how much of the profit you keep.

### ATR-based trailing

```python
def atr_trailing_stop(current_price, atr, side, multiplier=2.0):
    """Compute ATR-based trailing stop."""
    if side == 'long':
        return current_price - multiplier * atr
    else:
        return current_price + multiplier * atr


def update_trailing_stop(position, current_bar, atr):
    """Update trailing stop — only moves in profit direction."""
    new_stop = atr_trailing_stop(
        current_bar['close'], atr, position['side'], multiplier=2.0
    )
    
    if position['side'] == 'long':
        # Stop only moves up
        if new_stop > position['stop']:
            position['stop'] = new_stop
    else:
        # Stop only moves down
        if new_stop < position['stop']:
            position['stop'] = new_stop
    
    return position
```

### Chandelier Exit (multiplier-based)

```python
def chandelier_exit(high, low, close, atr, multiplier=3.0, lookback=22):
    """Chandelier Exit — trailing stop based on highest high/low since entry."""
    if len(high) < lookback:
        return None
    
    highest_high = high[-lookback:].max()
    lowest_low = low[-lookback:].min()
    current_atr = atr[-1]
    
    long_stop = highest_high - multiplier * current_atr
    short_stop = lowest_low + multiplier * current_atr
    
    return {
        'long_stop': long_stop,
        'short_stop': short_stop,
    }
```

### ML-optimized trailing

For advanced use: train a model to predict the optimal trailing stop multiplier based on market conditions.

```python
def train_trailing_stop_model(trade_history):
    """Train model to predict optimal trailing multiplier.
    
    Label: for each closed trade, what trailing multiplier would have maximized profit?
    """
    # This is complex; requires counterfactual analysis of each trade
    # Simplified: use realized R-multiple as reward, ATR percentile as feature
    
    features = []
    labels = []
    
    for trade in trade_history:
        features.append({
            'atr_percentile_at_entry': trade['atr_percentile'],
            'regime_at_entry': trade['regime'],
            'rsi_at_entry': trade['rsi'],
        })
        labels.append(trade['optimal_trailing_multiplier'])
    
    # Train regression model
    from sklearn.ensemble import GradientBoostingRegressor
    model = GradientBoostingRegressor(n_estimators=100, max_depth=4)
    model.fit(features, labels)
    
    return model
```

---

## Final notes

Trade management is where most of the profit (or loss) happens. An entry strategy with 55% accuracy can be profitable with good management; an entry strategy with 65% accuracy can lose money with bad management.

The hybrid rule + ML approach is the AI Trade Brain's recommended pattern:
- **Rules** handle hard constraints (stops, regime changes, drawdowns) — these are non-negotiable
- **ML** handles soft decisions (when to add, when to trim) — these benefit from learned patterns

The next file (`references/06-strategy-health-monitoring.md`) covers how to detect when the entire system (entry + management) is broken vs. just experiencing a normal drawdown.
