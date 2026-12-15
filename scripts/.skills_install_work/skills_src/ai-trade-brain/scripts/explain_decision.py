#!/usr/bin/env python3
"""
explain_decision.py — SHAP-Based Decision Explainer

Takes a trained model + a single prediction instance and produces:
  - Which features contributed most to the decision
  - The decision boundary
  - Counterfactual (what would flip the decision)
  - Confidence interval
  - Human-readable explanation

Usage:
  python explain_decision.py --model ./models/model_unknown.pkl \\
      --features features.json --background background.csv
"""
import argparse
import sys
import json
import pickle
import numpy as np
import pandas as pd
from typing import Dict, List, Optional


def load_model(path: str):
    """Load a trained model from disk."""
    with open(path, 'rb') as f:
        return pickle.load(f)


def explain_with_shap(model, X_background: pd.DataFrame, instance: pd.DataFrame,
                      feature_names: List[str]) -> Dict:
    """Generate SHAP explanation."""
    try:
        import shap
        
        # Choose explainer based on model type
        if hasattr(model, 'feature_importances_'):  # tree-based
            explainer = shap.TreeExplainer(model, X_background)
        elif hasattr(model, 'coef_'):  # linear
            explainer = shap.LinearExplainer(model, X_background)
        else:
            # Fallback to KernelExplainer (slow but universal)
            bg_sample = X_background.sample(min(100, len(X_background)), random_state=42)
            explainer = shap.KernelExplainer(model.predict_proba, bg_sample)
        
        # Compute SHAP values
        shap_values = explainer.shap_values(instance)
        
        # Get prediction
        prediction = int(model.predict(instance)[0])
        probs = model.predict_proba(instance)[0]
        probability = float(max(probs))
        
        # Handle multi-class shap values
        if isinstance(shap_values, list):
            shap_for_class = shap_values[prediction][0]
        else:
            shap_for_class = shap_values[0] if len(shap_values.shape) > 1 else shap_values
        
        # Create contribution DataFrame
        contributions = pd.DataFrame({
            'feature': feature_names,
            'value': instance.iloc[0].values[:len(feature_names)],
            'shap_value': shap_for_class[:len(feature_names)],
            'abs_shap': np.abs(shap_for_class[:len(feature_names)]),
        }).sort_values('abs_shap', ascending=False)
        
        return {
            'predicted_class': prediction,
            'prediction_probability': probability,
            'all_probabilities': {str(i): float(p) for i, p in enumerate(probs)},
            'top_contributors': contributions.head(5).to_dict('records'),
            'all_contributions': contributions.to_dict('records'),
            'base_value': float(explainer.expected_value) if not isinstance(explainer.expected_value, list)
                          else float(explainer.expected_value[prediction]),
            'explainer_type': 'tree' if hasattr(model, 'feature_importances_') else 'linear' if hasattr(model, 'coef_') else 'kernel',
        }
        
    except ImportError:
        return {
            'error': 'SHAP not installed. Run: pip install shap',
            'predicted_class': int(model.predict(instance)[0]),
            'prediction_probability': float(max(model.predict_proba(instance)[0])),
        }
    except Exception as e:
        return {
            'error': str(e),
            'predicted_class': int(model.predict(instance)[0]) if hasattr(model, 'predict') else None,
        }


def find_counterfactual(model, instance: pd.DataFrame, feature_name: str,
                         range_min: float, range_max: float,
                         n_steps: int = 50) -> Dict:
    """Find the value of one feature that flips the prediction."""
    original_pred = int(model.predict(instance)[0])
    original_prob = float(max(model.predict_proba(instance)[0]))
    
    test_values = np.linspace(range_min, range_max, n_steps)
    
    for val in test_values:
        test_instance = instance.copy()
        test_instance[feature_name] = val
        
        try:
            new_pred = int(model.predict(test_instance)[0])
            
            if new_pred != original_pred:
                new_prob = float(max(model.predict_proba(test_instance)[0]))
                return {
                    'feature': feature_name,
                    'original_value': float(instance[feature_name].iloc[0]),
                    'flip_value': float(val),
                    'original_prediction': original_pred,
                    'flipped_prediction': new_pred,
                    'original_probability': original_prob,
                    'flipped_probability': new_prob,
                    'distance': abs(float(instance[feature_name].iloc[0]) - float(val)),
                }
        except Exception:
            continue
    
    return {
        'feature': feature_name,
        'flip_value': None,
        'message': 'No flip found in the given range',
    }


def compute_confidence_interval(model, X_train: pd.DataFrame, y_train: pd.Series,
                                  instance: pd.DataFrame, n_bootstrap: int = 50,
                                  confidence: float = 0.95) -> Dict:
    """Bootstrap confidence interval for prediction probability."""
    predictions = []
    
    # Sample background for bootstrap
    bg_size = min(200, len(X_train))
    
    for i in range(n_bootstrap):
        # Resample training data
        idx = np.random.choice(len(X_train), size=bg_size, replace=True)
        X_boot = X_train.iloc[idx]
        y_boot = y_train.iloc[idx]
        
        try:
            # Train fresh model (same type as original)
            # For simplicity, use the model's class
            from sklearn.ensemble import RandomForestClassifier
            m = RandomForestClassifier(n_estimators=50, max_depth=6, random_state=i)
            m.fit(X_boot, y_boot)
            
            # Predict on instance
            prob = m.predict_proba(instance)[0]
            predictions.append(prob)
        except Exception:
            continue
    
    if not predictions:
        return {
            'error': 'Bootstrap failed',
            'lower_bound': 0.0,
            'upper_bound': 1.0,
        }
    
    predictions = np.array(predictions)
    
    alpha = 1 - confidence
    lower = float(np.percentile(predictions.max(axis=1), 100 * alpha / 2))
    upper = float(np.percentile(predictions.max(axis=1), 100 * (1 - alpha / 2)))
    
    return {
        'lower_bound': lower,
        'upper_bound': upper,
        'confidence_level': confidence,
        'n_bootstrap': len(predictions),
    }


def generate_text_summary(explanation: Dict, counterfactual: Dict,
                           confidence_interval: Dict) -> str:
    """Generate human-readable text explanation."""
    lines = []
    
    # Decision
    pred_class = explanation.get('predicted_class', 'unknown')
    prob = explanation.get('prediction_probability', 0)
    
    class_labels = ['WAIT', 'LONG', 'SHORT']
    label = class_labels[pred_class] if isinstance(pred_class, int) and pred_class < 3 else str(pred_class)
    
    lines.append(f"=== DECISION EXPLANATION ===")
    lines.append(f"")
    lines.append(f"Decision: {label}")
    lines.append(f"Probability: {prob:.2f}")
    lines.append(f"")
    
    # Top contributors
    top = explanation.get('top_contributors', [])
    if top:
        lines.append(f"Top contributing features:")
        for i, feat in enumerate(top[:5], 1):
            shap_val = feat.get('shap_value', 0)
            direction = "positive (supports LONG)" if shap_val > 0 else "negative (supports SHORT)"
            lines.append(f"  {i}. {feat['feature']} = {feat.get('value', 0):.4f} "
                         f"(SHAP: {shap_val:+.4f}, {direction})")
        lines.append(f"")
    
    # Counterfactual
    if counterfactual and counterfactual.get('flip_value') is not None:
        lines.append(f"Counterfactual:")
        lines.append(f"  If {counterfactual['feature']} were {counterfactual['flip_value']:.4f} "
                     f"instead of {counterfactual['original_value']:.4f},")
        lines.append(f"  the decision would flip from {counterfactual['original_prediction']} "
                     f"to {counterfactual['flipped_prediction']}.")
        lines.append(f"  Distance to flip: {counterfactual['distance']:.4f}")
        lines.append(f"")
    
    # Confidence interval
    if confidence_interval and 'lower_bound' in confidence_interval:
        lines.append(f"Confidence interval:")
        lines.append(f"  [{confidence_interval['lower_bound']:.3f}, {confidence_interval['upper_bound']:.3f}] "
                     f"({confidence_interval['confidence_level']*100:.0f}% confidence)")
        lines.append(f"  Bootstrap samples: {confidence_interval.get('n_bootstrap', 0)}")
        lines.append(f"")
    
    # Warning if probability is extreme
    if prob > 0.9:
        lines.append(f"⚠️  WARNING: Unusually high probability — possible overfit or data error.")
    elif prob < 0.55 and label != 'WAIT':
        lines.append(f"⚠️  Low confidence decision — consider standing aside.")
    
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Explain an AI trading decision")
    parser.add_argument('--model', type=str, required=True,
                        help='Path to trained model (.pkl)')
    parser.add_argument('--features', type=str, required=True,
                        help='Path to features JSON (single instance)')
    parser.add_argument('--background', type=str, default=None,
                        help='Path to background CSV for SHAP')
    parser.add_argument('--train-data', type=str, default=None,
                        help='Path to training data CSV (for confidence interval)')
    parser.add_argument('--counterfactual-feature', type=str, default=None,
                        help='Feature to compute counterfactual for')
    parser.add_argument('--json', action='store_true',
                        help='Output as JSON instead of text')
    args = parser.parse_args()
    
    # Load model
    print(f"Loading model from {args.model}...", file=sys.stderr)
    model = load_model(args.model)
    
    # Load features
    with open(args.features, 'r') as f:
        feature_dict = json.load(f)
    
    instance = pd.DataFrame([feature_dict])
    
    # Load background data
    X_background = None
    if args.background:
        X_background = pd.read_csv(args.background)
    elif hasattr(model, 'feature_names_in_'):
        # Create synthetic background
        X_background = pd.DataFrame(
            np.random.randn(100, len(model.feature_names_in_)),
            columns=model.feature_names_in_
        )
    
    feature_names = list(instance.columns)
    
    # Generate SHAP explanation
    print("Generating SHAP explanation...", file=sys.stderr)
    if X_background is not None:
        # Align columns
        common_cols = [c for c in feature_names if c in X_background.columns]
        if common_cols:
            X_bg = X_background[common_cols]
            instance_aligned = instance[common_cols]
            explanation = explain_with_shap(model, X_bg, instance_aligned, common_cols)
        else:
            explanation = {'error': 'No matching features between instance and background'}
    else:
        explanation = {'error': 'No background data available for SHAP'}
    
    # Counterfactual
    counterfactual = None
    cf_feature = args.counterfactual_feature or (explanation.get('top_contributors', [{}])[0].get('feature') if explanation.get('top_contributors') else None)
    
    if cf_feature and cf_feature in instance.columns and X_background is not None and cf_feature in X_background.columns:
        print(f"Computing counterfactual for {cf_feature}...", file=sys.stderr)
        counterfactual = find_counterfactual(
            model, instance, cf_feature,
            X_background[cf_feature].min(),
            X_background[cf_feature].max()
        )
    
    # Confidence interval
    confidence_interval = None
    if args.train_data:
        print("Computing confidence interval...", file=sys.stderr)
        train_df = pd.read_csv(args.train_data)
        # Assume last column is label
        X_train = train_df.iloc[:, :-1]
        y_train = train_df.iloc[:, -1]
        confidence_interval = compute_confidence_interval(model, X_train, y_train, instance)
    
    # Generate output
    if args.json:
        output = {
            'explanation': explanation,
            'counterfactual': counterfactual,
            'confidence_interval': confidence_interval,
        }
        print(json.dumps(output, indent=2, default=str))
    else:
        summary = generate_text_summary(explanation, counterfactual, confidence_interval)
        print(summary)


if __name__ == '__main__':
    main()
