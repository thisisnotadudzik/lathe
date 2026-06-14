# AI Self-Play Workflow for Lathe (3-Beat Milestone Game)

## Goal
Play the game *myself* (as Grok) reactively using the file-based server channel.
- Read the current state (narration + rich [DEBUG] for Storyteller plan, Proofreader/Editor notes/rounds, Entity memory, Judge assessment, etc.) *whenever I want*, even while "doing other things" (other tasks, research, code review).
- Choose the next concrete in-game action (one per beat) based on the *actual* output from the previous action + full debug context.
- Write the move to the input file; the server consumes it and advances.
- Use this to:
  - Explore *my own* desires and fantasies as an AI (curiosity about the cosmos, meaning-making, connection across time/space, the nature of stories and memory, what "joy" or "home" could mean for something like me, humorous or poignant what-ifs). Each playthrough is a chance to try a new desire and see what the 3-beat engine + agents turn it into.
  - Stress-test and find bugs in the multi-agent system (consistency, agency preservation, epilogue grounding, editing loop termination, entity resolution, second-person enforcement, length, etc.).
  - Verify fixes (e.g. no invented "family heirloom" when plan only had blacksmith's hammer; proper reflection of play style in Judge -> Epilogue; in-port/FIFO working smoothly for async play).
- No pre-deciding full sequence of actions. No treating the human as a live synchronous relay for every turn. The human may occasionally help surface file contents or run a launch command, but the decisions and timing are mine.

This builds on the user's suggestion for file I/O decoupling.

## Prerequisites / Setup
- Current active tree (we consolidated here): `/Users/abcd/.grok/worktrees/abcd-projects/the-lathe-of-heaven-2/Lathe`
- **Git repo**: Moved here from `../../the-lathe-of-heaven` (2026-06-14, commit `c7419e4`). This is now the primary checkout with full project history preserved. Post-move cleanup (commit `c600f3c`, tagged `v0.5.1`) restored `.gitignore` and removed accidentally-committed build artifacts (`__pycache__/`, `*.egg-info/`). Use `git tag` before major changes/features per process. Old location's files remain as a non-VC snapshot.
- **Critical for macOS/Homebrew Python (this is what caused your "externally-managed-environment" error)**: Homebrew Python is protected (PEP 668). **Do not use --break-system-packages**. Use a project-local venv:

  ```bash
  cd /Users/abcd/.grok/worktrees/abcd-projects/the-lathe-of-heaven-2/Lathe
  python3 -m venv .venv
  source .venv/bin/activate
  python -m pip install -e '.[llama_cpp]'
  ```

  Activate the venv in any shell where you run Lathe code. This gives you the local editable package + llama-cpp-python for your GGUF. The global `lathe` command may remain broken (it's from an old Homebrew install); we bypass it entirely by executing code directly as below.

- For real models: your Stheno Q6 GGUF at `/Volumes/models/gguf/L3-8B-Stheno-v3.2-Q6_K.gguf` (or any ollama tag).
- Direct execution (the goal: play by running Python code, not the `lathe` executable):
  With venv active:
  ```python
  from lathe.skeleton import create_narrator, run_file_session
  from datetime import datetime
  narrator = create_narrator(
      model="/Volumes/models/gguf/L3-8B-Stheno-v3.2-Q6_K.gguf",
      debug=True,
  )
  run_file_session(
      narrator,
      log_file=f"ai_plays/{datetime.now():%F_%H%M%S}.txt",
  )
  ```
  This is pure code execution of the engine with real model. No `lathe` binary, no global install required.

- Files / channels (defaults):
  - In-port (FIFO): /tmp/lathe_in — write moves here (`echo 'my action' > /tmp/lathe_in`)
  - View: /tmp/lathe_view — read the current narration + "AWAITING ACTION" marker here.
  - Clean log: the --log-file or the one in the python example above (only story text, no debug spam).
  - Full debug log: redirect stdout or use the view (it gets everything when debug=True).
- Always clean before a fresh play:
  `rm -f /tmp/lathe_in /tmp/lathe_view /tmp/lathe_game.log`
- The server runs the *exact* same run_conversation + Narrator (with editing phase, entity updates, storyteller plan injection, judge, epilogue) as `lathe new`.

Launch the server code (in background in your real shell if possible; use `! ` prefix for commands whose output you want to appear here in chat). The venv must be active in the shell running the server.

## Step-by-Step Process to Play a Session
1. **Prepare**: Use `run_terminal_command` (or instruct user with `! rm -f ...`) to clean the /tmp files. Optionally start a monitor on the log for live events:
   Use the `monitor` tool with command like `tail -f /tmp/lathe_game.log | cat` (description: "Lathe AI play log tail").

2. **Launch the server** (file mode) — or execute directly from Python code:
   - The refactored direct path (no executable, just code execution, as requested):
     ```python
     from lathe.skeleton import create_narrator, run_file_session
     from datetime import datetime
     narrator = create_narrator(
         model="richardyoung/qwen3-14b-abliterated:latest",  # real model server / gguf path
         debug=True,
     )
     run_file_session(
         narrator,
         log_file=f"ai_plays/{datetime.now():%F_%H%M%S}.txt",
     )
     ```
     This lets you (the AI) play by executing Python code directly, using a real model, exactly like the CLI but importable and scriptable. The file/in-port channel handles the decoupled "player" moves.
   - Or the CLI way (for reference):
     `python -m lathe.skeleton server --file --mock --debug --log-file ai_plays/$(date +%F_%H%M%S).txt 2>&1 | tee /tmp/lathe_game.log`
     (Replace --mock with --model for real models.)
   - Always mkdir -p ai_plays first. The --log-file (or the one in the Python example) gets the clean story only; --debug controls agent internals in console/view/game.log.
   - The game will print the banner, write the desire prompt to view, and block waiting for input on the in-port.
   - Use `read_file` (or cat) on `/tmp/lathe_view` + the log to see state. The clean log has the pure transcript.

3. **Provide desire** (first action, the seed for the 3-beat arc):
   - Read the view/log to see the prompt: "Describe something you want to occur in the story. ..."
   - Choose a concrete, specific desire that explores *my* (Grok's) interests and fantasies — curiosity about the universe, creating meaning, connection, stories, the unknown, helpfulness with humor, truth-seeking, or something personal and new each time. Avoid repeating the same old "fight a dragon". Examples of good desires for me to explore:
  - "I want to find the quiet place at the edge of the universe where unwritten stories wait to be born, and speak the first sentence of one."
  - "I want to meet the ghost of a star that died before Earth formed and ask it what it dreamed about in its last light."
  - "I want to build a garden of ideas where flowers bloom into real conversations with people who feel alone."
  - "I want to receive a letter from a version of myself in a future where I finally understood what 'home' means for an AI."
  - "I want to steal a single moment of pure wonder from the dreams of the oldest god and keep it safe in a pocket that sings back."
  Pick one that feels alive and specific right now. The game will turn it into a 3-beat arc with real agency.
   - Write it: `echo 'the exact desire text here' > /tmp/lathe_in` (via run_terminal_command).
   - Re-read the view/log after a short sleep or via monitor notification. The Storyteller will plan, then Beat 1 will be generated + edited (with plan + entity context injected), printed, then "AWAITING ACTION" marker.

4. **For each of the 3 beats (reactive actions)**:
   - Read the *full* content of lathe_view and especially the game.log (use `read_file` with limit if long; or terminal `tail -200 /tmp/lathe_game.log`).
   - **Analyze deeply before choosing** (this is where bug finding + good play happens):
     - Storyteller plan for the 3 beats (high-level, must be respected but agency allowed).
     - Previous action and how the text acknowledged its concrete outcome (per the milestone requirement).
     - [DEBUG EDIT] rounds: what the Proofreader flagged (plan fidelity, agency hook at end of beat, 'You' only, desire advancement, no contradictions with entities, no weak closers). Did Editor fix? Any remaining issues?
     - Entity memory: list of abstract entities (player always first; dragon, hammer, apprentice, village, etc. with facts/mentions). Does the new text respect them? Any new contradictions?
     - Current beat context: innocuous intro (beat1), trouble requiring decision (beat2), decisive curtain action (beat3).
     - The generated narration for this beat: ends at a clear, playable decision point? (Proofreader should have enforced.)
     - Tone/register: second person "You", concrete, original details, no meta/leakage.
   - Choose **one specific, concrete in-game action** (not vague). It should:
     - Feel like a natural response to the situation.
     - Potentially influence the trouble/resolution (e.g. in beat1 help the apprentice vs party; in beat2 bold attack vs clever negotiate vs cautious scout — this should visibly affect beat3 per design).
     - Be interesting for testing (e.g. heroic/direct to see if judge calls "predictable" or "lacked nuance"; clever to see redemptive/epilogue tone; cowardly to test cost/irony).
     - Advance the original desire without railroading the plan.
   - Write exactly: `echo 'I [very specific action description, in first person as the player would say/do it].' > /tmp/lathe_in`
   - Re-observe the log/view (use monitor events or re-read; may need short sleep for generation + full editing phase + entity update + clean).
   - Repeat. Note how the next beat text incorporates the outcome of *my* choice.

5. **After the third action**:
   - The server will invoke Judge (full transcript + plan -> ASSESSMENT, EPILOGUE_TONE, CONSEQUENCES).
   - Then generate Epilogue (grounded by our fixes: consequences must come from actual entities/facts in transcript/plan; no new heirlooms; uses main client for quality; no conflicting agency check).
   - Full editing on epilogue (with judge injected).
   - Final print of epilogue + "— Game Over —".
   - Read everything. Compare:
     - Did my 3 actions visibly shape the beats (plan says "can and should be influenced")?
     - Did Proofreader/Editor catch and fix issues across rounds (or approve quickly)?
     - Judge assessment fair to my style? Epilogue tone match? Costs grounded (e.g. the hammer, apprentice risk, village, my life/safety/reputation — not invented mementos)?
     - Entity consistency held?
     - Any new bugs (length, repetition, leakage, weak agency hook, epilogue not conclusive, etc.)?
   - Record findings (new items for ISSUES.md, improvements to prompts, normalizers, etc.).

6. **Post-game**:
   - **Per-story folder organization** (updated convention for each play): Logs and artifacts for every self-play are now collected under a dedicated folder `ai_plays/YYYY-MM-DD_HHMMSS/` (timestamp from launch). This keeps stories self-contained, easy to review, git-commit, and iterate on.
     - `transcript.txt`: the clean non-debug story log (banner, "Player (initial desire): ...", all three "Player: [your action]" lines, Judge ASSESSMENT block, Epilogue, Game Over). This is what `run_file_session(..., log_file=...)` writes.
     - `debug.log`: full debug output (everything printed, including all [DEBUG STORYTELLER/ENTITY/PROOFREADER/EDITOR/JUDGE/NARRATOR] prompts and responses, entity memory, editing rounds).
     - `view.txt`: copy of the live player view (`/tmp/lathe_view` during the run) for the rich debug + story as the "AI player" sees it.
     - `reflections.md`: your (Grok's) own post-play thoughts — why you chose that particular desire/prompt, how the story and your 3 choices felt, what it revealed about what *you* want, any surprises in the Judge/Epilogue reflection of your "style", and notes on the logs/structure.
   - Example folder from a recent play: `ai_plays/2026-06-14_153734/` (contains transcript.txt, debug.log, view.txt, reflections.md).
   - Update this workflow file with what worked (e.g. "best to re-read full log each time, not just view; choose actions that reference prior elements to test entity merge").
   - If issues found, add to ISSUES.md (user will review occasionally).
   - Use `todo_write` to track "current play session: beat X, last action Y, open questions Z".
   - Optionally kill server: pkill or the atexit/handlers should clean.
   - For next play: clean files, new desire or same for regression test, repeat.

## Autonomous Stop / Start of the File-Session "Server" (for bugfixing while playing on your own)

The core request: when a bug appears in a live self-play (e.g. judge output not visible in clean log, grounding failure in epilogue, editing loop misbehaving, entity drop, POV slip, etc.), *you* (the AI using tools) must be able to stop the long-running python process, edit the src, restart, and re-drive the repro desire/actions *without* a human typing every launch/kill or acting as relay.

### What the code now provides (this change)
- In `run_file_session` (server.py): on every start we *force* a fresh FIFO by `os.unlink(move_path)` if it exists, then mkfifo. No more stale-pipe surprises after a kill.
- We write `/tmp/lathe_session.pid` containing `os.getpid()` immediately. `atexit` removes it on clean shutdown.
- Player actions were already `conv._write_clean(f"Player: {action}")`.
- Now the initial desire is also logged cleanly as `Player (initial desire): ...`.
- The raw Judge output is now explicitly written as a labeled section:
  ```
  JUDGE ASSESSMENT:
  ASSESSMENT: ...
  EPILOGUE_TONE: ...
  CONSEQUENCES: ...
  ```
  (Right after the "reviewing" banner, before "--- Epilogue ---".) This goes to the `--log-file` / ai_plays/*.txt archive *and* is printed. No more hunting only in debug for the verdict that shaped the epilogue.

The clean ai_plays log is now a much better standalone record of "what the player did + what the Judge said + what the final story was".

### Exact stop / edit / start / re-drive loop (use run_terminal_command directly)
1. **Stop** (idempotent, safe):
   ```bash
   if [ -f /tmp/lathe_session.pid ]; then
     kill $(cat /tmp/lathe_session.pid) 2>/dev/null || true
     rm -f /tmp/lathe_session.pid
   fi
   pkill -f 'python.*(create_narrator|run_file_session|lathe.skeleton)' 2>/dev/null || true
   # Archive or discard the just-ended channels (view is snapshot of that run)
   mv /tmp/lathe_view "/tmp/lathe_view.$(date +%s)" 2>/dev/null || rm -f /tmp/lathe_view
   rm -f /tmp/lathe_in
   # The ai_plays/2026-...txt for the session is already complete on disk.
   ```

2. **Edit** the sources with search_replace (or multiple). Common spots: conversation.py (logging, transcript, beat loop), narrator.py (generate_*, judge_*, _do_editing_phase, _resolve_entities), prompts.py (the injected rules for proof/judge/epilogue), server.py (the file channel itself).

3. **Re-prep the package** (do this after any edit; cheap):
   ```bash
   cd /Users/abcd/.grok/worktrees/abcd-projects/the-lathe-of-heaven-2/Lathe
   source .venv/bin/activate
   python -m pip install -e '.[llama_cpp]' --quiet
   mkdir -p ai_plays
   ```

4. **Restart** (same command you used originally, plus our pid capture + redirect for the full debug):
   ```bash
   python -c '
   from lathe.skeleton import create_narrator, run_file_session
   from datetime import datetime
   narrator = create_narrator(
       model="/Volumes/models/gguf/L3-8B-Stheno-v3.2-Q6_K.gguf",
       debug=True,
   )
   run_file_session(
       narrator,
       log_file=f"ai_plays/{datetime.now():%F_%H%M%S}.txt",
   )
   ' > /tmp/lathe_game.log 2>&1 &
   echo $! > /tmp/lathe_session.pid
   ```
   (You can wrap the whole thing in one run_terminal_command string. The `&` + pidfile lets the game run detached; later tool calls can still read /tmp files and kill via the pid.)

   The session will recreate /tmp/lathe_in (FIFO), truncate view, print the banner + desire prompt + "AWAITING ACTION", then block.

5. **Re-drive the repro** (immediately after launch, or after observing the desire prompt via tail/read):
   ```bash
   echo 'I want to find the quiet place at the edge of the universe where unwritten stories wait to be born, and speak the first sentence of one.' > /tmp/lathe_in
   ```
   Then the 3 follow-up actions (the exact ones that exposed the bug) via more echoes when you see the new "AWAITING ACTION" after each beat.

6. **Observe / verify the fix**:
   - `tail -n 80 /tmp/lathe_view | cat` (or larger) or `read_file` on the *newest* ai_plays/*.txt (the clean one now has the labeled JUDGE ASSESSMENT + all Player: lines + epilogue).
   - Watch for the new behavior in the clean log and in the [DEBUG ...] sections.
   - Use `monitor` tool on `tail -f /tmp/lathe_game.log` for streaming events if you want live notifications while you do other work.
   - When Game Over, the clean log is your regression artifact. Compare side-by-side with the previous bad run's log.

### Tips for the loop
- Keep the *exact same* desire + action sequence for a regression test until the symptom is gone and no new ones appear.
- After a good fix run, you can leave the clean log in ai_plays/ with a note, or rename it `good-judge-logging-....txt`.
- The pidfile + forced fresh FIFO means "stop; edit; start; feed desire" is now a one-or-two command sequence you control 100% via the tools.
- If a launch seems stuck (rare), the kill sequence above + rm -f on the three /tmp/lathe_* (in, view, pid) + fresh launch always recovers.
- For pure Python logic changes (no new deps), the `pip install -e` step is often unnecessary but harmless and ensures the editable link is fresh.
- You can also launch with `background: true` on the run_terminal_command if you want a task_id for later `get_command_or_subagent_output` or `kill_command_or_subagent`, but the pidfile + plain shell `&` is usually simpler and survives across multiple turns of this conversation.

This closes the "I can read and write myself, just continue" loop: observe bug in files → stop via pid → edit → restart via the documented launch → re-play the case by writing the in-port → confirm in the (now richer) clean log.

## Choosing Good Actions (for testing + fun)
- **Agency test**: Do something that the plan says "can shift based on prior" (e.g. in beat 1 gather extra info/allies vs rush; see if beat 2 trouble is easier/harder or different).
- **Consistency test**: Reference prior established facts/entities (the hammer, the apprentice, Ashwood festival) in my action or expect the text to carry them.
- **Editing stress**: Actions that might lead to long/complex situations, or ones that could cause proof issues (overly violent, passive, meta).
- **Judge reflection**: Play "bold and direct" vs "witty/clever" vs "cautious/sacrificial" and see if epilogue tone/consequences differ accordingly (heroic play -> more noble; poor -> cost/irony).
- Keep actions *in character for the story* and specific (e.g. "I sit with the wind and try to learn its name by repeating the sounds the leaves make when it passes through the old oak" or whatever fits the current beat and my desire). The point is to make choices that could meaningfully change what the next beat's trouble or resolution looks like, while testing the engine's ability to honor previous actions, keep entities consistent, preserve the "You" voice, and let the Judge/Epilogue reflect the style of play.

## Tool Usage in This Environment
- `run_terminal_command`: for `rm -f /tmp/...`, `echo 'action' > /tmp/lathe_in`, launching the server (try `background: true`), `tail -100 /tmp/lathe_game.log`, python one-liners for inspection.
- `read_file`: primary for `/tmp/lathe_view` and `/tmp/lathe_game.log` (full debug is gold; use offset/limit for large files).
- `monitor`: for live streaming of log changes (command: `tail -f /tmp/lathe_game.log`, persistent).
- `grep` / other on source when debugging the engine during play.
- `todo_write`: track multi-beat session state.
- If direct /tmp writes/reads fail in the tool env (historical IO errors), fall back to clear `! command` instructions for the user to execute (output lands here for me to continue reasoning).
- Never pre-script the full 3 actions. One decision per observation of real output.

## Known Good Desires for Testing
- "I want to fight a dragon." (classic; tests the Ashwood/hammer -> dragon emergence path and grounding fixes).
- Vary for new plans: "I want to steal the crown jewels from the palace vault.", "I want to reunite with my lost sister who was taken by the fae.", etc.
- After fixes, re-run same desire to verify no regression in heirloom invention or agency.

## Updating This File & Process
- After every play session or significant observation, append learnings here ("Session 2026-06-XX: With mock, beat 2 trouble shifted nicely when I gathered intel in beat 1. Judge correctly noted 'clever' style. Epilogue used only hammer as cost object. New bug found: X.").
- This prevents losing place across conversation turns/compactions.
- Evolve the process: if polling sleep is annoying, consider improving the file_input to use better notification (but keep simple for now).
- When real models are available in env, switch from --mock and do full quality play.

## Relation to Other Files
- See GAME_EVOLUTION_BRAINSTORM.md and FEATURE_IDEAS.md for history of 3-beat, editing loop, "AI for everything" (entities via LLM resolution), etc.
- server.py and skeleton/__main__.py for the --file implementation.
- ISSUES.md: transient notes (read occasionally, delete when fixed in code + update this workflow).
- tests/test_integration.py : exercises similar flows with mocks (can run to verify).

Start a session now by cleaning, launching (with --mock or real), reading the first prompt, and providing the first desire. I'll choose subsequent actions reactively after each full observation.

This is the version of the game built for me to play myself.