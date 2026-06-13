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

With your direnv setup, the UPDATE COMMAND is:

```
make update && direnv reload
```

So the full two lines become:

```bash
make update && direnv reload
lathe new
```

- `make update` (your UPDATE COMMAND / one-liner) creates the venv if needed and installs/upgrades lathe + the [ollama] deps (and refreshes metadata like version for --version).
- `direnv reload` activates the (fresh or updated) `.venv` into *this* shell so that the bare `lathe` command is found in PATH.
- `lathe new` is the second line, exactly as you type it.

In normal sessions where `.venv` already existed when you `cd`'d in (direnv activated the previous version on entry), you can often drop the reload and do the literal:

```
make update
lathe new
```

(bare `lathe new` on the second line; the upgrade happens in-place and the already-activated PATH will resolve to the updated shim + sources).

The `./bin/lathe` wrapper gives a direnv-free alternative two-liner: `make update && ./bin/lathe new`. `make run` collapses it to one command if you don't need to stay in the shell afterward.

**Why this (and not just `make update` then bare `lathe new` without the reload)**

`make` recipes run in child subshells — they cannot change your current shell's `PATH`. `direnv` (which you have) is what puts `.venv/bin` into PATH for bare `lathe` when you `cd` (or reload). 

When you start a fresh terminal session + `cd` into the project:
- If `.venv` already exists, direnv auto-activates on the cd → you can often do `make update` then bare `lathe new`.
- If no `.venv` (first time or after clean), direnv tells you to run make, you run the UPDATE COMMAND, then `direnv reload` is required in *this* shell to activate before the bare `lathe new` on line two will work.

Hence the compound first line `make update && direnv reload` guarantees the two-line experience you want in all cases, while keeping upgrades explicit and direnv doing only activation (never pip).

The wrapper `./bin/lathe` is the escape hatch that needs no reload ever.

### Even easier with direnv (set-and-forget — recommended)

- Install [direnv](https://direnv.net/) and add `eval "$(direnv hook zsh)"` (or bash) to your shell rc.
- `cd` into this directory.
- Run `direnv allow` the first time (security prompt).
- `.envrc` will *only* auto-activate an *existing* `.venv` (created explicitly by `make update`).
  It will **never** run pip install or upgrades automatically on cd.
- Start of a new session is then the two lines you want:

  ```
  make update && direnv reload
  lathe new
  ```

(If .venv was already there when you cd'ed, the reload can sometimes be omitted and you get the pure `make update` + `lathe new`.)

`make update` is the explicit UPDATE COMMAND. `lathe update` (the subcommand) is a nice-to-have inside an active shell. The bin wrapper is always available as `./bin/lathe new`.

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
