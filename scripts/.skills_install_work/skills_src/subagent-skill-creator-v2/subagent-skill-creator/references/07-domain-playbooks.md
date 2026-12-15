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

### Template

The full copy-paste skill body for a research subagent lives in
`08-templates.md` → **Template 1: Research subagent** (skill body, passing
prompt template, return format, worked example, common mistakes). It is not
repeated here — this file owns the *design decisions*, 08 owns the *template
bodies*. Edit the template in 08; keep the decision log here in sync if a
decision changes.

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

### Template

The full copy-paste skill body for a coding subagent (write variant) lives in
`08-templates.md` → **Template 2: Coding subagent (write)**. The code-review
variant is **Template 3: Code review subagent** — also in 08. Design decisions
above explain *why* those templates look the way they do; the bodies themselves
are maintained only in 08 to avoid divergence.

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

### Template

The full copy-paste skill body for a document-generation subagent (.docx
variant) lives in `08-templates.md` → **Template 4: Document generation
subagent (docx)**. For pdf / xlsx / pptx variants, run the bundled skeleton
generator: `python scripts/generate_skeleton.py --name my-doc-agent --type pdf|xlsx|pptx`
(the generator now scaffolds all three in addition to docx). Design decisions
above apply to every document format; only the skill name and file checks change.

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
