# Lathe

A minimal, elegant local narrative "game" using only a Narrator agent.

- `lathe new` (or just `lathe`): Player is prompted once (the only non-AI text) to describe a concrete desire/element for the story.
- Narrator (backed by abliterated model) produces exactly two paragraphs of exposition.
  - Paragraph 1 sets tone/atmosphere in fresh particular prose.
  - Paragraph 2 places the character in a vivid concrete situation where the player's desire begins to manifest naturally.
- Then one (or more) direct turns: player types, Narrator continues the story in the same register so the desire is realized through narrative.
- **Zero hard-coded fiction** after the initial desire prompt. Everything else generated.
- **Sandboxed by default on macOS**: the `lathe` client process is run under `sandbox-exec -p <strict profile>` (the evolved form of the older `-n no-network` embedding trick). The profile denies *all* IP networking and permits only the private unix domain socket to the controlled Ollama. The Lathe client therefore has a 100%+ guarantee of zero packet leakage (no IP packets at all, not even localhost). The controlled Ollama is started from the outer process on the private uds for reliable operation with real models (the client under the profile can reach nothing else).
- We do not use "airgap" mode (which disables Ollama); the sandbox + uds gives the zero-leakage property for the story client while letting us use strong local abliterated weights.
- Minimal prompting: literary preambles + style examples that imply the desired output register and contract, rather than imperative rules or checklists. Hyperparameters tuned for abliterated models (higher temp + light repeat penalty).
- Integration tests always present.

## Run `lathe new` from the current directory (the-lathe-of-heaven)

The recommended way for the bare `lathe new` command:

### Two-line session you asked for

You'd like every new session to be exactly two lines:

```
UPDATE COMMAND
lathe new
```

The UPDATE COMMAND is:

```bash
source ./update
```

Full session:

```bash
source ./update
lathe new
```

- `./update` is a small committed script at the project root.
- When *sourced* (`source ./update`), it creates `.venv` if needed, does the `pip install -e '.[ollama]' --upgrade` using the venv's own pip (no activation required for the install step), and finishes by running `source .venv/bin/activate` in the *current* shell context.
- Because it is sourced, the activation (adding `.venv/bin` to PATH, setting VIRTUAL_ENV, etc.) affects your interactive shell.
- The next line can therefore be the bare `lathe new` exactly as you type it.

This works with or without direnv. With direnv it gives a direct activation for the current shell (direnv will take over again on future `cd`s).

The `./bin/lathe` wrapper is still available as a no-source alternative (`make update && ./bin/lathe new` or just `./bin/lathe new` after a previous update). `make run` collapses everything into a single command if you just want to play.

**Making `lathe` work globally (from any directory):**
Add the project's `bin/` directory to your PATH in `~/.zshrc` (the same way you added the `update` alias):
```zsh
export PATH="/full/path/to/the-lathe-of-heaven/bin:$PATH"
```
Then `source ~/.zshrc`. After that, plain `lathe` (and `lathe new`, `lathe --version`, etc.) will work from anywhere because `./bin/lathe` is found first. The wrapper handles locating and using the project's `.venv` automatically — you almost never need to `source .venv/bin/activate` yourself.

The project never auto-edits your `~/.zshrc`. You add/remove these lines manually, just like the `update` alias. If you have multiple Lathe checkouts, the last one in PATH wins.

**To make `lathe update` also re-activate the shell like your `update` alias (the cute side-channel):**
Add this small wrapper function to your `~/.zshrc` (near your other Lathe lines):

```zsh
# Make 'lathe update' also re-activate the current shell.
# 'lathe update' drops a tiny hint file (visible outside any sandbox).
# This function "collects" it on the next 'lathe' invocation.
lathe() {
  if [[ "$1" = "update" ]]; then
    command lathe "$@"
    if [[ -f .venv/.lathe-needs-reload ]]; then
      source "$(< .venv/.lathe-needs-reload)"
      rm -f .venv/.lathe-needs-reload
    fi
  else
    command lathe "$@"
  fi
}
```

Then `source ~/.zshrc`.

Now typing `lathe update` will upgrade *and* re-activate the venv in your current shell (so the very next `lathe new` uses the fresh version, just like your `update` alias). The hint file is the "something dropped to be collected by a daemon" (the shell function). Harmless if you don't use the function.

**The "update" alias**: If you add something like `alias update='source ./update'` to your `~/.zshrc` (as some users do for even shorter typing), that alias is **permanent** — it will be loaded for every new zsh session because it's in your rc file. The Lathe project itself never auto-edits `~/.zshrc`; you control the addition/removal manually. For it to work from any directory, use an absolute path in the alias (then `cd` into the project before running it if the script uses relative paths internally). Remove the line from `~/.zshrc` and re-source if you ever want to get rid of it.

**No more terminal window crashes on game errors**: The game client is now spawned as a *child* of the `lathe` launcher process (instead of the old exec-replace that made the sandboxed python the direct child of your shell). When the game exits (normal :quit or on error like a model connection problem), the launcher exits cleanly and your shell prompt returns. You won't see "[Process completed]" or have the tab/window close just because the game had a fatal error.

### Even easier with direnv (set-and-forget — recommended)

- Install [direnv](https://direnv.net/) and add `eval "$(direnv hook zsh)"` (or bash) to your shell rc.
- `cd` into this directory.
- Run `direnv allow` the first time (security prompt).
- `.envrc` will *only* auto-activate an *existing* `.venv`.
  It will **never** run pip or upgrades.
- In a normal session (`.venv` already existed on `cd`) you can often do the pure two lines:

  ```
  source ./update
  lathe new
  ```

- After a clean / first time / `rm -rf .venv`, the `./update` script still gives you exactly the two lines (it creates the venv and activates it because it is sourced).

**Direnv question:** No, you should **not** turn direnv off. The script is designed to coexist with it. `source ./update` does a manual activation as a temporary override for the current shell (plus the upgrade). Direnv will continue to auto-activate for you on future `cd`s. The script even calls `direnv reload` internally (if direnv is present) to keep direnv's tracking consistent.

`make update` (the make target) is still there for people who prefer make, but it cannot activate your shell. Use `source ./update` for the flow you described. The `bin/lathe` wrapper remains available for a no-sourcing, no-direnv path.

Inside the game: type your concrete desire (e.g. "a silver key drops from a high ledge and clicks into the rusted lock"). The Narrator opens with two AI-generated paragraphs. Continue by typing more. Commands: `:quit` `:log`

### Alternative (no venv at all, for quick tests)

```bash
PYTHONPATH=src python -m lathe new
```

(Requires ollama running with the model for real output; falls back to internal mock otherwise.)
```

For pure in-process (mlx or GGUF .gguf file), pass `--model /path/to/abliterated.gguf` or let detection pick; sandbox still applies where helpful.

### Model choices (sweet spot)
Current default (when local file present): `/Volumes/models/gguf/L3-8B-Stheno-v3.2-Q6_K.gguf` (arena winner — jumps right into action with excellent quality; Q6 not much slower than Q4_K_M. Auto-falls back to abliterated Ollama if the GGUF is missing).

Recommended alternatives for testing (SuperGrok Heavy suggestions + popular RP/creative abliterated/uncensored models):
- `huihui_ai/Qwen3.6-abliterated:35b` (Huihui-Qwen3.6-35B-A3B-abliterated, large high-quality)
- `vanilj/midnight-miqu-70b-v1.5` (Midnight-Miqu/Rose, strong storytelling/RP)
- `fluffy/magnum-v4-27b` (Magnum-v4, reliable narrative)
- `fluffy/l3-8b-stheno-v3.2` (Stheno v3.2, excellent for roleplay/narrative) — Q6_K.gguf is the new default
- `moophlo/MistralRP-Noromaid-uncensored-Mistral-7B-GGUF` (Noromaid variants, uncensored RP)
- `dfebrero/DavidAU-Llama-3.2-8X3B-MOE-Dark-Champion-Instruct-uncensored-abliterated-18.4B` (DavidAU Dark MOE uncensored collections)

Also solid: `huihui-ai/gemma-2-9b-abliterated`, Granite 8B heretic/ablit forks.

Just pass `--model /path/to/foo.gguf` or `--model <that-tag>` (after `ollama pull <tag>`). Local Stheno Q6 GGUF is preferred when present. Use --no-auto-ollama + manual UDS ollama serve if auto-start conflicts with your main Ollama. Larger models may be slower/heavier; test via `lathe arena` or direct `--model`. Larger models may be slower/heavier; smaller faster for testing the narrative flow.

### Stopping Ollama from relaunching (macOS launch agents)
Ollama often installs launch agents (plist files) that automatically restart the server on the default port 11434, even if you quit the app or kill processes. This is why "Ollama keeps relaunching" and you get "bind: address already in use" even with no desktop app.

**Easiest (from the project):**
```bash
source ./update
make stop-ollama
```

This:
- Kills all ollama processes (`pkill`).
- Unloads the common launch agents with `-w` (persistently disables until you re-load).
- Prints how to check and re-enable later.

**Manual equivalent (if no make):**
```bash
pkill -f ollama || true
launchctl unload -w ~/Library/LaunchAgents/com.ollama.ollama.plist 2>/dev/null || true
launchctl unload -w ~/Library/LaunchAgents/com.ollama.plist 2>/dev/null || true
launchctl list | grep -i ollama   # verify none left
```

Then start your controlled server **in a separate terminal tab** (Cmd+T) so it can't affect your main shell:
```bash
OLLAMA_HOST=unix:///tmp/lathe-ollama.sock ollama serve
```

To re-enable Ollama desktop later (after your Lathe session):
```bash
launchctl load ~/Library/LaunchAgents/com.ollama.ollama.plist
```

### Setup in a fresh / new terminal (TUI recommended, controlled Ollama)

Every time you open a completely new terminal:

```bash
cd /path/to/the-lathe-of-heaven-2/Lathe   # the project root
source .venv/bin/activate
# (re)install if the venv is fresh or you need the extra
python -m pip install -e '.[ollama]'
```

**In a *separate* terminal tab** (Cmd+T — keeps the server isolated):

```bash
# kill any stray instances first (highly recommended)
pkill -9 -x ollama || true
launchctl bootout gui/$(id -u)/com.ollama.ollama 2>/dev/null || true
launchctl bootout system/com.ollama.ollama 2>/dev/null || true

OLLAMA_HOST=unix:///tmp/lathe-ollama.sock ollama serve
```

**Back in the activated tab:**

```bash
export OLLAMA_HOST=unix:///tmp/lathe-ollama.sock

# pull your model in the controlled server (once)
ollama pull richardyoung/qwen3-14b-abliterated:latest

# launch (TUI gives the two-pane experience with the new features)
lathe tui --no-auto-ollama
# or the classic
# lathe new --no-auto-ollama
```

For pure GGUF (no ollama server/tab at all):

```bash
python -m pip install -e '.[llama_cpp]'
lathe tui --model /path/to/your-abliterated-model.gguf
```

(Use `make stop-ollama` or the manual kill steps above whenever you have conflicting Ollama instances.)

### Using .gguf models (llama-cpp backend)

For fully offline / strict no-network operation with a local GGUF file (e.g. an abliterated Gemma or Qwen quant):

```bash
# One-time: install the extra
python3 -m pip install -e '.[llama_cpp]'

# Run with any .gguf (auto-selects backend=llama-cpp)
lathe new --model /path/to/your-abliterated-model.gguf
```

- Requires the `llama-cpp-python` wheel (Metal on Apple Silicon for best perf).
- The model runs in-process; no ollama server needed.
- Combine with `--no-auto-ollama` (harmless) and the default strict sandbox on macOS.
- Download abliterated GGUFs from Hugging Face (search for "abliterated" + "GGUF").

The game is deliberately just the Narrator + player loop for now. No over-orchestration.

### CLI Flags and Options

All subcommands (`new`, `tui`, `human`, `server`) accept most of these (see `lathe --help` or source in `src/lathe/main.py` for full argparse). Many forward to the skeleton engine. Defaults favor a strong abliterated Ollama model or local GGUF when present. Errors are graceful (exit 0) to protect your terminal.

**Core model/runtime:**
- `--backend`: `ollama` (default), `mlx`, `llama-cpp`.
- `--model`: Main model (Ollama tag like `richardyoung/qwen3-14b-abliterated:latest`, or `/path/to.gguf` which auto-selects `llama-cpp` backend and skips ollama).
- `--debug`: Enable rich per-agent [DEBUG] output (full prompts, responses, editing rounds, entity resolution, plans). In TUI, these + model conversations route exclusively to BACKSTAGE (right pane). Default: off (for clean LIVE story play).
- `--log-prompts`: Log full prompts (to stdout or BACKSTAGE).
- `--log-file`: Append only clean story (narration, epilogue, player lines; excludes --debug). Great for archiving.
- `--no-auto-ollama`: Skip auto-start of ollama (use manual controlled server via `OLLAMA_HOST=unix:///tmp/lathe-ollama.sock ollama serve` in a separate tab for sandbox compliance).
- `--ollama-cmd`: Path to ollama binary (default: `ollama`).

**Sampling (passed through):**
- `--temperature`, `--top-p`, `--repeat-penalty`, `--top-k`.

**Sub-agent models (optional; for speed/cost; fall back to main or proofreader):**
- `--proofreader-model`, `--editor-model`, `--storyteller-model`, `--judge-model` (GGUF or tags).

**Sandbox / env:**
- `--sandbox`: Force sandbox-exec profile.
- `--airgapped`: Legacy (now suppressed; use --backend mlx + sandbox if needed).
- `--print-sandbox-profile`: Print the macOS profile and exit.

**File / autonomous / server modes (for AI self-play or remote):**
- `--file`, `--file-in`, `--file-out`, `--file-backstage`: Use FIFOs/files instead of interactive (cat view, echo moves to in-port; tail backstage for extras). See `AI_PLAY_WORKFLOW.md`.
- Server: `lathe server --port 7777 ...` (TCP) or with `--file`. Streams full output (including debug).

**TUI / human specific:**
- `lathe tui` (or `lathe human --tui`): Launches the two-pane curses TUI (LIVE left = clean narrative + player; BACKSTAGE right = everything else). Big multi-line compose box (Enter=NL, 3x for submit in multi to allow paragraphs; ^D to send). Built-in chargen (name + identity + rich details box). Scrolling, progress bars, end-of-game record save (dumps both panes).
- Commands during play: `:quit`, `:log` (or `:transcript`), `:intention`, `:status`.

**Other:**
- `--version`.
- `--log-file` (as above).
- For direct Python (no CLI): `from lathe.skeleton import create_narrator, run_file_session`; pass `debug=True` for rich traces.

See `src/lathe/main.py` for the full parser setup and dispatch (new vs tui vs human vs server). The "update" flow and bin/ wrappers handle venv + activation.

## Dev / test

```bash
python -m pytest tests/ -q   # or python -m unittest discover -s tests
# The integration test runs the full desire -> opening -> player turn flow with mocks (no model needed).
```

## Version control

This repo was (re)initialized clean here. Remote is set to git@github.com:thisisnotadudzik/lathe (and https equiv).

To create/publish the GitHub repo:
- Go to https://github.com/thisisnotadudzik/lathe and create it (can be empty, no README/license).
- Then: git push -u origin main

We commit diligently on every significant change (structure, prompts, sandbox logic, tests, feedback fixes) so future breakages are easy to debug/fix.

## Tests

Always have integration tests (tests/test_integration.py). They run the full player-desire → Narrator two-paragraph opening (with desire honored by para 2) → one player turn flow using only the built-in MockClient. `python -m unittest tests.test_integration -v` (no model, no net, always green). This is our guard against large breakages.

## Philosophy

Over-prompting and too many agents killed prior attempts. Here: one agent (Narrator), minimal instructions via elegant style priming, hyperparameters over prose rules, sandbox for real privacy guarantee instead of airgap flag.
