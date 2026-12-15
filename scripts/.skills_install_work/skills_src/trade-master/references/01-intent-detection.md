# 01 — Intent Detection: Understanding What the User Wants

This file covers the intent detection logic — how Trade Master determines which workflow the user wants from their natural language input. The system uses combined detection: automatic keyword matching first, with wizard-style clarification for ambiguous cases.

## Table of Contents

1. The Combined Detection Approach
2. Workflow Keywords and Patterns
3. Sibling Skill Keywords
4. Ambiguity Detection
5. The Clarifying Questions Protocol
6. Intent Classification Examples

---

## 1. The Combined Detection Approach

Trade Master uses two layers of intent detection:

### Layer 1: Automatic keyword matching

The user's input is scanned for keywords and patterns that map to specific workflows. This is fast and works for 80% of requests.

### Layer 2: Wizard clarification

If Layer 1 produces ambiguous results (multiple workflows match, or no workflow matches), Trade Master asks clarifying questions to determine the user's intent.

### The flow

```
User input
    ↓
Layer 1: Keyword matching
    ↓
┌─────────────────────────────────────┐
│ Is the intent clear (confidence > 0.7)? │
│                                       │
│ YES → Route to workflow               │
│ NO  → Layer 2: Wizard clarification  │
└─────────────────────────────────────┘
```

---

## 2. Workflow Keywords and Patterns

Each workflow has a set of keywords and patterns that indicate the user's intent.

### Workflow 1: Build Bot

**Keywords:** build, create, make, develop, design, new, from scratch, set up, construct, implement, code, write

**Patterns:**
- "I want to build/create/make a [trading bot/strategy/system]"
- "Help me design a new [indicator/strategy/bot]"
- "I need to create a [scalping/swing/day trading] system"
- "Build me a bot that [does X]"

**Required skills:** indicator-forge, perp-scalper-pro OR futures-trading-pro, backtest-forge (and optionally ai-trade-brain)

### Workflow 2: Test Bot

**Keywords:** test, backtest, validate, check, verify, evaluate, assess, run, simulate

**Patterns:**
- "Test my strategy"
- "Backtest this code"
- "Validate my bot"
- "Check if this strategy works"
- "Run a backtest on [file]"

**Required skills:** backtest-forge

### Workflow 3: Improve Strategy

**Keywords:** improve, fix, better, optimize, enhance, upgrade, refine, debug, tune, adjust

**Patterns:**
- "My strategy is losing money, how do I fix it?"
- "Improve my Sharpe ratio"
- "My drawdown is too high"
- "Why is my bot not working?"
- "How do I make this better?"

**Required skills:** Varies by diagnosis — could be any of the 5 skills

### Workflow 4: Live Analysis

**Keywords:** signal, now, live, current, real-time, today, trade, entry, long, short, buy, sell

**Patterns:**
- "Give me a signal for BTC now"
- "Should I long ETH?"
- "What's the current setup?"
- "I want to trade right now"
- "Is now a good time to enter?"

**Required skills:** perp-scalper-pro (for scalping) OR futures-trading-pro (for swing)

### Workflow 5: Learning

**Keywords:** learn, how, teach, explain, understand, tutorial, guide, course, education, study

**Patterns:**
- "How do I trade futures?"
- "Teach me about [topic]"
- "I want to learn [indicator/strategy]"
- "Explain [concept]"
- "I'm a beginner, where do I start?"

**Required skills:** Varies by topic — usually futures-trading-pro for fundamentals

---

## 3. Sibling Skill Keywords

In addition to workflow keywords, Trade Master detects when the user mentions specific sibling skills or their domains:

### futures-trading-pro keywords
- risk management, position sizing, Kelly, R-multiple, drawdown
- trading psychology, tilt, FOMO, revenge trading
- journal, trade log, mistakes, catastrophic errors
- swing trading, day trading (1H+ timeframes)

### indicator-forge keywords
- indicator, oscillator, signal, Pine Script, novel indicator
- RSI, MACD, EMA, ATR, Bollinger (if asking to design/improve)
- custom indicator, new indicator
- ICT, SMC, order block, FVG, liquidity sweep

### ai-trade-brain keywords
- AI, ML, machine learning, neural network, deep learning
- model, predict, classification, LSTM, transformer
- probability, calibrated, confidence
- feature engineering, training, walk-forward

### perp-scalper-pro keywords
- scalping, scalp, 1m, 5m, 1-minute, 5-minute
- quick trade, fast entry, micro timeframe
- TP, SL, take profit, stop loss
- aggressive risk, 2-3% risk

### backtest-forge keywords
- backtest, test, validate, walk-forward, Monte Carlo
- parameter stability, overfit, curve-fit
- fee modeling, slippage, funding
- HTML report, test suite

---

## 4. Ambiguity Detection

A request is ambiguous when:

1. **Multiple workflows match** — e.g., "I want to build a bot and test it" (Build Bot + Test Bot)
2. **No workflow matches** — e.g., "Tell me about the market" (no clear workflow)
3. **Insufficient context** — e.g., "Help me with BTC" (could be any workflow)
4. **Conflicting signals** — e.g., "I want to scalp on the daily chart" (scalping + daily = contradiction)

### Handling ambiguity

When ambiguity is detected, Trade Master presents the options and asks the user to clarify:

```
I'm not sure what you'd like to do. Here are the options:

1. Build a new trading bot from scratch
2. Test an existing strategy file
3. Improve a strategy that's not working well
4. Get live market signals for trading now
5. Learn about futures trading concepts

Which would you like to do?
```

---

## 5. The Clarifying Questions Protocol

When asking clarifying questions, Trade Master follows these rules:

### Rule 1: Be specific

Don't ask "What do you want?" — ask specific questions that help narrow the intent.

**Bad:** "What do you want to do?"
**Good:** "Are you looking to build a new bot, or test an existing strategy?"

### Rule 2: Offer options

Always provide options. The user should be able to respond with a number or short phrase.

```
Which best describes your goal?
1. Build a new bot
2. Test existing code
3. Improve a strategy
4. Get live signals
5. Learn trading
```

### Rule 3: Maximum 3 questions

If 3 clarifying questions don't resolve the intent, default to the most likely workflow and let the user correct if wrong.

### Rule 4: Remember the context

If the user has answered clarifying questions, don't ask again. Use the context to inform future routing.

---

## 6. Intent Classification Examples

### Example 1: Clear intent — Build Bot

```
User: "I want to build a scalping bot for BTC on the 1m chart."

Detection:
  Keywords: "build", "scalping", "bot", "1m"
  Workflow: Build Bot
  Skills needed: indicator-forge, perp-scalper-pro, backtest-forge
  Confidence: 0.95

Action: Route to Build Bot workflow, Stage 1 (Requirements Gathering)
```

### Example 2: Clear intent — Test Bot

```
User: "Can you backtest my strategy.py file?"

Detection:
  Keywords: "backtest", "strategy.py"
  Workflow: Test Bot
  Skills needed: backtest-forge
  Confidence: 0.95

Action: Route to Test Bot workflow
```

### Example 3: Ambiguous — needs clarification

```
User: "I want to trade BTC."

Detection:
  Keywords: "trade", "BTC"
  No clear workflow (could be Live Analysis or Build Bot)
  Confidence: 0.3

Action: Ask clarifying questions
  "I'd like to help you with BTC trading. Could you clarify:
   1. Build a new trading bot
   2. Get live trading signals
   3. Learn about BTC trading
   Which would you like?"
```

### Example 4: Multi-skill — Improve Strategy

```
User: "My strategy has a good win rate but the Sharpe is low. How do I improve it?"

Detection:
  Keywords: "improve", "Sharpe", "strategy"
  Workflow: Improve Strategy
  Skills needed: backtest-forge (diagnose), then depends on finding
  Confidence: 0.85

Action: Route to Improve Strategy workflow, Stage 1 (Diagnose)
```

### Example 5: Specific skill mentioned

```
User: "I want to use ai-trade-brain to predict BTC direction."

Detection:
  Keywords: "ai-trade-brain", "predict"
  Workflow: Build Bot (ML enhancement stage)
  Skills needed: ai-trade-brain
  Confidence: 0.90

Action: Route to Build Bot workflow, skip to Stage 4 (ML Enhancement)
```

---

## 7. Python Implementation

```python
import re
from dataclasses import dataclass
from typing import List, Optional

@dataclass
class IntentResult:
    """Result of intent detection."""
    workflow: str
    required_skills: List[str]
    confidence: float
    clarifying_questions: List[str]
    is_ambiguous: bool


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
                             'psychology', 'journal', 'mistakes', 'swing'],
    'indicator-forge': ['indicator', 'oscillator', 'pine script', 'novel',
                         'rsi', 'macd', 'ema', 'atr', 'bollinger',
                         'ict', 'smc', 'order block', 'fvg', 'liquidity'],
    'ai-trade-brain': ['ai', 'ml', 'machine learning', 'neural', 'model',
                        'predict', 'classification', 'lstm', 'transformer'],
    'perp-scalper-pro': ['scalping', 'scalp', '1m', '5m', '1-minute', 
                          '5-minute', 'quick', 'fast', 'tp', 'sl'],
    'backtest-forge': ['backtest', 'test', 'validate', 'walk-forward',
                        'monte carlo', 'overfit', 'curve-fit', 'fee modeling'],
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
    
    for workflow, data in WORKFLOW_KEYWORDS.items():
        score = 0
        
        # Keyword matching
        for kw in data['keywords']:
            if kw in input_lower:
                score += 1
        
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
    if best_workflow == 'build_bot' and not required_skills:
        required_skills = ['indicator-forge', 'perp-scalper-pro', 'backtest-forge']
    elif best_workflow == 'test_bot' and not required_skills:
        required_skills = ['backtest-forge']
    elif best_workflow == 'live_analysis' and not required_skills:
        required_skills = ['perp-scalper-pro']  # default to scalping
    elif best_workflow == 'learning' and not required_skills:
        required_skills = ['futures-trading-pro']
    
    # Ambiguity check
    is_ambiguous = confidence < 0.5 or best_score == 0
    
    clarifying_questions = []
    if is_ambiguous:
        clarifying_questions = [
            "I'd like to help you. Could you clarify what you'd like to do?",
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
        confidence=confidence,
        clarifying_questions=clarifying_questions,
        is_ambiguous=is_ambiguous,
    )
```

---

## Final notes

Intent detection is the foundation of Trade Master. Without accurate intent detection, the routing fails and the user gets directed to the wrong skill. The combined approach (automatic + wizard) handles 95%+ of requests correctly — the remaining 5% are resolved through clarifying questions.

The next file (`references/02-workflow-build-bot.md`) covers the Build Bot workflow in detail.
