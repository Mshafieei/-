#!/usr/bin/env python3
"""
intent_detector.py — Intent Detection for Trade Master

Classifies user's natural language input into one of 5 workflows
and identifies which sibling skills are needed.

Usage:
  from intent_detector import detect_intent
  result = detect_intent("I want to build a scalping bot for BTC 1m")
  print(result.workflow)  # 'build_bot'
  print(result.required_skills)  # ['indicator-forge', 'perp-scalper-pro', 'backtest-forge']
"""
import re
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class IntentResult:
    """Result of intent detection."""
    workflow: str
    required_skills: List[str]
    confidence: float
    clarifying_questions: List[str]
    is_ambiguous: bool
    detected_keywords: List[str] = field(default_factory=list)
    
    def to_dict(self) -> dict:
        return {
            'workflow': self.workflow,
            'required_skills': self.required_skills,
            'confidence': self.confidence,
            'is_ambiguous': self.is_ambiguous,
            'clarifying_questions': self.clarifying_questions,
            'detected_keywords': self.detected_keywords,
        }


# Keyword sets for each workflow
WORKFLOW_KEYWORDS = {
    'build_bot': {
        'keywords': ['build', 'create', 'make', 'develop', 'design', 'new',
                     'from scratch', 'set up', 'construct', 'implement', 'code', 'write'],
        'patterns': [r'build.*bot', r'create.*strategy', r'make.*trading',
                     r'design.*indicator', r'new.*bot', r'from scratch'],
    },
    'test_bot': {
        'keywords': ['test', 'backtest', 'validate', 'check', 'verify',
                     'evaluate', 'assess', 'run', 'simulate'],
        'patterns': [r'test.*strategy', r'backtest.*code', r'validate.*bot',
                     r'check.*works', r'run.*backtest'],
    },
    'improve_strategy': {
        'keywords': ['improve', 'fix', 'better', 'optimize', 'enhance',
                     'upgrade', 'refine', 'debug', 'tune', 'adjust'],
        'patterns': [r'improve.*strategy', r'fix.*bot', r'why.*losing',
                     r'optimize.*params', r'make.*better'],
    },
    'live_analysis': {
        'keywords': ['signal', 'now', 'live', 'current', 'real-time',
                     'today', 'trade', 'entry', 'long', 'short', 'buy', 'sell'],
        'patterns': [r'signal.*now', r'should.*long', r'should.*short',
                     r'trade.*today', r'current.*setup'],
    },
    'learning': {
        'keywords': ['learn', 'how', 'teach', 'explain', 'understand',
                     'tutorial', 'guide', 'course', 'education', 'study'],
        'patterns': [r'how.*trade', r'teach.*me', r'explain.*concept',
                     r'learn.*futures', r'beginner'],
    },
}

# Skill keywords
SKILL_KEYWORDS = {
    'futures-trading-pro': ['risk', 'position sizing', 'kelly', 'drawdown',
                            'psychology', 'journal', 'mistakes', 'swing',
                            'market structure', 'funding', 'open interest'],
    'indicator-forge': ['indicator', 'oscillator', 'pine script', 'novel',
                        'rsi', 'macd', 'ema', 'atr', 'bollinger',
                        'ict', 'smc', 'order block', 'fvg', 'liquidity'],
    'ai-trade-brain': ['ai', 'ml', 'machine learning', 'neural', 'model',
                       'predict', 'classification', 'lstm', 'transformer',
                       'feature engineering'],
    'perp-scalper-pro': ['scalping', 'scalp', '1m', '5m', '1-minute',
                         '5-minute', 'quick', 'fast', 'tp', 'sl'],
    'backtest-forge': ['backtest', 'test', 'validate', 'walk-forward',
                       'monte carlo', 'overfit', 'curve-fit', 'fee modeling'],
}

# Default skills for each workflow
WORKFLOW_DEFAULT_SKILLS = {
    'build_bot': ['indicator-forge', 'perp-scalper-pro', 'backtest-forge'],
    'test_bot': ['backtest-forge'],
    'improve_strategy': ['backtest-forge'],  # diagnosis first
    'live_analysis': ['perp-scalper-pro'],  # default to scalping
    'learning': ['futures-trading-pro'],  # start with fundamentals
}


def detect_intent(user_input: str) -> IntentResult:
    """Detect user intent from natural language input.

    Args:
        user_input: the user's natural language request

    Returns:
        IntentResult with workflow, skills, confidence, and clarifying questions
    """
    input_lower = user_input.lower()

    # Score each workflow
    workflow_scores = {}
    detected_keywords = []

    for workflow, data in WORKFLOW_KEYWORDS.items():
        score = 0

        # Keyword matching
        for kw in data['keywords']:
            if kw in input_lower:
                score += 1
                detected_keywords.append(kw)

        # Pattern matching
        for pattern in data['patterns']:
            if re.search(pattern, input_lower):
                score += 2  # patterns are stronger signals

        workflow_scores[workflow] = score

    # Find the best workflow
    best_workflow = max(workflow_scores, key=workflow_scores.get)
    best_score = workflow_scores[best_workflow]
    total_score = sum(workflow_scores.values())

    # Confidence
    if total_score == 0:
        confidence = 0
    else:
        confidence = best_score / total_score

    # Detect required skills
    required_skills = []
    for skill, keywords in SKILL_KEYWORDS.items():
        for kw in keywords:
            if kw in input_lower:
                if skill not in required_skills:
                    required_skills.append(skill)
                break

    # Infer skills from workflow if not explicitly mentioned
    if not required_skills:
        required_skills = WORKFLOW_DEFAULT_SKILLS.get(best_workflow, []).copy()
    else:
        # Add any default skills that make sense
        defaults = WORKFLOW_DEFAULT_SKILLS.get(best_workflow, [])
        for s in defaults:
            if s not in required_skills:
                required_skills.append(s)

    # Ambiguity check
    is_ambiguous = confidence < 0.5 or best_score == 0

    clarifying_questions = []
    if is_ambiguous:
        clarifying_questions = [
            "I'd like to help you. Could you clarify what you'd like to do?",
            "",
            "1. Build a new trading bot from scratch",
            "2. Test an existing strategy file",
            "3. Improve a strategy that's not working",
            "4. Get live market signals right now",
            "5. Learn about futures trading",
            "",
            "Which best describes your goal? (1-5)"
        ]

    return IntentResult(
        workflow=best_workflow if not is_ambiguous else 'unknown',
        required_skills=required_skills,
        confidence=round(confidence, 2),
        clarifying_questions=clarifying_questions,
        is_ambiguous=is_ambiguous,
        detected_keywords=list(set(detected_keywords)),
    )


def detect_trading_style(user_input: str) -> str:
    """Detect trading style from user input."""
    input_lower = user_input.lower()

    if any(kw in input_lower for kw in ['scalp', '1m', '5m', '1-minute', '5-minute', 'quick', 'fast']):
        return 'scalping'
    elif any(kw in input_lower for kw in ['swing', '1h', '4h', '1d', 'daily', 'hold']):
        return 'swing'
    elif any(kw in input_lower for kw in ['day trade', 'day trading']):
        return 'day_trading'
    return 'unknown'


def detect_asset(user_input: str) -> str:
    """Detect which asset the user is interested in."""
    input_upper = user_input.upper()

    assets = ['BTC', 'ETH', 'SOL', 'BNB', 'XRP', 'DOGE', 'ADA', 'AVAX', 'LINK', 'DOT', 'MATIC']

    for asset in assets:
        if asset in input_upper or asset + 'USDT' in input_upper or asset + '/USDT' in input_upper:
            return asset + 'USDT'

    return 'unknown'


def detect_timeframe(user_input: str) -> str:
    """Detect the timeframe from user input."""
    input_lower = user_input.lower()

    timeframes = {
        '1m': ['1m', '1 minute', '1-minute'],
        '5m': ['5m', '5 minute', '5-minute'],
        '15m': ['15m', '15 minute', '15-minute'],
        '1h': ['1h', '1 hour', '1-hour'],
        '4h': ['4h', '4 hour', '4-hour'],
        '1d': ['1d', '1 day', 'daily', '1-day'],
    }

    for tf, patterns in timeframes.items():
        for p in patterns:
            if p in input_lower:
                return tf

    return 'unknown'


# CLI
if __name__ == '__main__':
    import sys
    import json

    if len(sys.argv) > 1:
        user_input = ' '.join(sys.argv[1:])
    else:
        user_input = input("Enter your request: ")

    result = detect_intent(user_input)

    print(f"\n=== INTENT DETECTION ===")
    print(f"Input: {user_input}")
    print(f"Workflow: {result.workflow}")
    print(f"Confidence: {result.confidence:.0%}")
    print(f"Ambiguous: {result.is_ambiguous}")
    print(f"Required Skills: {', '.join(result.required_skills)}")
    print(f"Detected Keywords: {', '.join(result.detected_keywords)}")

    if result.is_ambiguous:
        print(f"\nClarifying Questions:")
        for q in result.clarifying_questions:
            print(f"  {q}")

    # Also detect style, asset, timeframe
    style = detect_trading_style(user_input)
    asset = detect_asset(user_input)
    timeframe = detect_timeframe(user_input)

    if style != 'unknown':
        print(f"\nDetected Style: {style}")
    if asset != 'unknown':
        print(f"Detected Asset: {asset}")
    if timeframe != 'unknown':
        print(f"Detected Timeframe: {timeframe}")
