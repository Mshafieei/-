# 08 — Decision Explainability: Making AI Trustworthy

This file covers the final critical component of the AI Trade Brain: explainability. A trading AI that produces decisions without explanations is a black box — dangerous to deploy, impossible to debug, and incapable of earning human trust. Every decision produced by this skill must ship with a SHAP-based explanation, a counterfactual, and a confidence interval.

## Table of Contents

1. Why Explainability Matters for Trading
2. Feature Importance (Global)
3. Local Explanations with SHAP
4. Counterfactual Explanations
5. Confidence Intervals
6. The Explanation Dashboard
7. Practical Implementation

---

## 1. Why Explainability Matters for Trading

In most ML applications (image recognition, spam filtering), explainability is "nice to have." In trading, it is **mandatory** for three reasons:

1. **Regulatory** — Financial regulators increasingly require AI explainability for automated trading systems. The EU's AI Act classifies trading algorithms as "high-risk" and demands explainability.

2. **Psychological** — A trader who does not understand why the AI said "LONG" will not act on the recommendation, or will second-guess it. Explainability enables human-in-the-loop oversight.

3. **Debugging** — When the AI loses money, the trader needs to know *why* it made the decisions it made. Without explainability, debugging is impossible. With it, you can identify whether the loss was due to feature drift, model degradation, or a fundamentally bad signal.

The AI Trade Brain enforces explainability as a non-negotiable output of every decision.

---

## 2. Feature Importance (Global)

Global feature importance answers: "Which features matter most across all predictions?"

### Permutation importance

```python
from sklearn.inspection import permutation_importance
import pandas as pd

def compute_permutation_importance(model, X_val, y_val, n_repeats=10):
    """Compute permutation importance on validation data.
    
    Permutation importance measures the drop in model performance
    when a feature's values are randomly shuffled.
    """
    result = permutation_importance(
        model, X_val, y_val,
        n_repeats=n_repeats,
        random_state=42,
        n_jobs=-1
    )
    
    importance_df = pd.DataFrame({
        'feature': X_val.columns,
        'importance_mean': result.importances_mean,
        'importance_std': result.importances_std
    }).sort_values('importance_mean', ascending=False)
    
    return importance_df


def plot_feature_importance(importance_df, top_n=20):
    """Plot top N most important features."""
    import matplotlib.pyplot as plt
    
    top = importance_df.head(top_n)
    
    fig, ax = plt.subplots(figsize=(10, 8))
    ax.barh(top['feature'][::-1], top['importance_mean'][::-1])
    ax.set_xlabel('Permutation Importance')
    ax.set_title(f'Top {top_n} Features by Importance')
    
    return fig
```

### Tree-based feature importance (for RF/XGBoost)

```python
def tree_feature_importance(model, feature_names):
    """Get built-in feature importance from tree-based models."""
    if hasattr(model, 'feature_importances_'):
        importances = model.feature_importances_
    elif hasattr(model, 'named_steps') and hasattr(model.named_steps.get('classifier', None), 'feature_importances_'):
        importances = model.named_steps['classifier'].feature_importances_
    else:
        return None
    
    return pd.DataFrame({
        'feature': feature_names,
        'importance': importances
    }).sort_values('importance', ascending=False)
```

**Note:** Tree-based importance is biased toward high-cardinality features. Permutation importance is more reliable. Use both for cross-validation.

---

## 3. Local Explanations with SHAP

SHAP (SHapley Additive exPlanations) is the gold standard for local explanations. For each prediction, SHAP decomposes the model output into contributions from each feature.

### SHAP for tree-based models

```python
import shap

def explain_prediction_shap(model, X_background, X_explain):
    """Generate SHAP explanations for predictions.
    
    Args:
        model: trained tree-based model (RF, XGBoost, LightGBM)
        X_background: background dataset (e.g., 100 samples from training set)
        X_explain: instances to explain (1 or more)
    
    Returns:
        SHAP values and explainer
    """
    # Create TreeExplainer (fast for tree models)
    explainer = shap.TreeExplainer(model, X_background)
    
    # Compute SHAP values
    shap_values = explainer.shap_values(X_explain)
    
    return shap_values, explainer


def explain_single_decision(model, X_background, single_instance, feature_names):
    """Explain a single prediction in detail.
    
    Returns:
        Dict with top contributing features and their contributions.
    """
    shap_values, explainer = explain_prediction_shap(
        model, X_background, single_instance
    )
    
    # For multi-class, shap_values is a list of arrays (one per class)
    # For binary, it's a single array
    
    if isinstance(shap_values, list):
        # Multi-class: pick the class with highest prediction probability
        pred_probs = model.predict_proba(single_instance)[0]
        predicted_class = pred_probs.argmax()
        shap_for_class = shap_values[predicted_class][0]
    else:
        shap_for_class = shap_values[0]
    
    # Create feature contribution DataFrame
    contributions = pd.DataFrame({
        'feature': feature_names,
        'value': single_instance.iloc[0].values,
        'shap_value': shap_for_class,
        'abs_shap': np.abs(shap_for_class),
    }).sort_values('abs_shap', ascending=False)
    
    # Top 5 contributors
    top_contributors = contributions.head(5)
    
    # Base value (expected prediction)
    base_value = explainer.expected_value
    if isinstance(base_value, list):
        base_value = base_value[predicted_class]
    
    # Prediction
    prediction = model.predict(single_instance)[0]
    prediction_prob = pred_probs[predicted_class] if isinstance(shap_values, list) else None
    
    return {
        'predicted_class': int(prediction),
        'prediction_probability': float(prediction_prob) if prediction_prob else None,
        'base_value': float(base_value),
        'top_contributors': top_contributors.to_dict('records'),
        'all_contributions': contributions.to_dict('records'),
    }
```

### SHAP for linear models

```python
def explain_linear_model(model, X_background, single_instance):
    """SHAP for linear models (uses LinearExplainer)."""
    explainer = shap.LinearExplainer(model, X_background)
    shap_values = explainer.shap_values(single_instance)
    
    return shap_values, explainer
```

### SHAP summary plot

```python
def plot_shap_summary(model, X_background, X_explain, max_display=20):
    """Generate SHAP summary plot showing feature importance across all predictions."""
    shap_values, explainer = explain_prediction_shap(model, X_background, X_explain)
    
    # For multi-class, plot for each class
    if isinstance(shap_values, list):
        for i, class_name in enumerate(model.classes_):
            shap.summary_plot(
                shap_values[i], X_explain,
                feature_names=X_explain.columns.tolist(),
                max_display=max_display,
                show=False,
                title=f'SHAP Summary - Class {class_name}'
            )
    else:
        shap.summary_plot(
            shap_values, X_explain,
            feature_names=X_explain.columns.tolist(),
            max_display=max_display
        )
```

---

## 4. Counterfactual Explanations

Counterfactuals answer: "What would need to change for the decision to be different?"

This is more actionable than SHAP alone. A SHAP explanation says "RSI contributed +0.15 to the LONG decision." A counterfactual says "if RSI were below 45 instead of 52, the decision would flip to WAIT."

### Simple counterfactual (one-feature)

```python
def counterfactual_one_feature(model, instance, feature_name, 
                                range_min, range_max, n_steps=50):
    """Find the value of one feature that flips the prediction.
    
    Args:
        model: trained model
        instance: single-instance DataFrame
        feature_name: feature to vary
        range_min, range_max: range to search
        n_steps: number of values to try
    
    Returns:
        Threshold value that flips the decision
    """
    original_pred = model.predict(instance)[0]
    original_prob = model.predict_proba(instance)[0].max()
    
    # Try values across the range
    test_values = np.linspace(range_min, range_max, n_steps)
    
    flip_value = None
    for val in test_values:
        test_instance = instance.copy()
        test_instance[feature_name] = val
        
        new_pred = model.predict(test_instance)[0]
        
        if new_pred != original_pred:
            flip_value = val
            new_prob = model.predict_proba(test_instance)[0].max()
            break
    
    if flip_value is not None:
        return {
            'feature': feature_name,
            'original_value': float(instance[feature_name].iloc[0]),
            'flip_value': float(flip_value),
            'original_prediction': int(original_pred),
            'flipped_prediction': int(new_pred),
            'distance': abs(float(instance[feature_name].iloc[0]) - float(flip_value)),
        }
    else:
        return {
            'feature': feature_name,
            'flip_value': None,
            'message': 'No flip found in the given range',
        }
```

### Multi-feature counterfactual (DiCE)

For more sophisticated counterfactuals (changing multiple features), use the DiCE library:

```python
def generate_counterfactual_dice(model, X_train, instance, desired_class):
    """Generate counterfactual using DiCE.
    
    Requires: pip install dice-ml
    """
    import dice_ml
    
    # Create DiCE data object
    d = dice_ml.Data(
        dataframe=X_train,
        continuous_features=X_train.columns.tolist(),
        outcome_name='label'  # placeholder
    )
    
    # Create DiCE model
    backend = dice_ml.Model(model=model, backend='sklearn')
    exp = dice_ml.Dice(d, backend)
    
    # Generate counterfactual
    cf = exp.generate_counterfactual(
        instance,
        total_CFs=1,
        desired_class=desired_class
    )
    
    return cf
```

---

## 5. Confidence Intervals

A model's prediction (e.g., "70% probability LONG") is a point estimate. The true probability could be higher or lower. Confidence intervals quantify this uncertainty.

### Bootstrap confidence interval

```python
def bootstrap_confidence_interval(model, X_train, y_train, instance, 
                                   n_bootstrap=100, confidence=0.95):
    """Bootstrap confidence interval for prediction probability.
    
    Args:
        model: model factory (function that returns a fresh model)
        X_train, y_train: training data
        instance: single instance to predict
        n_bootstrap: number of bootstrap samples
        confidence: confidence level (0-1)
    
    Returns:
        (lower_bound, upper_bound) for the prediction probability
    """
    predictions = []
    
    for i in range(n_bootstrap):
        # Resample training data with replacement
        idx = np.random.choice(len(X_train), size=len(X_train), replace=True)
        X_boot = X_train.iloc[idx]
        y_boot = y_train.iloc[idx]
        
        # Train fresh model
        m = model_factory()
        m.fit(X_boot, y_boot)
        
        # Predict on the instance
        prob = m.predict_proba(instance)[0]
        predictions.append(prob)
    
    predictions = np.array(predictions)
    
    # Compute confidence interval
    alpha = 1 - confidence
    lower = np.percentile(predictions, 100 * alpha / 2)
    upper = np.percentile(predictions, 100 * (1 - alpha / 2))
    
    return {
        'lower_bound': float(lower),
        'upper_bound': float(upper),
        'confidence_level': confidence,
        'n_bootstrap': n_bootstrap,
    }
```

### Conformal prediction (more principled)

```python
def conformal_prediction_interval(model, X_calib, y_calib, instance, alpha=0.1):
    """Conformal prediction interval.
    
    Requires a calibration set (separate from train and test).
    
    Args:
        alpha: 1 - confidence level (e.g., 0.1 for 90% confidence)
    """
    # Get predicted probabilities on calibration set
    calib_probs = model.predict_proba(X_calib)
    
    # For each calibration sample, compute the non-conformity score
    # (1 - probability of true class)
    true_class_probs = calib_probs[np.arange(len(y_calib)), y_calib]
    non_conformity = 1 - true_class_probs
    
    # Find the (1-alpha) quantile of non-conformity scores
    threshold = np.quantile(non_conformity, 1 - alpha)
    
    # For the new instance, predict which classes are in the prediction set
    instance_prob = model.predict_proba(instance)[0]
    
    # A class is in the conformal set if its probability > 1 - threshold
    in_set = instance_prob > (1 - threshold)
    
    return {
        'prediction_set': list(np.where(in_set)[0]),
        'threshold': float(threshold),
        'confidence_level': 1 - alpha,
    }
```

---

## 6. The Explanation Dashboard

The complete explanation output for each decision:

```python
def generate_explanation_dashboard(model, X_background, instance, feature_names,
                                    X_train=None, y_train=None):
    """Generate complete explanation for a single decision.
    
    Returns:
        Dict with all explanation components.
    """
    explanation = {}
    
    # 1. SHAP local explanation
    shap_expl = explain_single_decision(model, X_background, instance, feature_names)
    explanation['shap'] = shap_expl
    
    # 2. Top contributors (already in shap_expl)
    explanation['top_features'] = shap_expl['top_contributors']
    
    # 3. Counterfactual for top feature
    if shap_expl['top_contributors']:
        top_feature = shap_expl['top_contributors'][0]['feature']
        cf = counterfactual_one_feature(
            model, instance, top_feature,
            range_min=X_background[top_feature].min(),
            range_max=X_background[top_feature].max()
        )
        explanation['counterfactual'] = cf
    
    # 4. Confidence interval (if training data available)
    if X_train is not None and y_train is not None:
        # Use a sample of training data as background for bootstrap
        bg_sample = X_train.sample(n=min(100, len(X_train)), random_state=42)
        ci = bootstrap_confidence_interval_simple(
            model, instance, bg_sample, n_bootstrap=50
        )
        explanation['confidence_interval'] = ci
    
    # 5. Summary
    explanation['summary'] = generate_text_summary(explanation)
    
    return explanation


def generate_text_summary(explanation):
    """Generate human-readable text summary of the explanation."""
    shap = explanation.get('shap', {})
    top = shap.get('top_contributors', [])
    cf = explanation.get('counterfactual', {})
    
    lines = []
    lines.append(f"Decision: {shap.get('predicted_class', 'unknown')} "
                 f"(probability: {shap.get('prediction_probability', 0):.2f})")
    lines.append("")
    lines.append("Top contributing features:")
    
    for i, feat in enumerate(top[:3], 1):
        direction = "positive" if feat['shap_value'] > 0 else "negative"
        lines.append(f"  {i}. {feat['feature']} = {feat['value']:.3f} "
                     f"(SHAP: {feat['shap_value']:+.4f}, {direction})")
    
    if cf and cf.get('flip_value') is not None:
        lines.append("")
        lines.append(f"Counterfactual: if {cf['feature']} were {cf['flip_value']:.3f} "
                     f"instead of {cf['original_value']:.3f}, "
                     f"the decision would flip.")
    
    ci = explanation.get('confidence_interval', {})
    if ci:
        lines.append("")
        lines.append(f"Confidence interval: [{ci['lower_bound']:.3f}, {ci['upper_bound']:.3f}] "
                     f"({ci['confidence_level']*100:.0f}% confidence)")
    
    return "\n".join(lines)
```

---

## 7. Practical Implementation

### Wiring explainability into the decision engine

```python
class ExplainableDecisionEngine:
    """Decision engine that produces explainable decisions."""
    
    def __init__(self, model, X_background, feature_names):
        self.model = model
        self.X_background = X_background
        self.feature_names = feature_names
        
        # Initialize SHAP explainer
        import shap
        if hasattr(model, 'feature_importances_'):  # tree-based
            self.shap_explainer = shap.TreeExplainer(model, X_background)
        else:
            self.shap_explainer = shap.KernelExplainer(
                model.predict_proba, X_background.sample(100)
            )
    
    def decide(self, features):
        """Make a decision with full explanation."""
        # 1. Get prediction
        prediction = self.model.predict(features)[0]
        probability = self.model.predict_proba(features)[0].max()
        
        # 2. Generate SHAP explanation
        shap_values = self.shap_explainer.shap_values(features)
        
        # 3. Build explanation
        if isinstance(shap_values, list):
            shap_for_pred = shap_values[prediction][0]
        else:
            shap_for_pred = shap_values[0]
        
        contributions = pd.DataFrame({
            'feature': self.feature_names,
            'value': features.iloc[0].values,
            'shap_value': shap_for_pred,
            'abs_shap': np.abs(shap_for_pred),
        }).sort_values('abs_shap', ascending=False)
        
        # 4. Generate counterfactual for top feature
        top_feature = contributions.iloc[0]['feature']
        counterfactual = counterfactual_one_feature(
            self.model, features, top_feature,
            self.X_background[top_feature].min(),
            self.X_background[top_feature].max()
        )
        
        # 5. Return decision with explanation
        return {
            'decision': ['WAIT', 'LONG', 'SHORT'][prediction],
            'probability': float(probability),
            'explanation': {
                'top_features': contributions.head(5).to_dict('records'),
                'counterfactual': counterfactual,
                'summary': generate_text_summary({
                    'shap': {
                        'predicted_class': prediction,
                        'prediction_probability': probability,
                        'top_contributors': contributions.head(3).to_dict('records'),
                    },
                    'counterfactual': counterfactual,
                }),
            },
        }
```

---

## Final notes

Explainability is what makes AI trustworthy in trading. A model that says "LONG, 70% probability, because RSI is reversing and funding is extreme, and if funding drops below 1.0 the decision flips to WAIT" is actionable. A model that says "LONG" alone is a black box.

The AI Trade Brain enforces explainability as a first-class output. Every decision ships with SHAP values, a counterfactual, and a confidence interval. This is the difference between an AI trading system and a slot machine.

The skill is now complete. The 5-stage pipeline (feature engineering → regime detection → entry/exit model → position sizing → trade management) plus the two cross-cutting concerns (strategy health monitoring and explainability) form a complete, deployable AI trading decision engine.
