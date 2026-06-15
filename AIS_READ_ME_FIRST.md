# AIS_READ_ME_FIRST.md - MANDATORY INIT ROUTINE

**CRITICAL WORKFLOW RULE:** At the absolute beginning of EVERY "day" of work, new session, or when resuming after any break (including after user messages like "Restarted"), you MUST read this entire file FIRST before doing ANYTHING else. This prevents memory loss, ensures consistency, and captures all accumulated knowledge/skills from the project history.

Do not skip this. Re-read relevant sections as needed during the session.

## Project Overview
- **Lathe**: A sophisticated local narrative "game" driven by a multi-agent LLM system (no mocks in normal play; real models only via ollama/llama-cpp/mlx).
- Core loop (in `src/lathe/skeleton/`):
  - Storyteller creates a 3-beat plan from player's desire (now includes dedicated Proofreader/Editor pass on the plan itself for achievability).
  - Narrator generates beat text (following plan + recent + player action).
  - Proofreader + Editor polish each beat's text (enforce plan fidelity, agency, structure, no CJK, English-only, second-person "You", desire presence, etc.).
  - After 3 beats: Judge assesses player's performance/style.
  - Narrator writes conclusive Epilogue (influenced by Judge).
- TUI (in `src/lathe/main.py`): Two-pane ASCII interface (LIVE left = clean story/narrative/player inputs; BACKSTAGE right = mechanics, agent conversations, editing traces, profiles, debug, plans). Scrollable panes, end-of-game prompt to save full record dumping BOTH columns.
- Other modes: `lathe new`, file-based for AI self-play (`run_file_session`), server, human (legacy rich mode).
- Sandboxing: Strict on macOS (no IP packets; controlled ollama via UDS). Use `--no-auto-ollama` + manual `OLLAMA_HOST=unix:///tmp/lathe-ollama.sock ollama serve` in separate tab.
- Entity memory: Abstract tracking (player always present; desire entities like "dragon" seeded early). Updated via LLM resolution.
- Version: Currently 0.6.0 in pyproject.toml. This commit feels like 0.9.0-alpha (big polish on agents, TUI, routing, CJK, plan proofing).
- Philosophy: Minimal prompts (style priming + examples > rules), hyperparameters for abliterated models, "AI for everything" (critics, entity resolution, plan review), clean separation of story (LIVE) vs. lathe (BACKSTAGE).

## Setup and Running (Every New Terminal / "Day")
1. `cd /Users/abcd/.grok/worktrees/abcd-projects/the-lathe-of-heaven-2/Lathe`
2. `source .venv/bin/activate`
3. If needed: `python -m pip install -e '.[ollama]'` (or `.[llama_cpp]` for GGUF; `.[mlx]` etc.)
4. **For controlled/safe ollama (required for TUI/human with --no-auto-ollama to respect sandbox)**:
   - In a **separate terminal tab** (Cmd+T): 
     - `make stop-ollama` or manual: `pkill -9 -x ollama || true`; launchctl bootout commands for agents.
     - `OLLAMA_HOST=unix:///tmp/lathe-ollama.sock ollama serve`
   - Back in main tab: `export OLLAMA_HOST=unix:///tmp/lathe-ollama.sock`
   - `ollama pull <model>` if needed (e.g., richardyoung/qwen3-14b-abliterated:latest or GGUF).
5. Run:
   - TUI (recommended for play): `lathe tui --no-auto-ollama` (or with `--model /path/to.gguf`)
   - Classic: `lathe new --no-auto-ollama`
   - Self-play direct (no binary): See AI_PLAY_WORKFLOW.md (use `create_narrator`, `run_file_session` with debug=True for rich logs).
   - Tests: `PYTHONPATH=src python3 -m pytest tests/ -q --tb=no` or the full mocked TUI e2e test.
6. **ALWAYS after any restart/machine issues**: Re-kill ollama, re-export OLLAMA_HOST, verify venv.

Use `./bin/lathe` wrapper if PATH is set (see README). Direnv or `source ./update` (if present) can simplify activation.

## Key Files and Architecture
- `src/lathe/skeleton/narrator.py`: Narrator class, plan_story (with plan proofreading), generate_beat, _do_editing_phase (Proofreader->Editor loop), entity tracking, _call_client/_generate (debug prints).
- `src/lathe/skeleton/prompts.py`: All build_*_prompt (opening, continuation, proofread, editor, storyteller, plan_*, judge, epilogue, entity, adaptive beat). Strict English/CJK rules, plan achievability checks, agency hooks, etc.
- `src/lathe/skeleton/conversation.py`: run_conversation (3-beat loop + Judge + Epilogue), Transcript, adaptive plan_beat calls for later beats.
- `src/lathe/main.py`: CLI parsers (lots of flags), _run_tui_game + _curses_main (panes, split writer with _is_extra routing, scrolling, chargen, wrapped generate for progress bars, end-game record save).
- `src/lathe/llm.py`: Clients (Ollama, LlamaCpp, Mock), get_client (GGUF auto-detects llama-cpp), ensure_ollama_server, error handling (improved for 404/model issues).
- `README.md`: User docs, setup, flags.
- `AI_PLAY_WORKFLOW.md`: Self-play / AI direct execution details.
- `tests/test_integration.py`: Full end-to-end mocked TUI test (chargen + 3-beat + adaptive + epilogue with predetermined keys), client selection tests, CLI tests.
- `ai/`: Diaries, feature ideas, commented records, creative works, research. Review for history.
- Other: MAXIMS.md, pyproject.toml (version, extras).

**Routing in TUI**: _TuiSplitWriter + _is_extra sends model conversations (storyteller/proof/editor/judge/plan responses, even without debug), CJK, server noise, long internals, prompt leakage to BACKSTAGE only. Basic phase markers (e.g. --- Beat X ---) allowed in LIVE for coherent story. Direct append_live for player echoes/chargen/saves.

**Proofreading**:
- Per-beat text: generate_beat (raw) -> _do_editing_phase (PROOFREADER notes -> EDITOR revision). Notes go *only* to Editor, not back to main Narrator generation.
- Initial plan: plan_story -> _do_plan_proofreading (PLAN_PROOFREADER + PLAN_EDITOR).
- Strong CJK/English enforcement + safety stripping.
- Narrator does *not* currently see per-beat proof notes (see pending features below).

Debug defaults to False (sub-agent responses still emitted tagged for BACKSTAGE routing).

## CLI Flags (Document These!)
From main.py parsers (new/tui/human/server share most; some server-specific):
- `--version`: Show version.
- `--backend`: ollama (default), mlx, llama-cpp.
- `--model`: Main model (ollama tag or /path/to.gguf; GGUF forces llama-cpp backend).
- `--log-prompts`: Log full prompts (to stdout/BACKSTAGE).
- `--debug`: Enable rich [DEBUG] agent details (prompts, responses, editing rounds, entity). Routed to BACKSTAGE in TUI. Default: False.
- `--temperature`, `--top-p`, `--repeat-penalty`, `--top-k`: Sampling params.
- `--no-auto-ollama`: Skip auto-start of ollama server (use manual controlled UDS as above).
- `--ollama-cmd`: Path to ollama binary (default "ollama").
- `--sandbox` / `--airgapped`: Sandbox control (airgapped deprecated/suppressed).
- Sub-model flags (for speed; fall back to main/proof):
  - `--proofreader-model`
  - `--editor-model`
  - `--storyteller-model`
  - `--judge-model`
- `--log-file`: Clean story only (excludes --debug). For archiving.
- File mode (for AI/autonomous play):
  - `--file`, `--file-in`, `--file-out`, `--file-backstage`
- Server mode (TCP or file):
  - `--host`, `--port`, `--server` subcommand.
- TUI/Human specific: `--tui` (or `lathe tui` subcommand), chargen via TUI big box.
- Hidden: `--print-sandbox-profile`.

See full argparse in `src/lathe/main.py` (parsers for new, tui, human, server). Dispatch in `main()` function. Errors are graceful (exit 0 to protect terminal).

**Usage tips**: `lathe tui --debug --no-auto-ollama --model <tag-or-gguf>` for rich BACKSTAGE. For GGUF: install `.[llama_cpp]`, pass path (no ollama needed).

## Current State & Polish (as of this "doc day")
- Great spot: Full 3-beat + adaptive planning (plan_beat for beats 2/3 based on actual prior actions + wish), plan proofreading, TUI with scrolling + record save (dumps both panes), improved split routing (model convos/CJK to BACK only, debug=False default), CJK rejection in prompts/stripping, entity memory, sandbox UDS.
- Tests pass (including full mocked TUI e2e with 3 actions exercising new logic).
- No naked bodies / off-topic; kept name/gender + rich details box.
- Integration tests prove no explosions; real runs use controlled ollama.
- Pending features (see below; do NOT implement yet - just track).
- This commit: Only docs + this file + big commit. Bump feels like 0.9.0-alpha (impressive polish).

**No code changes today** per instructions. Focus: docs, flags doc, this init file, commit.

## Pending Features / Changes (Write Down - Remind User at Start of Every Session)
From user (this session):
- **Agent Memory / Notepads**: Each agent (Storyteller, Narrator, Proofreader, Editor, Judge) should carry a sizable "notepad" (internal state/memory). Track overall story state, past mistakes, player style, desire elements, etc. This makes them true agents (not stateless per-call). Prevents repeating errors. Narrator should see Proofreader's notes (to update *his* notes meaningfully).
- **Narrator Sees Proofreader Notes**: Explicitly feed proof notes (from per-beat _do_editing_phase) back into the Narrator's context/prompts so it can learn/update its own "notepad" or future generations. (Plan already gets proofread; extend to text.)

Track these in future sessions. Add more as they arise. Review ai/feature ideas/ and diaries.

## Other Reminders / Knowledge to Preserve
- Always prefer UDS for ollama in TUI runs (`--no-auto-ollama` + export).
- TUI split: LIVE = story only (player + narrator). BACKSTAGE = everything else + debug.
- Proofreader is key guard (plan + text + CJK + agency + structure).
- Commit discipline: Use git; tag before big changes.
- History: See ai/ (diaries record plays, bugs, ideas), AI_PLAY_WORKFLOW.md, previous conversations in session logs (but rely on this file + code/docs).
- If machine issues: Restart finder/ollama as needed; re-setup terminal per above.
- Versioning: Update pyproject.toml on releases; this is alpha-quality but functional/polished.

If you forget anything: Re-read this file + grep for key terms (e.g., "notepad", "proof", "BACKSTAGE", "debug").

End of init. Proceed with session after full read.
