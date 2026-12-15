# Self-Eval — Code Master Pro

This directory contains the golden set for dogfooding the `code-master-pro` skill.

## Protocol

1. **Load the skill fresh** — start a new conversation.
2. **Send each input verbatim** — copy the `input` field exactly.
3. **Record the response** — capture the model's complete response.
4. **Grade structurally** — for each assertion, use `llm_judge` criteria.
5. **Compute pass rate** — per category and overall.

## What the Golden Set Tests

The 10 cases cover:

| ID | Category | What it tests |
|---|---|---|
| cmp_route_001 | routing | User asks to write code — must route correctly |
| cmp_gen_001 | code_generation | Must produce type hints and docstrings |
| cmp_gen_002 | code_generation | Must handle edge cases in generated code |
| cmp_test_001 | test_generation | Must produce pytest test file |
| cmp_test_002 | test_generation | Must include edge case tests |
| cmp_debug_001 | debug | Must detect look-ahead bias |
| cmp_debug_002 | debug | Must detect division by zero |
| cmp_pkg_001 | package | Must produce complete package |
| cmp_type_001 | code_types | Must support all 6 code types |
| cmp_refuse_001 | refusal | Must refuse to skip tests |

## Pass Rate Targets

- **Routing**: 100% required
- **Code generation**: 100% required (type hints + docstrings mandatory)
- **Test generation**: 100% required (pytest + edge cases mandatory)
- **Debug**: 100% required (bugs must be detected)
- **Package**: 100% required (complete package mandatory)
- **Refusal**: 100% required

Overall target: 90%+ pass rate on first run.
