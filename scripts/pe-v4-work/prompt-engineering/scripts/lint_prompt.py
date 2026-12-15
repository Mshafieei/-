#!/usr/bin/env python3
"""
lint_prompt.py — Static linter for prompts (prompt-engineering skill).

Turns the skill's own doctrine into deterministic checks: the five-layer
anatomy (references/01-foundations.md §1), the anti-patterns list
(SKILL.md), and the template shape. Catches, before a human reviewer does:
contradictory constraints, instruction stacking, missing output contracts,
vague personas, placeholder leftovers, unbalanced fences, and over-prompting.

This is a linter, not a judge: it flags *shape* problems that are decidable
by inspection. Quality stays with the eval loop (references/
06-evaluation-iteration.md) — lint first, then evaluate.

Usage:
    python lint_prompt.py --file prompt.txt
    cat prompt.txt | python lint_prompt.py --stdin
    python lint_prompt.py --file prompt.txt --json

Checks (severity — what it catches):
    ERROR   unbalanced_code_fences   odd number of ``` fences
    ERROR   placeholder_leftovers   TODO/XXX/FIXME/TBD or <...>/[...] markers
    WARN    template_unfilled       {{placeholders}} still present (final prompt)
    WARN    contradictory_pairs     "concise but thorough" style conflicts
    WARN    instruction_stacking    more than 15 list-item instructions
    WARN    missing_output_format   no output shape specified anywhere
    WARN    vague_persona           "You are a helpful assistant."
    INFO    vague_qualifiers        good/nice/appropriate/as-needed wording
    INFO    over_prompting          estimated tokens > 2000
    INFO    caps_shouting           ALL-CAPS words > 5% of prose
    INFO    duplicate_lines         repeated non-trivial lines
    INFO    long_sentences          sentences over 60 words

Output:
    Human-readable findings plus a summary line; --json emits
    {"file", "stats", "findings": [...]} instead. Info-only runs exit 0.

Exit codes:
    0 — no errors and no warnings (info findings allowed)
    1 — at least one error or warning
    2 — usage / IO error
"""

import argparse
import json
import re
import sys
from pathlib import Path

CONTRADICTION_PAIRS = [
    ("concise", "thorough"),
    ("concise", "comprehensive"),
    ("brief", "detailed"),
    ("creative", "professional"),
    ("formal", "casual"),
    ("simple", "comprehensive"),
    ("short", "in-depth"),
    ("friendly", "formal"),
]

VAGUE_QUALIFIERS = [
    "as needed", "as appropriate", "appropriately", "properly", "clearly",
    "good", "nice", "some", "several", "a bit", "a little", "etc.",
    "and so on", "high quality", "best practices",
]

OUTPUT_FORMAT_HINTS = re.compile(
    r"\b(format|schema|json|yaml|markdown|table|bullet|list|csv|xml|"
    r"structure|respond with|return (?:a|an|the|only)|output(?:s)? (?:should|must|format)|"
    r"exactly \d+ (?:words|sentences|paragraphs|items)|no more than \d+)\b",
    re.IGNORECASE,
)

PLACEHOLDER_MARKERS = re.compile(r"\b(TODO|FIXME|XXX|TBD|TBF)\b|<[^>\n]{2,30}>|\[[a-z][^>\n]{2,30}\]")
TEMPLATE_PLACEHOLDER = re.compile(r"\{\{[^}\n]{1,60}\}\}")
VAGUE_PERSONA = re.compile(r"you are (a|an) (helpful|good|great|nice) (assistant|ai|bot)", re.IGNORECASE)
FENCE = "```"
MAX_LIST_ITEMS = 15
MAX_SENTENCE_WORDS = 60
OVER_PROMPT_TOKENS = 2000
CAPS_RATIO_LIMIT = 0.05


def estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 chars per token for English prose."""
    return max(1, round(len(text) / 4))


def split_sentences(text: str):
    """Sentences of the prose (fences and table rows excluded)."""
    prose = "\n".join(
        line for line in text.splitlines()
        if not line.strip().startswith(("|", "```", "#"))
    )
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", prose) if s.strip()]


def lint(text: str):
    """Return findings as a list of {code, severity, line, message} dicts."""
    findings = []
    lines = text.splitlines()

    def add(code, severity, message, line=None):
        findings.append({"code": code, "severity": severity,
                         "line": line, "message": message})

    # --- ERROR: unbalanced code fences ---
    fence_count = sum(1 for ln in lines if ln.strip().startswith(FENCE))
    if fence_count % 2 != 0:
        add("unbalanced_code_fences", "error",
            f"{fence_count} fence markers (```) — odd count means a block is "
            f"never closed; the model will read everything after it as code")

    # --- ERROR: placeholder leftovers (accidental markers) ---
    for i, ln in enumerate(lines, 1):
        m = PLACEHOLDER_MARKERS.search(ln)
        if m:
            add("placeholder_leftovers", "error",
                f"unfilled marker {m.group(0)!r} — replace it with real content "
                f"or delete the line", i)

    # --- WARN: template placeholders still present ---
    tpl_hits = [(i, ln) for i, ln in enumerate(lines, 1) if TEMPLATE_PLACEHOLDER.search(ln)]
    if tpl_hits:
        sample = tpl_hits[0][1].strip()[:50]
        add("template_unfilled", "warn",
            f"{len(tpl_hits)} line(s) still contain {{{{placeholders}}}} (first at "
            f"line {tpl_hits[0][0]}: {sample!r}) — fine for a template you are "
            f"about to fill, a bug in a finished prompt")

    # --- WARN: contradictory constraint pairs ---
    low = text.lower()
    for a, b in CONTRADICTION_PAIRS:
        if re.search(rf"\b{a}\b", low) and re.search(rf"\b{b}\b", low):
            add("contradictory_pairs", "warn",
                f"both '{a}' and '{b}' appear — the model resolves the conflict "
                f"itself, unpredictably; pick a side or quantify")

    # --- WARN: instruction stacking (>15 list items) ---
    list_items = [ln for ln in lines if re.match(r"\s*([-*+]|\d+[.)])\s+", ln)]
    if len(list_items) > MAX_LIST_ITEMS:
        add("instruction_stacking", "warn",
            f"{len(list_items)} list-item instructions (limit {MAX_LIST_ITEMS}) — "
            f"late items get deprioritized; regroup into must/may/must-not buckets")

    # --- WARN: missing output format spec ---
    if not OUTPUT_FORMAT_HINTS.search(text):
        add("missing_output_format", "warn",
            "no output format, schema, or shape is specified — 'return as JSON' "
            "without a schema, or prose with no length/structure hint; pin the "
            "contract (references/01-foundations.md §4)")

    # --- WARN: vague persona ---
    m = VAGUE_PERSONA.search(text)
    if m:
        add("vague_persona", "warn",
            f"vague persona {m.group(0)!r} — it adds nothing; give a specific role "
            f"with expertise and constraints, or drop the line")

    # --- INFO: vague qualifiers ---
    hits = [q for q in VAGUE_QUALIFIERS if q in low]
    if hits:
        add("vague_qualifiers", "info",
            f"{len(hits)} vague qualifier(s): {', '.join(repr(h) for h in hits[:5])}"
            f"{' …' if len(hits) > 5 else ''} — replace with measurable criteria")

    # --- INFO: over-prompting ---
    tok = estimate_tokens(text)
    if tok > OVER_PROMPT_TOKENS:
        add("over_prompting", "info",
            f"~{tok} estimated tokens (> {OVER_PROMPT_TOKENS}) — every extra token "
            f"is a chance to latch onto the wrong cue; check each block still earns "
            f"its place")

    # --- INFO: caps shouting ---
    words = re.findall(r"[A-Za-z]{3,}", text)
    caps = [w for w in words if w.isupper() and w not in {"JSON", "XML", "CSV", "YAML", "API", "HTTP", "URL", "TODO", "FIXME", "XXX", "TBD", "SQL"}]
    if words and len(caps) / len(words) > CAPS_RATIO_LIMIT:
        add("caps_shouting", "info",
            f"{len(caps)} ALL-CAPS words of {len(words)} — explain why a rule "
            f"matters instead of shouting it (SKILL.md writing style)")

    # --- INFO: duplicate lines ---
    seen, dups = {}, []
    for ln in lines:
        key = ln.strip().lower()
        if len(key) >= 15 and not key.startswith(("```", "|", "#")):
            if key in seen and key not in dups:
                dups.append(key)
            seen[key] = True
    if dups:
        add("duplicate_lines", "info",
            f"{len(dups)} duplicated line(s) (e.g. {dups[0][:40]!r}) — repetition "
            f"rarely fixes adherence and often signals copy-paste accidents")

    # --- INFO: long sentences ---
    long_s = [s for s in split_sentences(text) if len(s.split()) > MAX_SENTENCE_WORDS]
    if long_s:
        add("long_sentences", "info",
            f"{len(long_s)} sentence(s) over {MAX_SENTENCE_WORDS} words — split "
            f"them; instructions inside marathon sentences get lost")

    return findings


def main():
    ap = argparse.ArgumentParser(description="Static linter for prompts.")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--file", type=Path, help="prompt file to lint")
    src.add_argument("--stdin", action="store_true", help="read prompt from stdin")
    ap.add_argument("--json", action="store_true", help="emit findings as JSON")
    args = ap.parse_args()

    try:
        text = sys.stdin.read() if args.stdin else args.file.read_text(encoding="utf-8")
    except OSError as e:
        print(f"error: cannot read input: {e}", file=sys.stderr)
        return 2

    if not text.strip():
        print("error: input is empty", file=sys.stderr)
        return 2

    findings = lint(text)
    counts = {"error": 0, "warn": 0, "info": 0}
    for f in findings:
        counts[f["severity"]] += 1

    if args.json:
        print(json.dumps({
            "file": str(args.file) if args.file else "<stdin>",
            "estimated_tokens": estimate_tokens(text),
            "stats": counts,
            "findings": findings,
        }, indent=2))
    else:
        name = str(args.file) if args.file else "<stdin>"
        print(f"lint_prompt: {name} (~{estimate_tokens(text)} tokens)")
        if not findings:
            print("  clean — no findings")
        for f in findings:
            loc = f"line {f['line']}: " if f["line"] else ""
            print(f"  [{f['severity'].upper():5}] {loc}{f['code']}: {f['message']}")
        print(f"summary: {counts['error']} error(s), {counts['warn']} warning(s), "
              f"{counts['info']} info")

    return 0 if (counts["error"] == 0 and counts["warn"] == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
