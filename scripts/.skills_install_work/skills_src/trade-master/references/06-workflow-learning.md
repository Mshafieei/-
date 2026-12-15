# 06 — Workflow: Learning

This file covers the Learning workflow — educational content for users who want to learn about futures trading. Trade Master routes to the appropriate sibling skill based on the topic and user level.

## Table of Contents

1. Workflow Overview
2. Stage 1: Determine User Level
3. Stage 2: Identify Learning Topic
4. Stage 3: Recommend Learning Path
5. Stage 4: Track Progress
6. Learning Curriculum

---

## 1. Workflow Overview

```
Stage 1: Determine User Level
  ↓ (beginner, intermediate, advanced)
Stage 2: Identify Learning Topic
  ↓ (what to learn?)
Stage 3: Recommend Learning Path
  ↓ (which sibling skill has the content?)
Stage 4: Track Progress
  ↓
Done (or continue to next topic)
```

---

## 2. Stage 1: Determine User Level

### What happens

Trade Master asks the user about their experience level:

```
What's your experience level with futures trading?

1. Beginner — I'm new to futures trading
2. Intermediate — I know the basics, want to improve
3. Advanced — I'm experienced, looking for specific topics

Which best describes you? (1-3)
```

### Level characteristics

**Beginner:**
- Doesn't know what perp/funding/leverage means
- Has never placed a futures trade
- Needs foundational concepts first
- Should start with `futures-trading-pro` references 01-04

**Intermediate:**
- Knows the mechanics (funding, leverage, liquidation)
- Has traded futures but not profitably
- Needs to improve specific areas
- Should focus on the weak area (risk, psychology, analysis, etc.)

**Advanced:**
- Has profitable trading experience
- Looking for specific advanced topics (ML, novel indicators, backtesting)
- Should route directly to the specialized skill

---

## 3. Stage 2: Identify Learning Topic

### What happens

Trade Master asks what the user wants to learn:

```
What would you like to learn about?

1. Futures trading fundamentals (what are perps, funding, leverage)
2. Technical analysis (RSI, MACD, SMC, ICT, volume profile)
3. Risk management (position sizing, Kelly, drawdown control)
4. Trading psychology (tilt, FOMO, revenge trading, discipline)
5. ML/AI for trading (feature engineering, models, validation)
6. Backtesting methodology (walk-forward, Monte Carlo, overfit prevention)
7. Indicator design (how to create novel indicators)
8. Scalping strategies (1m/5m setups and execution)

Which topic interests you? (1-8)
```

---

## 4. Stage 3: Recommend Learning Path

### Topic → Skill mapping

| Topic | Skill | Reference Files |
|---|---|---|
| Fundamentals | `futures-trading-pro` | 01-market-structure, 04-risk-and-position-sizing |
| Technical analysis | `futures-trading-pro` | 02-technical-analysis |
| Risk management | `futures-trading-pro` | 04-risk-and-position-sizing, 08-decision-frameworks |
| Psychology | `futures-trading-pro` | 05-trading-psychology |
| ML/AI | `ai-trade-brain` | 01-feature-engineering through 08-explainability |
| Backtesting | `backtest-forge` | 01-testing-methodology through 08-forward-testing |
| Indicator design | `indicator-forge` | 01-innovation-framework through 08-strategy-design |
| Scalping | `perp-scalper-pro` | 01-scalping-mechanics through 07-integration |

### Learning path recommendation

Based on user level and topic, Trade Master recommends a structured path:

```
=== LEARNING PATH RECOMMENDATION ===

User Level: Beginner
Topic: Futures Trading Fundamentals

Recommended Learning Path:
1. futures-trading-pro/references/01-market-structure.md
   - Learn how perps work
   - Understand funding, OI, liquidations
   - Read time: ~30 min

2. futures-trading-pro/references/04-risk-and-position-sizing.md
   - Learn position sizing math
   - Understand R-multiples and expectancy
   - Read time: ~45 min

3. futures-trading-pro/references/05-trading-psychology.md
   - Learn about tilt and discipline
   - Understand the 24-hour rule
   - Read time: ~40 min

4. futures-trading-pro/references/08-decision-frameworks.md
   - Learn the Daily Market Briefing
   - Set up your trading journal
   - Read time: ~35 min

Total estimated time: ~2.5 hours

After completing this path, you'll understand:
- How futures markets work
- How to size positions correctly
- How to manage your psychology
- How to prepare for each trading day

Ready to start? The first reading is:
futures-trading-pro/references/01-market-structure.md
```

---

## 5. Stage 4: Track Progress

### Progress tracking

Trade Master tracks which reference files the user has read:

```python
@dataclass
class LearningProgress:
    """Track learning progress."""
    user_level: str
    topic: str
    readings_assigned: List[str]
    readings_completed: List[str]
    
    def mark_completed(self, reference: str):
        """Mark a reference as completed."""
        if reference not in self.readings_completed:
            self.readings_completed.append(reference)
    
    def get_next_reading(self) -> Optional[str]:
        """Get the next unread reference."""
        for ref in self.readings_assigned:
            if ref not in self.readings_completed:
                return ref
        return None
    
    def progress_pct(self) -> float:
        """Compute progress percentage."""
        if not self.readings_assigned:
            return 0
        return len(self.readings_completed) / len(self.readings_assigned) * 100
```

### Progress presentation

```
=== LEARNING PROGRESS ===

Topic: Futures Trading Fundamentals
Level: Beginner

Progress: 2/4 readings completed (50%)

✓ futures-trading-pro/references/01-market-structure.md
✓ futures-trading-pro/references/04-risk-and-position-sizing.md
☐ futures-trading-pro/references/05-trading-psychology.md
☐ futures-trading-pro/references/08-decision-frameworks.md

Next reading: futures-trading-pro/references/05-trading-psychology.md
Estimated time: ~40 min

Continue learning? (y/n)
```

---

## 6. Learning Curriculum

### Beginner Curriculum (Start Here)

**Goal:** Understand futures trading fundamentals.

1. **futures-trading-pro/references/01-market-structure.md** — How perps work
2. **futures-trading-pro/references/04-risk-and-position-sizing.md** — Position sizing
3. **futures-trading-pro/references/05-trading-psychology.md** — Trading discipline
4. **futures-trading-pro/references/08-decision-frameworks.md** — Daily routine

### Intermediate Curriculum

**Goal:** Improve specific weak areas.

Choose based on weakness:

**If weak at analysis:**
1. `futures-trading-pro/references/02-technical-analysis.md`
2. `futures-trading-pro/references/03-fundamentals-and-onchain.md`
3. `indicator-forge/references/02-trend-momentum-indicators.md`

**If weak at risk management:**
1. Re-read `futures-trading-pro/references/04-risk-and-position-sizing.md`
2. `futures-trading-pro/references/07-catastrophic-mistakes.md` (30 mistakes)
3. `perp-scalper-pro/references/06-aggressive-risk-model.md`

**If weak at psychology:**
1. Re-read `futures-trading-pro/references/05-trading-psychology.md`
2. `futures-trading-pro/references/07-catastrophic-mistakes.md` (mistakes 14-16)

### Advanced Curriculum

**Goal:** Master specialized topics.

**ML/AI Track:**
1. `ai-trade-brain/references/01-feature-engineering.md`
2. `ai-trade-brain/references/03-entry-exit-models.md`
3. `ai-trade-brain/references/04-position-sizing-models.md`
4. `ai-trade-brain/references/07-training-and-online-learning.md`
5. `ai-trade-brain/references/08-explainability.md`

**Indicator Design Track:**
1. `indicator-forge/references/01-innovation-framework.md`
2. `indicator-forge/references/02-trend-momentum-indicators.md` through `07-ml-math-indicators.md`
3. `indicator-forge/references/08-strategy-design-patterns.md`

**Backtesting Track:**
1. `backtest-forge/references/01-testing-methodology.md`
2. `backtest-forge/references/02-fee-slippage-modeling.md`
3. `backtest-forge/references/04-walk-forward-analysis.md`
4. `backtest-forge/references/05-monte-carlo-and-cv.md`
5. `backtest-forge/references/07-parameter-stability.md`

**Scalping Track:**
1. `perp-scalper-pro/references/01-scalping-mechanics.md`
2. `perp-scalper-pro/references/02-setup-catalog.md`
3. `perp-scalper-pro/references/05-filters-and-gates.md`
4. `perp-scalper-pro/references/06-aggressive-risk-model.md`

---

## Python Implementation

```python
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class LearningState:
    """State for the Learning workflow."""
    user_level: str = 'beginner'  # beginner, intermediate, advanced
    topic: str = ''
    readings_assigned: List[str] = field(default_factory=list)
    readings_completed: List[str] = field(default_factory=list)
    
    CURRICULUM = {
        'beginner': {
            'fundamentals': [
                'futures-trading-pro/references/01-market-structure.md',
                'futures-trading-pro/references/04-risk-and-position-sizing.md',
                'futures-trading-pro/references/05-trading-psychology.md',
                'futures-trading-pro/references/08-decision-frameworks.md',
            ],
            'analysis': [
                'futures-trading-pro/references/02-technical-analysis.md',
                'futures-trading-pro/references/03-fundamentals-and-onchain.md',
            ],
            'risk_management': [
                'futures-trading-pro/references/04-risk-and-position-sizing.md',
                'futures-trading-pro/references/06-risk-indicators.md',
            ],
            'psychology': [
                'futures-trading-pro/references/05-trading-psychology.md',
                'futures-trading-pro/references/07-catastrophic-mistakes.md',
            ],
        },
        'intermediate': {
            'ml_ai': [
                'ai-trade-brain/references/01-feature-engineering.md',
                'ai-trade-brain/references/03-entry-exit-models.md',
                'ai-trade-brain/references/08-explainability.md',
            ],
            'indicator_design': [
                'indicator-forge/references/01-innovation-framework.md',
                'indicator-forge/references/02-trend-momentum-indicators.md',
                'indicator-forge/references/03-smc-ict-indicators.md',
            ],
            'backtesting': [
                'backtest-forge/references/01-testing-methodology.md',
                'backtest-forge/references/02-fee-slippage-modeling.md',
                'backtest-forge/references/04-walk-forward-analysis.md',
            ],
            'scalping': [
                'perp-scalper-pro/references/01-scalping-mechanics.md',
                'perp-scalper-pro/references/02-setup-catalog.md',
                'perp-scalper-pro/references/05-filters-and-gates.md',
            ],
        },
    }
    
    def get_curriculum(self, topic: str) -> List[str]:
        """Get the curriculum for a topic."""
        return self.CURRICULUM.get(self.user_level, {}).get(topic, [])
    
    def start_topic(self, topic: str):
        """Start learning a new topic."""
        self.topic = topic
        self.readings_assigned = self.get_curriculum(topic)
        self.readings_completed = []
    
    def mark_completed(self, reference: str):
        """Mark a reference as completed."""
        if reference in self.readings_assigned and reference not in self.readings_completed:
            self.readings_completed.append(reference)
    
    def get_next_reading(self) -> Optional[str]:
        """Get the next unread reference."""
        for ref in self.readings_assigned:
            if ref not in self.readings_completed:
                return ref
        return None
    
    def progress_pct(self) -> float:
        """Compute progress percentage."""
        if not self.readings_assigned:
            return 0
        return len(self.readings_completed) / len(self.readings_assigned) * 100
    
    def summary(self) -> str:
        """Generate a progress summary."""
        lines = [
            f"Learning Progress",
            f"Level: {self.user_level}",
            f"Topic: {self.topic}",
            f"Progress: {self.progress_pct():.0f}% ({len(self.readings_completed)}/{len(self.readings_assigned)})",
            "",
        ]
        
        for ref in self.readings_assigned:
            status = "✓" if ref in self.readings_completed else "☐"
            lines.append(f"  {status} {ref}")
        
        next_reading = self.get_next_reading()
        if next_reading:
            lines.append(f"\nNext: {next_reading}")
        else:
            lines.append("\nAll readings complete!")
        
        return "\n".join(lines)
```

---

## Final notes

The Learning workflow makes the 5-skill ecosystem accessible to users at all levels. Beginners start with fundamentals; advanced users dive into specialized topics. Trade Master tracks progress and guides the user through a structured curriculum.

The next file (`references/07-project-state.md`) covers project state management — saving and resuming work across sessions.
