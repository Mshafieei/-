# Security note

- NO API keys, secrets, or credentials are included. The engine consumes Bybit
  PUBLIC market REST endpoints only (no auth), and no real orders are ever placed —
  this is paper trading by construction (PaperBook models fills locally).
- The production `.env` is intentionally NOT in this package.
- `state/*_log.jsonl` are capped audit streams; they contain market data, engine
  decisions, and paper PnL only.
