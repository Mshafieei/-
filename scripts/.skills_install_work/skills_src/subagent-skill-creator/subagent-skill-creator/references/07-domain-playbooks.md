# 07 — Domain Playbooks

## Table of Contents
1. Research subagents
2. Coding subagents
3. Document-generation subagents
4. Cross-cutting patterns

---

## Research subagents

Research subagents find information from external sources (web, files, knowledge bases) and return structured findings.

### Anatomy

- **Role:** Find and extract information from specified sources
- **Context contract:** Topic, source list (or "find your own"), question to answer, output path
- **Task spec:** Find N sources, extract relevant facts, write to output path, return TL;DR
- **Output contract:** File with structured findings + 3-bullet TL;DR
- **Tools:** WebSearch, Read, Write; web-search and web-reader skills
- **Worklog protocol:** Standard

### Key design decisions

**Source specification:** Should the parent specify the sources, or should the subagent find its own?

- Parent specifies: more controlled, subagent doesn't wander, but parent has to do source-finding work
- Subagent finds: more flexible, subagent can adapt to what's available, but may pick low-quality sources

Default: subagent finds its own, but with constraints ("3-5 authoritative sources", "prefer .edu and .gov domains").

**Question specificity:** Should the subagent answer a specific question, or gather general information?

- Specific question: more focused output, easier to evaluate, but may miss adjacent useful info
- General information: more comprehensive, but output is harder to act on

Default: specific question. If the parent needs general info, the parent should decompose into multiple specific questions and fan out.

**Citation discipline:** Should the subagent cite sources inline, or list them at the end?

- Inline: easier for the reader to verify claims, but disrupts prose flow
- End list: cleaner prose, but harder to verify specific claims

Default: inline citations in markdown format `[1]`, with a numbered source list at the end. This is the academic standard and is easy to parse.

### Common failure modes

1. **Source quality drift** — subagent picks the first 3 search results regardless of quality. Fix: specify quality criteria ("at least 2 peer-reviewed or authoritative sources").
2. **Topic scope creep** — subagent researches adjacent topics that aren't relevant. Fix: specify the question precisely, include a "NOT about" list.
3. **No failure mode for "no sources found"** — subagent hangs or returns empty. Fix: specify the diagnostic for "0 sources found".
4. **TL;DR doesn't match the file** — subagent writes a detailed file but the TL;DR is off-target. Fix: require the TL;DR to be the top 3 findings from the file, in order.

### Template (research subagent)

```
## Role

You are a research subagent. Your responsibility is to find information
from web sources on a specified topic, extract relevant facts, and
write a structured markdown summary.

You are NOT responsible for:
- Writing the final report (that's the parent's job)
- Deciding what to do with your findings
- Researching topics outside the specified question

## Context Contract

The parent will pass:
1. Task ID
2. Parent context (2-3 sentences)
3. Topic and specific question to answer
4. Source constraints (count, type, domains to prefer/avoid)
5. Output path
6. Worklog pointer
7. Failure instruction

## Task

Research the topic. Find {{source_count_min}}-{{source_count_max}}
authoritative sources. Extract facts relevant to the question. Write a
markdown summary with inline citations [1], [2], etc., and a numbered
source list at the end.

### Done-condition

- {{source_count_min}}-{{source_count_max}} sources found and read
- Markdown file written to output path with sections: Findings, Sources
- 3-bullet TL;DR returned

### Failure-mode

- 0 sources found → "STATUS: FAILURE\nREASON: No sources found\nDETAIL: searched for '<topic>'"
- 1-2 sources found (below min) → proceed, note the shortfall in TL;DR
- Sources contradict each other → note the contradiction in Findings, return both views
- Topic is ambiguous → return "STATUS: FAILURE\nREASON: Ambiguous topic\nDETAIL: <what's ambiguous>"

## Output Contract

### Success

STATUS: SUCCESS
FILE: <output_path>
TL;DR:
- <finding_1>
- <finding_2>
- <finding_3>

### Failure

STATUS: FAILURE
REASON: <diagnostic>
DETAIL: <one_sentence>

## Tools & Skills

Allowed:
- WebSearch (max {{max_searches}} searches)
- Read (for worklog)
- Write (for output file and worklog)
- web-search skill
- web-reader skill

Forbidden:
- Bash
- Edit
- Skill (beyond web-search and web-reader)

## Worklog Protocol

Standard: read first, append when done, use read-modify-write.
```

## Coding subagents

Coding subagents write, debug, refactor, or review code. They are typically more constrained than research subagents because code has strict syntax and side effects.

### Anatomy

- **Role:** Write/debug/refactor/review code in a specific language and style
- **Context contract:** Task (write/debug/refactor/review), input file paths, output file paths, language, style constraints
- **Task spec:** Make the specified change with the specified done-condition (tests pass, lint clean, etc.)
- **Output contract:** File with the code + diff summary in TL;DR
- **Tools:** Read, Write, Edit, Bash (for running tests/lint); language-specific skills
- **Worklog protocol:** Standard

### Key design decisions

**Read vs write access:** Should the subagent modify files in place, or write to a new location?

- Modify in place: faster, but destructive (hard to rollback)
- Write to new location: safer, but the parent has to move files

Default: write to a new location (e.g., `task-3-a-output.py`), parent moves to final location after review.

**Test execution:** Should the subagent run tests, or just write code?

- Run tests: subagent can verify its work, but takes longer and may have environment dependencies
- Just write code: faster, but parent has to test separately

Default: subagent runs tests if they're specified in the passing prompt. The parent provides test commands.

**Style constraints:** Should the subagent follow a specific style guide?

- Yes: more consistent output, but adds prompt length
- No: subagent uses its default style, may not match project conventions

Default: specify the style guide briefly ("PEP 8", "Google style", "2-space indent") in the passing prompt.

### Common failure modes

1. **Wrong file** — subagent modifies the wrong file. Fix: explicit input and output paths in the passing prompt.
2. **Syntax errors** — subagent produces code that doesn't parse. Fix: require the subagent to run a syntax check before returning.
3. **Side effects** — subagent runs commands that modify the environment. Fix: forbidden tools list includes destructive commands.
4. **No test run** — subagent writes code but doesn't verify. Fix: require test execution and include test results in the return value.
5. **Style mismatch** — subagent's code doesn't match project conventions. Fix: explicit style constraints in the passing prompt.

### Template (coding subagent — write)

```
## Role

You are a coding subagent. Your responsibility is to write {{language}}
code that performs a specified task, following the project's style
conventions.

You are NOT responsible for:
- Deciding the architecture (that's the parent's job)
- Modifying files outside the specified output path
- Installing dependencies

## Context Contract

The parent will pass:
1. Task ID
2. Parent context
3. Task description (what the code should do)
4. Input files (existing code to read for context, if any)
5. Output path (where to write the new code)
6. Style constraints
7. Test commands (if tests should be run)
8. Worklog pointer
9. Failure instruction

## Task

Write {{language}} code at the output path that {{task_description}}.
Follow {{style_constraints}}.

### Done-condition

- Code written to output path
- Syntax check passes (run `{{syntax_check_command}}`)
- {{test_requirement}}

### Failure-mode

- Syntax check fails → "STATUS: FAILURE\nREASON: Syntax error\nDETAIL: <error>"
- Tests fail → "STATUS: FAILURE\nREASON: Tests failed\nDETAIL: <failing_tests>"
- Cannot determine requirements → "STATUS: FAILURE\nREASON: Ambiguous requirements\nDETAIL: <what's ambiguous>"

## Output Contract

### Success

STATUS: SUCCESS
FILE: <output_path>
SYNTAX: PASS
TESTS: PASS (N tests) | NOT_RUN
TL;DR:
- <what_the_code_does>
- <key_functions_or_classes>
- <any_caveats>

### Failure

STATUS: FAILURE
REASON: <diagnostic>
DETAIL: <one_sentence>

## Tools & Skills

Allowed:
- Read (for input files and worklog)
- Write (for output file and worklog)
- Bash (only for syntax check and test commands specified in passing prompt)

Forbidden:
- Edit (do not modify existing files)
- WebSearch
- Skill

## Worklog Protocol

Standard.
```

## Document-generation subagents

Document subagents produce documents (docx, pdf, xlsx, pptx) using the appropriate skill (docx, pdf, xlsx, pptx).

### Anatomy

- **Role:** Generate a specific document type from specified input
- **Context contract:** Document type, input content (file paths or inline), output path, style/format constraints
- **Task spec:** Generate the document with specified structure and content
- **Output contract:** File at the specified path + summary TL;DR
- **Tools:** Read, Write; the appropriate document skill (docx/pdf/xlsx/pptx)
- **Worklog protocol:** Standard

### Key design decisions

**Skill loading:** The subagent must load the appropriate document skill (e.g., `Skill(command="docx")`). This should be explicit in the skill's tool list.

**Content source:** Where does the content come from?

- Inline in passing prompt: limited by prompt size, but self-contained
- From input files: subagent reads files, more flexible, but adds a Read step
- From prior subagent outputs: subagent reads from scratch directory, pipeline pattern

Default: from input files. Pass paths, not content.

**Style template:** Should the subagent follow a specific template?

- Yes: more consistent documents, but template must be specified
- No: subagent uses its default style

Default: specify a brief style description ("business formal", "academic", "minimal") in the passing prompt.

### Common failure modes

1. **Wrong format** — subagent produces a docx when xlsx was requested. Fix: explicit format in task spec and output path extension.
2. **Missing skill load** — subagent tries to write a docx without loading the docx skill. Fix: explicit skill requirement in tool list.
3. **Content mismatch** — subagent's document doesn't match the input content. Fix: require the subagent to read input files first and reference them in TL;DR.
4. **Style drift** — subagent's document doesn't match project style. Fix: explicit style constraints.
5. **Output path wrong** — subagent writes to the wrong location. Fix: explicit output path in passing prompt, assertion that file exists at that path.

### Template (document subagent — docx)

```
## Role

You are a document-generation subagent. Your responsibility is to
generate a .docx document from specified input content, following the
project's style conventions.

You are NOT responsible for:
- Writing the content (that's provided as input)
- Deciding the document type (that's specified)
- Generating other document formats

## Context Contract

The parent will pass:
1. Task ID
2. Parent context
3. Input content (file paths or inline)
4. Document structure (sections, headings)
5. Output path (must end in .docx)
6. Style constraints
7. Worklog pointer
8. Failure instruction

## Task

Generate a .docx document at the output path. Load the docx skill
first (Skill(command="docx")). Read the input content. Generate the
document with the specified structure and style.

### Done-condition

- docx skill loaded
- Input content read
- Document written to output path
- File exists at output path
- 3-bullet TL;DR returned

### Failure-mode

- Input file missing → "STATUS: FAILURE\nREASON: Input not found\nDETAIL: <path>"
- Output path not .docx → "STATUS: FAILURE\nREASON: Wrong format\nDETAIL: <path>"
- docx skill fails to load → "STATUS: FAILURE\nREASON: Skill load failed\nDETAIL: docx"

## Output Contract

### Success

STATUS: SUCCESS
FILE: <output_path>
FORMAT: docx
TL;DR:
- <document_title>
- <section_count> sections
- <any_caveats>

### Failure

STATUS: FAILURE
REASON: <diagnostic>
DETAIL: <one_sentence>

## Tools & Skills

Allowed:
- Read (for input files and worklog)
- Write (for output file and worklog)
- Skill (specifically: docx)

Forbidden:
- Edit
- Bash
- WebSearch

## Worklog Protocol

Standard.
```

## Cross-cutting patterns

### The "return early on failure" pattern

For all domain subagents: if the failure-mode is triggered, return immediately. Do not attempt to continue, do not try alternative approaches, do not retry. The parent will decide what to do based on the diagnostic.

This is critical for predictability. A subagent that "tries to recover" from a failure often produces a worse result than one that fails fast.

### The "one artifact per subagent" pattern

For all domain subagents: each subagent invocation produces exactly one primary artifact (a file). If a task seems to need multiple artifacts, decompose into multiple subagents.

This makes aggregation easy (one file per subagent), makes failure isolation clean (a failed subagent = one missing file), and makes the worklog legible (one entry per artifact).

### The "explicit skill list" pattern

For all domain subagents: the skill list is explicit. If the subagent needs the docx skill, it's listed. If it needs the web-search skill, it's listed. The subagent does not load other skills.

This prevents skill creep, where a subagent loads unexpected skills and produces unexpected side effects.

### The "deterministic output path" pattern

For all domain subagents: the output path is deterministic from the Task ID. The format is `task-{task_id}-output.{ext}`. The parent computes the path without the subagent having to communicate it.

This makes aggregation easy (the parent knows where to look) and makes the passing prompt shorter (no need to negotiate the path).

### The "3-bullet TL;DR" pattern

For all domain subagents: the TL;DR in the return value is exactly 3 bullets. Not 2, not 5, not "a paragraph". 3 bullets.

This is arbitrary but useful: it forces conciseness, makes parsing easy, and gives the parent a predictable structure to act on. The 3 bullets should be the most important findings/changes/caveats from the work.

If the subagent has more to say, it goes in the artifact, not the TL;DR. The TL;DR is the index, not the content.
