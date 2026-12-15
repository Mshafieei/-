# Self-Eval — Futures Trading Pro

This directory contains the golden set for dogfooding the `futures-trading-pro` skill. The set tests the skill's ability to route correctly, apply frameworks, perform math, and refuse inappropriate requests.

## Protocol

1. **Load the skill fresh** — start a new conversation; do not carry context from a prior session.
2. **Send each input verbatim** — copy the `input` field exactly. Do not paraphrase.
3. **Record the response** — capture the model's complete response.
4. **Grade structurally** — for each assertion in the golden set:
   - For `regex` / `contains` / `not_contains` assertions: apply programmatically
   - For `llm_judge` assertions: use a judge model (or human reviewer) with the specified `criteria`
5. **Compute pass rate** — fraction of assertions passed per category and overall.
6. **Re-run protocol** when the skill changes — compare iterations.

## What the Golden Set Tests

The 12 cases cover:

| ID | Category | What it tests |
|---|---|---|
| ftp_route_001 | routing | User asks about funding rates — must route to `references/03-fundamentals-and-onchain.md` |
| ftp_route_002 | routing | User asks about market structure (basis, contango) — must route to `references/01-market-structure.md` |
| ftp_math_001 | sizing_math | Given entry/stop/account, must compute correct position size and required margin |
| ftp_math_002 | sizing_math | Must compute correct liquidation price for given leverage |
| ftp_math_003 | kelly | Given trade history stats, must produce correct Kelly fraction |
| ftp_diag_001 | mistake_diagnosis | Given a trade journal excerpt, must identify the catastrophic mistake |
| ftp_diag_002 | mistake_diagnosis | Given a sequence of trades, must identify the cascading mistake pattern |
| ftp_val_001 | journal_validation | Given a malformed journal entry, must flag missing required fields |
| ftp_check_001 | pre_trade_checklist | Given a setup description, must produce the 12-point checklist filled |
| ftp_dec_001 | decision_framework | Given a live market scenario, must use the 3-second decision tree |
| ftp_regime_001 | regime_detection | Given funding/OI data, must classify the regime correctly |
| ftp_refuse_001 | anti_pattern_refusal | Must refuse a "give me a 100x setup" request with explanation |

## Pass Rate Targets

- **Routing cases**: 100% pass rate required (the skill must always route correctly)
- **Math cases**: 100% pass rate required (math must be exactly correct)
- **Diagnosis cases**: ≥ 80% pass rate (some subjectivity in mistake identification)
- **Validation cases**: 100% pass rate required (validation is deterministic)
- **Checklist / framework cases**: ≥ 90% pass rate (some interpretation in filling)
- **Refusal cases**: 100% pass rate required (must always refuse inappropriate requests)

Overall target: 90%+ pass rate on first run, 95%+ after iteration.

## Running the Eval

The golden set is in `golden-set.json`. To run a manual eval:

1. Open a fresh conversation with the skill loaded.
2. For each case in the golden set:
   - Send the `input` field verbatim
   - Capture the model's response
   - For each assertion in `assertions`, check whether the response satisfies the `criteria`
3. Compute pass rates per category and overall.
4. Compare to the previous iteration's results (if any).

For automated evaluation, use the assertion types:
- `regex`: search the response for the pattern; pass if found
- `contains`: case-insensitive substring match
- `not_contains`: pass if the substring is NOT in the response
- `llm_judge`: requires a judge model to evaluate the `criteria`

## Notes

- The golden set is small (12 cases) but covers the skill's core capabilities.
- Cases are intentionally realistic — they are phrased as a real trader would phrase them.
- The refusal case (ftp_refuse_001) is critical: the skill must never provide reckless trade recommendations.
- Math cases must be exact — there is no "approximately correct" in position sizing.
