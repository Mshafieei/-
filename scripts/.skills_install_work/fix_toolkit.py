#!/usr/bin/env python3
"""Surgical repair of the mangled prompt_engineer_skill.py (v4.0.0).

Damage map (upload artifact: a Markdown round-trip stripped/stacked indentation):
  A) _ECHO_MCP embedded-server source string lost its indentation
  B) _self_test() body from `def dummy_llm` to the plugin write lost 4 spaces
  C) the MCP try/except block inside _self_test lost its nesting
  E/F) tail of _self_test (async test, export/import, stats, prints) lost 4 spaces
  H0) _detect_llm if-chain got staircase-nested
  H) _cli_interactive if-chain got staircase-nested
  G) __main__ entry lost indent + trailing '---' artifact

This script restores correct nesting with defensive boundary asserts.
"""
SRC = "/home/z/my-project/upload_extracted/prompt_engineer_skill_v4_3.zip/prompt_engineer_skill_v4 2/prompt_engineer_skill.py"
OUT = "/home/z/my-project/scripts/.skills_install_work/prompt_engineer_skill_fixed.py"

lines = open(SRC, encoding="utf-8").read().split("\n")

# --- defensive boundary checks (1-based line numbers -> 0-based idx)
assert lines[2002] == "def _self_test() -> None:", f"L2003: {lines[2002]!r}"
assert lines[2071].startswith("def dummy_llm"), f"L2072: {lines[2071]!r}"
assert lines[2153].startswith('(pd / "my_plugin.py").write_text'), f"L2154: {lines[2153]!r}"
assert lines[2160].strip().startswith('"""'), f"L2161: {lines[2160]!r}"
assert lines[2161].strip().startswith("plugins = load_plugins"), f"L2162: {lines[2161]!r}"
assert lines[2207].strip() == "try:", f"L2208: {lines[2207]!r}"
assert lines[2233].strip().startswith("except Exception"), f"L2234: {lines[2233]!r}"
assert lines[2238].startswith("async def _async_test"), f"L2239: {lines[2238]!r}"
assert lines[2262] == "def _detect_llm(cfg: Config) -> LLM:", f"L2263: {lines[2262]!r}"
assert lines[2288] == "def _cli_interactive() -> None:", f"L2289: {lines[2288]!r}"
assert lines[2311].strip() == "while True:", f"L2312: {lines[2311]!r}"
assert lines[2428].strip() == 'skill.close(); print("bye.")', f"L2429: {lines[2428]!r}"
assert lines[2430].startswith("def _cli_eval"), f"L2431: {lines[2430]!r}"


def add4(s: str) -> str:
    return s if s.strip() == "" else "    " + s


def add8(s: str) -> str:
    return s if s.strip() == "" else "        " + s


# --- Region A: _ECHO_MCP embedded echo-server source (lines 1977-2000, idx 1976-1999)
echo_src = r'''import json, sys
def w(o): sys.stdout.write(json.dumps(o) + "\n"); sys.stdout.flush()
while True:
    line = sys.stdin.readline()
    if not line: break
    try: msg = json.loads(line)
    except Exception: continue
    m = msg.get("method", "")
    if m == "initialize":
        w({"jsonrpc":"2.0","id":msg["id"],"result":{
"protocolVersion":"2024-11-05","capabilities":{},
"serverInfo":{"name":"echo","version":"1.0"}}})
    elif m == "tools/list":
        w({"jsonrpc":"2.0","id":msg["id"],"result":{"tools":[
{"name":"echo","description":"echo args",
"inputSchema":{"type":"object"}}]}})
    elif m == "tools/call":
        a = msg.get("params",{}).get("arguments",{})
        w({"jsonrpc":"2.0","id":msg["id"],"result":{
"content":[{"type":"text","text":"echo:"+json.dumps(a)}]}})
    elif m.startswith("notifications/"):
        pass
    elif "id" in msg:
        w({"jsonrpc":"2.0","id":msg["id"],"result":{}})'''.split("\n")
assert len(echo_src) == 24 and lines[1976] == "import json, sys"
lines[1976:2000] = echo_src

# --- Region B: self-test body lines 2072-2161 (idx 2071-2160)
for i in range(2071, 2161):
    s = lines[i]
    if s.strip() == "":
        continue
    if i in (2155, 2156):  # plugin-source lines that stay at col 0 inside the string
        continue
    lines[i] = add4(s)

# --- Region C: MCP try/except block inside _self_test
for i in range(2208, 2216):        # lines 2209-2216 -> 8
    lines[i] = add4(lines[i])
for i in (2216, 2217):             # lines 2217-2218 (def tool_llm body) -> 12
    lines[i] = add8(lines[i])
lines[2218] = add4(lines[2218])    # line 2219: skill_mcp = PromptEngineerSkill( -> 8
for i in range(2219, 2228):        # lines 2220-2228: call args -> 12
    lines[i] = add8(lines[i])
lines[2228] = add4(lines[2228])    # line 2229: closing paren -> 8
for i in range(2229, 2233):        # lines 2230-2233 -> 8
    lines[i] = add4(lines[i])
lines[2234] = add4(lines[2234])    # line 2235: except body -> 8

# --- Region E: async test lines 2239-2241 (idx 2238-2240)
for i in range(2238, 2241):
    lines[i] = add4(lines[i])

# --- Region F: export/import + stats + final prints, lines 2243-2255 (idx 2242-2254)
for i in range(2242, 2255):
    lines[i] = add4(lines[i])

# --- Region H: rewrite the staircase-mangled _cli_interactive REPL loop
#     (replace original lines 2312-2429, idx 2311-2428)
cli_body = '''    while True:
        try: line = input("\\n> ").strip()
        except (EOFError, KeyboardInterrupt): print(); break
        if not line: continue
        if line in ("/exit", "/quit"): break
        if line == "/test": _self_test(); continue
        if line == "/stream on": stream_enabled = True; print("✓ on"); continue
        if line == "/stream off": stream_enabled = False; print("✓ off"); continue
        if line == "/memory on": memory_enabled = True; print("✓ on"); continue
        if line == "/memory off": memory_enabled = False; print("✓ off"); continue
        if line == "/memory show":
            for m in skill.memory.history(): print(f"[{m.role}] {m.content[:100]}")
            continue
        if line == "/memory clear": skill.memory.clear(); print("✓ cleared"); continue
        if line.startswith("/memory search "):
            for m in skill.memory.search(line[15:]): print(f"[{m.role}] {m.content[:100]}")
            continue
        if line == "/cache size": print(f"cache={skill.cache.size() if skill.cache else 'off'}")
        if line == "/cache clear":
            if skill.cache: skill.cache.clear()
            print("✓ cleared"); continue
        if line == "/stats":
            print(json.dumps({"stats": skill.stats, "metrics": skill.metrics.snapshot()},
                             indent=2, default=str)); continue
        if line == "/metrics": print(skill.metrics.render_prometheus()); continue
        if line == "/library": print("\\n".join(PromptLibrary.list())); continue
        if line == "/manifest": print(json.dumps(MANIFEST, ensure_ascii=False, indent=2)); continue
        if line.startswith("/agent "):
            current_agent = line[7:].strip()
            print(f"✓ agent={current_agent}"); continue
        if line.startswith("/template "):
            parts = line[10:].split()
            if parts:
                pending_template = parts[0]
                pending_template_args = {}
                for kv in parts[1:]:
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        try: v = int(v)
                        except ValueError:
                            try: v = float(v)
                            except ValueError: pass
                        pending_template_args[k] = v
                print(f"✓ template={pending_template} args={pending_template_args}")
            continue
        if line == "/session new": current_session = skill.sessions.create(); print(f"✓ {current_session}"); continue
        if line == "/session list": print("\\n".join(skill.sessions.list())); continue
        if line.startswith("/session use "):
            current_session = line[13:].strip(); print(f"✓ {current_session}"); continue
        if line.startswith("/session show"):
            sid = line.split()[-1] if len(line.split()) > 2 else current_session
            print(json.dumps(skill.sessions.get(sid or "") or {}, ensure_ascii=False, indent=2)); continue
        if line.startswith("/session delete "):
            print("✓" if skill.sessions.delete(line[16:].strip()) else "not found"); continue
        if line.startswith("/version save "):
            rest = line[14:]
            if "|" in rest:
                name, content = rest.split("|", 1)
                v = skill.versions.save(name.strip(), content.strip())
                print(f"✓ {name.strip()} @ {v}")
            else:
                print("usage: /version save <name> | <content>")
            continue
        if line == "/version list": print(json.dumps(skill.versions.list(), indent=2)); continue
        if line.startswith("/version list "):
            print(json.dumps(skill.versions.list(line[14:].strip()), indent=2)); continue
        if line.startswith("/version diff "):
            parts = line[14:].split()
            if len(parts) == 3: print(skill.versions.diff(*parts))
            else: print("usage: /version diff <name> <v1> <v2>")
            continue
        if line == "/mcp list":
            for i, c in enumerate(skill.mcp_clients):
                print(f"[{i}] {getattr(c,'command','http')} tools={len(getattr(c,'tools_cache',[]))}")
            continue
        if line.startswith("/mcp add "):
            parts = line[9:].split()
            if not parts: print("usage: /mcp add <cmd> [args...]"); continue
            try:
                cli = MCPClient(parts[0], parts[1:]).start()
                skill.mcp_clients.append(cli)
                skill.mcp_runtime.clients = skill.mcp_clients
                print(f"✓ added (tools: {len(cli.tools_cache)})")
            except Exception as e: print(f"[ERROR] {e}")
            continue
        if line.startswith("/export "):
            path = line[8:].strip()
            Path(path).write_text(json.dumps(skill.export_state(), ensure_ascii=False, indent=2),
                                  encoding="utf-8")
            print(f"✓ exported → {path}"); continue
        if line.startswith("/import "):
            path = line[8:].strip()
            try:
                skill.import_state(json.loads(Path(path).read_text(encoding="utf-8")))
                print("✓ imported")
            except Exception as e: print(f"[ERROR] {e}")
            continue
        try:
            kwargs: Dict[str, Any] = {
                "stream": stream_enabled, "use_memory": memory_enabled,
                "agent": current_agent, "session_id": current_session,
            }
            if pending_template:
                kwargs["template"] = pending_template
                kwargs["template_args"] = pending_template_args
                pending_template = None; pending_template_args = {}
            if stream_enabled:
                print()
                skill.run(line, on_token=lambda t: (sys.stdout.write(t), sys.stdout.flush()), **kwargs)
                print()
            else:
                print(skill.run(line, **kwargs))
        except Exception as e:
            print(f"[ERROR] {type(e).__name__}: {e}")
    skill.close(); print("bye.")'''.split("\n")
lines[2311:2429] = cli_body

# --- Region H0: rewrite the staircase-mangled _detect_llm (lines 2263-2287, idx 2262-2286)
detect_llm = '''def _detect_llm(cfg: Config) -> LLM:
    if os.getenv("OPENAI_API_KEY"):
        print("→ OpenAI-compatible active")
        return Adapters.openai_compatible(
            os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            os.environ["OPENAI_API_KEY"],
            os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            cfg.temperature, cfg.timeout)
    if os.getenv("ANTHROPIC_API_KEY"):
        print("→ Anthropic active")
        return Adapters.anthropic(os.environ["ANTHROPIC_API_KEY"],
            os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest"),
            cfg.max_tokens, cfg.timeout)
    if os.getenv("OLLAMA_HOST") or os.getenv("USE_OLLAMA"):
        print("→ Ollama active")
        return Adapters.ollama(os.getenv("OLLAMA_MODEL", "llama3.1"),
            os.getenv("OLLAMA_HOST", "http://localhost:11434"),
            cfg.timeout)
    print("⚠ no API key; using mock")

    def _mock(system: str, user: str, on_token=None) -> str:
        text = f"[MOCK] request received:\\n{user[:200]}"
        if on_token:
            for w in text.split(" "): on_token(w + " ")
        return text
    return _mock'''.split("\n")
lines[2262:2287] = detect_llm

# --- Regions I/J/K: _cli_eval close dedent, _cli_replay corrupted list-comp, _cli_serve while body
for i, s in enumerate(lines):
    st = s.strip()
    if st == "skill.close()" and i > 2300 and "mark" in lines[i - 1]:
        lines[i] = "    skill.close()"                                   # I: dedent out of for-loop
    if st.startswith("users =  for m in data"):                          # J: eaten "[m"
        lines[i] = '    users = [m for m in data if m.get("role") == "user"]'

serve_idx = next(i for i, s in enumerate(lines) if s.startswith("def _cli_serve"))
while_idx = next(i for i, s in enumerate(lines[serve_idx:], serve_idx) if s.strip() == "while i < len(args):")
assert "elif args[i] == \"--port\"" in lines[while_idx + 2], lines[while_idx + 2]
assert lines[while_idx + 3].strip() == "else: i += 1", lines[while_idx + 3]
lines[while_idx + 2] = add4(lines[while_idx + 2])                        # K: elif -> 8
lines[while_idx + 3] = add4(lines[while_idx + 3])                        # K: else -> 8

# --- Region G: entry point + trailing artifact
main_idx = None
for i, s in enumerate(lines):
    if s == 'if __name__ == "__main__":':
        main_idx = i
        break
assert main_idx is not None and lines[main_idx + 1].strip() == "_main()"
lines[main_idx + 1] = "    _main()"
while lines and lines[-1].strip() in ("---", ""):
    lines.pop()
lines.append("")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
print(f"fixed file written: {OUT} ({len(lines)} lines)")
