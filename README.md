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
Current default: `richardyoung/qwen3-14b-abliterated:latest` (14B abliterated Qwen3 — excellent creative/uncensored local performance).

Roughly comparable "sweet spot" options (8-14B class abliterated, good quality vs. speed/memory on M-series Macs):
- `huihui-ai/gemma-2-9b-abliterated` (Gemma-2 9B ablit — often snappier, very close in story quality)
- IBM Granite "heretic"/ablit builds around 8B, e.g. community forks of `ibm-granite/granite-3.1-8b-instruct`

Just pass `--model <that-tag>` (after `ollama pull ...`). The 14B Qwen3 remains the default. Larger (27B+) or tiny models will work but shift the speed/quality trade-off.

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
