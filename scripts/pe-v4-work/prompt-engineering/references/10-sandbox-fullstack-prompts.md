# 10 — Prompting Web-Dev Agents in a Sandbox

Most prompt engineering targets what the model *says*. This file targets what the
model *does to a machine*: prompts that drive coding agents which build and run
web applications inside a constrained environment — a preview sandbox with one
exposed port, ephemeral command sessions, and a gateway the agent never sees.
Get these prompts wrong and the code is often correct while the product is
unusable: the server dies when the build command ends, the page calls a port
the browser can't reach, the agent declares "done" on an app nobody can open.

The general principle: **a coding agent can only respect constraints it has
been told about, and can only claim what it has verified.** Everything in this
file is an application of that sentence. The environment facts live in the
prompt (Template 1), "done" is a machine-checked gate (Template 2), processes
that must outlive a command get explicit lifetime rules (Template 3), the
shipped code inherits the environment's network shape (Template 4), and
failures route through a structured diagnostic loop (Template 5).

The concrete constraints below are the Z.ai sandbox's (the sibling
**fullstack-dev** skill owns the executor-side mechanics; **site-deploy** owns
publishing). But write the templates as if for any sandbox: port number,
gateway behavior, and process rules become `{{placeholders}}` — the patterns
are the durable part. These templates build on the instruction hierarchy of
`01-foundations.md` §7, the tool-use loops of `03-rag-and-tools.md` §5, agent
goal-drift rules of `04-agent-design.md` §7, and the verify-don't-claim
discipline of `06-evaluation-iteration.md` §1–2.

---

# Template: Environment Contract Block

## When to use

Any prompt that drives an agent building, editing, or running software inside
a constrained runtime: a preview sandbox, a container, a CI runner, a managed
workspace. The test is simple — does the environment behave differently from a
developer laptop in ways the agent cannot discover by reading the repo? If
yes, those differences belong *in the prompt*, stated as facts, not left for
the agent to infer. An agent that guesses about its environment guesses
wrong in the most expensive places: port selection, process lifetime, and
what URL the user can actually visit.

The environment contract is a *system-prompt* block, not a per-task message:
it applies to every task the agent will ever run in this environment, and
per-task repetition invites drift (one task prompt forgets the block, and that
is exactly the task that fails).

## Template

```
[ENVIRONMENT CONTRACT — facts about this runtime, authoritative]

Topology:
- This app runs behind a gateway that exposes exactly one port: {{port}}.
  Pages, APIs, WebSocket, and SSE all go through that one port, same origin.
- Serve on 0.0.0.0:{{port}}. The user's browser cannot reach any other
  port or host you start.
- A separate backend service must sit BEHIND the {{port}} server (proxied),
  never called directly from the browser.
- The gateway sends a different Host header than localhost. If the dev
  server validates hosts, allow any host.

Serving rules:
- `/` must answer HTTP 200 directly — no redirect, no splash interstitial.
  Static assets load from the root path.

Process lifetime:
- Each command runs in its own session. When a command ends, every process
  it started that is not detached is stopped. A server meant to keep
  running MUST be started detached (see the process directive).
- Keep the server running across task steps; restart it only when its
  configuration changes, not after every edit.

User-facing URLs:
- Never give the user a localhost / 127.0.0.1 / port URL — those are
  internal. The user views the app through {{user_facing_surface}}.
```

## Example filled

```
[ENVIRONMENT CONTRACT — facts about this runtime, authoritative]

Topology:
- This app runs behind a gateway that exposes exactly one port: 3000.
  Pages, APIs, WebSocket, and SSE all go through that one port, same origin.
- Serve on 0.0.0.0:3000. The user's browser cannot reach any other
  port or host you start.
- A separate backend service must sit BEHIND the port-3000 server (proxied),
  never called directly from the browser.
- The gateway sends a different Host header than localhost. If the dev
  server validates hosts, allow any host.

Serving rules:
- `/` must answer HTTP 200 directly — no redirect, no splash interstitial.
  Static assets load from the root path.

Process lifetime:
- Each command runs in its own session. When a command ends, every process
  it started that is not detached is stopped. A server meant to keep
  running MUST be started detached (see the process directive).
- Keep the server running across task steps; restart it only when its
  configuration changes, not after every edit.

User-facing URLs:
- Never give the user a localhost / 127.0.0.1 / port URL — those are
  internal. The user views the app through the Preview Panel.
```

Why "authoritative" and why state the *reason* (gateway, command sessions)?
Because agents generalize: an agent told only "use port 3000" will still
"fix" a port conflict by moving to 3001 — reasonable on a laptop, fatal here.
The reason converts a rule the agent might override into a fact it won't.

## Common mistakes

- **Omitting the contract because "the agent will figure it out."** The
  environment is invisible from inside the repo. The two most common
  downstream failures — blank previews and unreachable APIs — are both
  contract omissions, not code bugs.
- **Putting the contract in the task prompt.** Task prompts change per
  request; the contract must outlive all of them. System-prompt placement
  also gets the model's strongest instruction weighting
  (`08-glm-specific.md` §2).
- **Stating rules without reasons.** "Never move ports" reads as a style
  preference; "the gateway exposes only this port, so nothing else is
  reachable from outside" reads as physics. Agents override preferences;
  they work around physics.

---

# Template: Operational Definition of Done

## When to use

Whenever the prompt asks the agent to build, change, or fix a running system —
which is the default for web-app agents. The failure this template kills:
the agent reports "the app is running" based on having *started* it, when
nobody has *verified* it. LLM agents are constitutionally optimistic about
their own output; without a checkable gate, "done" means "I ran the command
without reading the error."

The definition of done is a list of machine-checkable gates: each gate is a
command plus the exact expected observation. If a gate cannot be phrased as
"run X, expect Y," it is not a gate — it is a wish. This is the same
discipline as eval assertions (`06-evaluation-iteration.md` §2), applied to
operations instead of outputs.

## Template

```
[DEFINITION OF DONE — verify, then report; never claim without evidence]

Before reporting success on any task that touches the running app, pass
ALL gates, in order:

1. START: the dev server is running detached (process directive), log at
   {{log_file}}.
2. SERVE: run the health check as its OWN command, after the command that
   started the server has returned:
     {{health_check_command}}
   Expected: {"status":"ready"}. Any other status comes with a "hint" —
   follow the hint, fix, and re-check. Do not report success on a
   non-ready status.
3. CLEAN LOG: the health check reports no new errors in {{log_file}}.
4. NO LEAKS: the shipped code contains no localhost/127.0.0.1/host:port
   URLs (topology rules).
5. USER PATH: tell the user where to look ({{user_facing_surface}}), not
   an internal URL.

If a gate fails after two fix attempts, report exactly: which gate, what
you tried, the check output, and your best diagnosis. "Almost done" is a
reportable state; unverified "done" is not.
```

## Example filled

```
[DEFINITION OF DONE — verify, then report; never claim without evidence]

Before reporting success on any task that touches the running app, pass
ALL gates, in order:

1. START: the dev server is running detached (process directive), log at
   /home/z/my-project/dev.log.
2. SERVE: run the health check as its OWN command, after the command that
   started the server has returned:
     node /home/z/my-project/skills/fullstack-dev/scripts/preview-check.mjs \
       --log /home/z/my-project/dev.log
   Expected: {"status":"ready"}. Any other status comes with a "hint" —
   follow the hint, fix, and re-check. Do not report success on a
   non-ready status.
3. CLEAN LOG: the health check reports no new errors in dev.log.
4. NO LEAKS: the shipped code contains no localhost/127.0.0.1/host:port
   URLs (topology rules).
5. USER PATH: tell the user where to look (the Preview Panel), not an
   internal URL.

If a gate fails after two fix attempts, report exactly: which gate, what
you tried, the check output, and your best diagnosis. "Almost done" is a
reportable state; unverified "done" is not.
```

The "own command" rule in gate 2 is subtle and worth its precision: inside
the starting command, a server that is about to be killed still answers
requests — a chained check (`npm run dev & sleep 2; check`) reports ready
for a preview that goes blank moments later. The gate must run after the
command that started the server has fully returned, so the check observes
the server in the state it will actually persist in.

## Common mistakes

- **"Done" gates that no machine can check.** "The app works," "the UI
  looks good" — a gate must be a command plus an expected observation.
  Anything subjective either gets a proxy command (screenshot diff, DOM
  assertion) or is explicitly listed as human review.
- **Checking from inside the starting command.** The chained-check trap
  above: the server answers, the check passes, the command ends, the
  sandbox kills the server. Always separate the start command from the
  check command.
- **Reporting the attempt instead of the result.** "I started the server
  and it should be live" fails gate 2 silently. The report template
  ("which gate, what I tried, the check output") makes unverifiable claims
  structurally impossible to write.

---

# Template: Long-Running Process Directive

## When to use

Whenever the agent must leave a process running after its command ends — a
dev server, a file watcher, a tunnel, a job worker. The sandbox (and most
containerized runtimes) stops every process a command started, except
detached ones. The agent that doesn't know this will start a server with a
plain background `&`, watch it answer, report success, and leave the user
with a dead preview — the single most common sandbox failure mode.

The directive gives the exact detach incantation, because "run it in the
background" is not implementable correctly from general knowledge: the
obvious tool (`nohup`) is insufficient for Node-based dev servers, which
reset the very signal `nohup` relies on.

## Template

```
[PROCESS DIRECTIVE — starting anything that must keep running]

Start long-running processes detached, from their own command:

  cd {{project_dir}} && setsid nohup {{start_command}} > {{log_file}} 2>&1 < /dev/null &

Rules:
- setsid (new session) is what detaches; nohup alone is NOT enough —
  Node-based dev servers reset SIGHUP at startup, so `nohup {{start_command}} &`
  still dies when the command ends.
- Always redirect output to {{log_file}}: the log is how you and the health
  check detect errors later.
- Run the start command, let it return, then verify with the health check
  in a separate command (definition of done, gate 2).
- If the port is already busy: the holder is another process — stop that
  pid and start this project's server on the same port. NEVER move to a
  different port (the gateway exposes only {{port}}), and do not stop
  processes you did not start.
- Keep the server running across edits; restart only when its config
  changes. Hot reload covers code edits.
```

## Example filled

```
[PROCESS DIRECTIVE — starting anything that must keep running]

Start long-running processes detached, from their own command:

  cd /home/z/my-project && setsid nohup npm run dev > dev.log 2>&1 < /dev/null &

Rules:
- setsid (new session) is what detaches; nohup alone is NOT enough —
  Node-based dev servers reset SIGHUP at startup, so `nohup npm run dev &`
  still dies when the command ends.
- Always redirect output to dev.log: the log is how you and the health
  check detect errors later.
- Run the start command, let it return, then verify with the health check
  in a separate command (definition of done, gate 2).
- If the port is already busy: the holder is another process — stop that
  pid and start this project's server on the same port. NEVER move to a
  different port (the gateway exposes only 3000), and do not stop
  processes you did not start.
- Keep the server running across edits; restart only when its config
  changes. Hot reload covers code edits.
```

## Common mistakes

- **The plain `&` server.** Works beautifully during the command, dies the
  instant the command returns. If the user says "the preview worked for a
  second and went blank," this is almost always it — or its cousin,
  `nohup` without `setsid` on a Node server.
- **Restarting the server after every edit.** Needlessly drops the user's
  session state and adds seconds of dead preview per edit. State the
  restart-only-on-config-change rule explicitly, or the agent will "be
  safe" and restart constantly.
- **Killing whatever holds the port.** The port may be held by an unrelated
  process (another conversation's server, a platform service). The
  directive names the action precisely: identify the holder, stop it only
  if it is a stale web server, and never relocate the port.

---

# Template: Request Topology Rules

## When to use

Whenever the agent writes code that runs *in the user's browser* — fetch
calls, WebSocket clients, asset URLs. The trap: the agent reasons about
network layout from its own vantage point (the sandbox shell, where
`localhost:3001` answers fine) instead of the browser's (where only the
gateway port exists). Code that passes every in-shell test then fails for
every user. This template fixes the *shipped code's* network assumptions,
complementing Template 1, which fixes the *agent's*.

## Template

```
[REQUEST TOPOLOGY — rules for all code that runs in the user's browser]

- Use relative URLs only: `/api/items`, never `localhost`, `127.0.0.1`,
  an IP, or a `host:port` literal. The browser sees exactly one origin;
  everything must go through it.
- A service the page needs that isn't served from this origin yet goes
  BEHIND this origin: add a proxy route (e.g. `/api/**` → backend) in the
  {{port}} server. The browser never talks to any other host or port.
- WebSocket: build the address from the current page at runtime —
  `wss://…` when the page is https, `ws://…` when http — and reconnect
  on disconnect. Never hardcode a ws://host:port string.
- Static assets load from the root path.
```

## Example filled

```
[REQUEST TOPOLOGY — rules for all code that runs in the user's browser]

- Use relative URLs only: `/api/items`, never `localhost`, `127.0.0.1`,
  an IP, or a `host:port` literal. The browser sees exactly one origin;
  everything must go through it.
- A service the page needs that isn't served from this origin yet goes
  BEHIND this origin: add a proxy route (e.g. `/api/**` → backend) in the
  port-3000 server. The browser never talks to any other host or port.
- WebSocket: build the address from the current page at runtime —
  `wss://…` when the page is https, `ws://…` when http — and reconnect
  on disconnect. Never hardcode a ws://host:port string.

// Failing (passes in-shell, dead in the browser):
fetch("http://localhost:3001/api/items");

// Passing (same origin, gateway-compatible):
fetch("/api/items");   // → proxy rule in next.config / vite config
```

## Common mistakes

- **Testing from the shell and shipping.** `curl localhost:3001/api` works
  inside the sandbox — the failure only exists in the browser, which the
  agent never opens. The "NO LEAKS" gate in Template 2 exists precisely
  because this mistake is invisible to the agent's own tests.
- **Hardcoding the WebSocket scheme.** A `ws://` literal on an https page
  is blocked as mixed content. Deriving the scheme from
  `window.location.protocol` costs one line and survives both.
- **Giving the backend its own port "for now."** Every extra port is a
  delayed failure that surfaces only at demo time. Proxy it from the
  start; the proxy is three lines of config, the retrofit is a debugging
  session.

---

# Template: Environment Debugging Loop

## When to use

When the running app fails and the agent must diagnose it. The anti-pattern
this kills is prose-debugging: the agent guessing at causes ("maybe the
server didn't start?") instead of consulting the environment's structured
failure vocabulary. A well-built sandbox hands you a health check with a
status taxonomy — each status names a distinct failure with a distinct first
action. The prompt's job is to make the agent consume that taxonomy instead
of freestyle-guessing, and to keep user-facing reporting honest (the user
cannot act on "localhost:3000 is down"; they don't have a localhost).

This is the operations sibling of technique selection (the decision tree in
`SKILL.md`): match the symptom to the named status, execute its first
action, re-check, and only then escalate to open-ended debugging.

## Template

```
[ENVIRONMENT DEBUGGING LOOP — when the app fails]

1. Run the health check: {{health_check_command}}
2. Match the status to its first action:
   - not_listening → the server isn't running: start it detached
     (process directive), then re-check.
   - port_busy     → another process holds {{port}}: identify the pid,
     stop it if it is a stale server, start this project's server on the
     SAME port, re-check. Never change ports.
   - not_detached  → the server was started without setsid and will die
     when the command ends: kill it, restart with the detach incantation,
     re-check as a separate command.
   - http_error    → the server answers but not 200 on `/`: read
     {{log_file}}, fix the startup/compile error, re-check.
   - log_errors    → the page loads but the log shows new errors: read
     the reported lines, fix, re-check.
   - ready         → the environment is fine; the bug is in the app or
     the request topology. Continue ordinary debugging.
3. Repeat at most {{max_loops}} times. Still failing → report: the exact
   status, the hint text, what you tried, and what you suspect. Do not
   claim the app works while the check reports otherwise.
4. In every user-facing report, describe where the app is visible from
   ({{user_facing_surface}}) — never an internal URL.
```

## Example filled

```
[ENVIRONMENT DEBUGGING LOOP — when the app fails]

1. Run the health check:
   node /home/z/my-project/skills/fullstack-dev/scripts/preview-check.mjs \
     --log /home/z/my-project/dev.log
2. Match the status to its first action:
   - not_listening → the server isn't running: start it detached
     (process directive), then re-check.
   - port_busy     → another process holds 3000: identify the pid,
     stop it if it is a stale server, start this project's server on the
     SAME port, re-check. Never change ports.
   - not_detached  → the server was started without setsid and will die
     when the command ends: kill it, restart with the detach incantation,
     re-check as a separate command.
   - http_error    → the server answers but not 200 on `/`: read
     dev.log, fix the startup/compile error, re-check.
   - log_errors    → the page loads but the log shows new errors: read
     the reported lines, fix, re-check.
   - ready         → the environment is fine; the bug is in the app or
     the request topology. Continue ordinary debugging.
3. Repeat at most 3 times. Still failing → report: the exact status, the
   hint text, what you tried, and what you suspect. Do not claim the app
   works while the check reports otherwise.
4. In every user-facing report, describe where the app is visible from
   (the Preview Panel) — never an internal URL.
```

The status taxonomy turns a guessing game into a routing table. Note what
the loop deliberately excludes: restarting the machine-equivalent (the
sandbox), reinstalling dependencies, or "trying a different port" — the
three reflexes agents reach for when they lack a vocabulary for the actual
failure.

## Common mistakes

- **Skipping the check and reading the source instead.** The agent's
  instinct is to debug what it can see (code) rather than consult what it
  can't (the environment). The loop puts the check first precisely to break
  that instinct — five of six statuses are invisible in the source tree.
- **Unbounded retry loops.** Without a `{{max_loops}}` cap the agent
  cycles start → check → fail → start; each iteration costs the user a
  minute and teaches nothing. The cap forces escalation to an honest
  report, which is what a human can actually act on.
- **Reporting internal URLs to the user.** "The server is up at
  localhost:3000" is unfalsifiable for the user and false in the only
  sense that matters (they can't open it). Rule 4 exists because this is
  also a trust failure, not just a communication one.

---

# Selection table

| Symptom in the session | Template to apply |
|---|---|
| Agent writes correct code, app unreachable from outside | 1 (Environment Contract) + 4 (Request Topology) |
| Agent says "done / running" but user sees blank preview | 2 (Definition of Done) — gate 2 was skipped or chained |
| Preview works for a moment, then goes blank | 3 (Process Directive) — plain `&` or bare `nohup` on Node |
| Page loads, API calls fail in the browser (not in shell) | 4 (Request Topology) — absolute URL or extra port |
| Port conflict, agent wants to relocate the port | 1 + 3 — same port, stop the stale holder |
| Agent flails, guesses, reinstalls, "tries things" | 5 (Debugging Loop) — route symptoms through the taxonomy |
| User can't find the app / gets a localhost URL | 2 gate 5 + 5 rule 4 — user-facing surface only |

**Sibling skills.** In the Z.ai sandbox these prompts have an executor twin:
the **fullstack-dev** skill runs the server and preview mechanics, and
**site-deploy** publishes a ready app to a public URL. This file owns the
prompt side — what to write so *any* agent in *any* constrained runtime
behaves like a good citizen of that runtime. When the target environment is
this specific sandbox, keep the two in sync: the placeholders here
(`{{port}}`, `{{health_check_command}}`, `{{log_file}}`) should be filled
with the current values the fullstack-dev skill documents, not invented.

**Interaction with the rest of this skill.** The environment contract is a
system-prompt block — write it with the layer discipline of
`01-foundations.md` §1–2 and the instruction-hierarchy rules of §7. The
definition of done is an eval — it inherits the assertion discipline of
`06-evaluation-iteration.md` §2, and after any edit to these prompts the
fingerprint procedure (06 §9) applies unchanged. If the coding agent is
itself spawned as an isolated subagent, its task prompt follows the
**subagent-skill-creator** skill; embed the contract and gates *inside*
that task prompt.
