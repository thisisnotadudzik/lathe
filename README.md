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

1. One-time setup (from this directory):

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -e '.[ollama]'
# (or .[mlx] on Apple Silicon, or .[llama_cpp])

# One-time model pull (normal unsandboxed shell):
ollama pull huihui_ai/gemma-4-abliterated:12b
```

2. Every time you want to use it:

```bash
source .venv/bin/activate
lathe new
```

(With the venv active, the `lathe` console script from the entry point is in your PATH.)

**For automatic activation** (highly recommended, set-and-forget):

- Install [direnv](https://direnv.net/) and add `eval "$(direnv hook zsh)"` (or bash equivalent) to your shell rc.
- A `.envrc` is provided in the project. When you `cd` into this directory, direnv will automatically `source .venv/bin/activate` (after you allow it once with `direnv allow`).
- Then just type `lathe new` directly.

Inside the game: type your concrete desire (e.g. "a silver key drops from a high ledge and clicks into the rusted lock"). The Narrator opens with two AI-generated paragraphs. Continue by typing more. Commands: `:quit` `:log`

Alternative (no venv, for quick tests):

```bash
PYTHONPATH=src python -m lathe new
```
```

For pure in-process (mlx or GGUF .gguf file), pass `--model /path/to/abliterated.gguf` or let detection pick; sandbox still applies where helpful.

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
