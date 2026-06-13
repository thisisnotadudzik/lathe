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

### Quick start (one-liner upgrade + play)

```bash
make update && ./bin/lathe new
# or simply
make run
```

`make update` is now the explicit one-liner for "get the latest code, metadata, and deps into the venv" (it creates the venv on first use and does `--upgrade` thereafter).

The committed `./bin/lathe` wrapper execs the exact `lathe` script from `.venv/bin/` using its full path, so no `source .venv/bin/activate` and no PATH mutation in your shell is required.

`make run` chains update + play the game in one go (inside the necessary subshell activation for that invocation).

`lathe update` (the CLI subcommand) remains available and useful when you *are* already in an activated environment (e.g. after `make shell` or with direnv). It does the self-upgrade using the current python. If the CLI can't always "truly update itself" from an arbitrary shell (because it depends on which python invoked it), `make update` is the reliable one-liner.

**Why activation/source was ever a thing (the technical reason)**

`make` executes every recipe in its own child subshell. A child cannot mutate the `PATH` (or `VIRTUAL_ENV`) of the parent interactive shell. The `lathe` you type at the prompt is a tiny script installed by pip into `.venv/bin/`. Without activation (or using a full path like the `./bin/lathe` wrapper does), your shell won't find the right one.

You wanted explicit control: no auto-pip on cd (direnv only activates), and a clear "one command to upgrade". The CLI `lathe update` works well *inside* an activated shell, but if invoked from outside it may not target the project venv. Therefore `make update` (which forces the correct activation + pip inside its recipe subshells) is the dependable one-liner for upgrades.

The `./bin/lathe` wrapper + `make run` + `make update` let you do the right thing with one or two commands while preserving the explicit model you asked for.

With direnv:
- `make update && direnv reload && lathe new`
- After that, bare `lathe new` (or `lathe update`) on future `cd`s.

(For a fresh iteration after `rm -rf .venv`: just `make update && ./bin/lathe new`.)

`make shell` gives you a full interactive shell with the venv active when you want it.

### Even easier with direnv (set-and-forget — recommended)

- Install [direnv](https://direnv.net/) and add `eval "$(direnv hook zsh)"` (or bash) to your shell rc.
- `cd` into this directory.
- Run `direnv allow` the first time (security prompt).
- `.envrc` will *only* auto-activate an *existing* `.venv` (created explicitly by `make setup`).
  It will **never** run pip install or upgrades automatically on cd.
- Then just type `lathe new` directly — no manual `source` ever needed.

Workflow you asked for:
- One (or two) command(s) to upgrade + play: `make update && ./bin/lathe new` or just `make run`
- One explicit command for upgrades: `make update` (the reliable one-liner; `lathe update` works great once activated)
- One command to play: `lathe new` (direnv or the bin wrapper remove the source step)

For a fresh iteration or after clean: `make update` (or `make run`).

This gives the explicit control you wanted while `make update` being a clean one-liner (when the pure `lathe` self-update can't always be trusted from an unactivated shell).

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
