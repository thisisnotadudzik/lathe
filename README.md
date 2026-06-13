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

The recommended way for the bare `lathe new` command (no `./` or `PATH=` hacks):

### Easiest: one-command setup (for each fresh iteration)

```bash
make setup
lathe update
lathe new
```

`lathe update` is the nice command to upgrade/reinstall lathe and its dependencies in your current activated environment.

**Activation and 'source .venv/bin/activate' after setup / update**

- `make setup` (or the two-line pip equivalent) creates/updates the venv and installs the package metadata + current .py files. Because make runs in subshells, it cannot affect your parent shell's PATH / activation.
- Once you are inside an activated shell (via `source .venv/bin/activate` or direnv), running `lathe update` does the pip upgrade using the venv's python. The entry-point `lathe` script and editable install are refreshed *in that same venv*. You can immediately type `lathe new` (or `lathe --version`) again in that same shell — no re-activation needed for the upgrade to take effect.
- After a completely fresh `make setup` (new .venv), do the source once (or `cd .` if direnv is active) so `lathe` resolves from the new venv/bin.

`make run` and `make shell` handle activation for you when you want one-liners.

With direnv (recommended for zero manual source): after `make setup`, just `cd` (or `direnv reload`). .envrc only activates; upgrades remain explicit via `lathe update` / `make setup`. (If you `rm -rf .venv` for a fresh iteration, `make setup && cd .`.)

This matches the requested workflow: one explicit command for upgrade/setup, one for play.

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
