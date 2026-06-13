# Lathe

A minimal, elegant local narrative "game" using only a Narrator agent.

- `lathe new` (or just `lathe`): Player is prompted once (the only non-AI text) to describe a concrete desire/element for the story.
- Narrator (backed by abliterated model) produces exactly two paragraphs of exposition.
  - Paragraph 1 sets tone/atmosphere in fresh particular prose.
  - Paragraph 2 places the character in a vivid concrete situation where the player's desire begins to manifest naturally.
- Then one (or more) direct turns: player types, Narrator continues the story in the same register so the desire is realized through narrative.
- **Zero hard-coded fiction** after the initial desire prompt. Everything else generated.
- **Sandboxed by default on macOS**: uses `sandbox-exec` with a localhost-only network profile so the Lathe process has zero external packet leakage (only allowed to talk to local Ollama on 127.0.0.1). The abliterated model runs via a pre-started controlled Ollama (or in-process backends).
- We do not use "airgap" mode (which disables Ollama); instead we use the sandbox profile trick + controlled private Ollama port (11436) for the strong abliterated models while guaranteeing no leakage from the game process.
- Minimal prompting: literary preambles + style examples that imply the desired output register and contract, rather than imperative rules or checklists. Hyperparameters tuned for abliterated models (higher temp + light repeat penalty).
- Integration tests always present.

## Run `lathe new` from the current directory (the-lathe-of-heaven)

The recommended way for the bare `lathe new` command (no `./` or `PATH=` hacks):

### Easiest: one-command setup (for each fresh iteration)

```bash
make setup
lathe update
lathe new
```

`lathe update` is the nice command to upgrade/reinstall lathe and its dependencies in your current activated environment.

**Why no automatic activation in make setup?**

Shell `source` / `.` only modifies the *current interactive shell's* environment (`PATH`, `VIRTUAL_ENV`, prompt, etc.).

`make` runs every recipe in its own subshell. When `make setup` finishes, that subshell (and its activation) is gone. Your original shell is unaffected.

`make run` and `make shell` handle activation for you.

With direnv (recommended): after `make setup`, just `cd` into the directory (it auto-activates via .envrc — no auto-upgrade), then `lathe update` or `lathe new`.

(If you `rm -rf .venv` for a completely fresh iteration, just run `make setup` again.)

### Even easier with direnv (set-and-forget — recommended)

- Install [direnv](https://direnv.net/) and add `eval "$(direnv hook zsh)"` (or bash) to your shell rc.
- `cd` into this directory.
- Run `direnv allow` the first time (security prompt).
- `.envrc` will *only* auto-activate an *existing* `.venv` (created explicitly by `make setup`).
  It will **never** run pip install or upgrades automatically on cd.
- Then just type `lathe new` directly — no manual `source` ever needed.

Workflow you asked for:
- One command to upgrade/setup: `make setup`
- One command to play: `lathe new` (direnv handles activation on cd)

For a fresh iteration or to upgrade: `make setup`, then `cd .` (direnv activates the new venv).

This gives you explicit control over upgrades while keeping activation automatic.

Inside the game: type your concrete desire (e.g. "a silver key drops from a high ledge and clicks into the rusted lock"). The Narrator opens with two AI-generated paragraphs. Continue by typing more. Commands: `:quit` `:log`

### Alternative (no venv at all, for quick tests)

```bash
PYTHONPATH=src python -m lathe new
```

(Requires ollama running with the model for real output; falls back to internal mock otherwise.)
```

For pure in-process (mlx or GGUF .gguf file), pass `--model /path/to/abliterated.gguf` or let detection pick; sandbox still applies where helpful.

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
