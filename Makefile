# Simple helpers for the-lathe-of-heaven development.
# Use `make update` for fresh venv / upgrades on each iteration (explicit one-liner).
# .envrc (with direnv) only auto-*activates* after you run `make update`; it never auto-upgrades.
# Desired session: two lines -- UPDATE COMMAND then "lathe new".

.PHONY: setup update clean run shell help

help:
	@echo "Targets:"
	@echo "  setup   - Create .venv + install (for a fresh clone or after clean)"
	@echo "  update  - The one-liner to upgrade/install latest lathe + deps into the venv"
	@echo "  run     - update + run the game (in an activated subshell)"
	@echo "  shell   - Start a new interactive shell with venv activated"
	@echo "  clean   - Remove .venv"
	@echo ""
	@echo "Recommended two-line session for each new session:"
	@echo "  make update && direnv reload"
	@echo "  lathe new"
	@echo ""
	@echo "  (Exactly the two lines you want. First line is the UPDATE COMMAND.)"
	@echo ""
	@echo "  Alternatives:"
	@echo "    make update && ./bin/lathe new   # wrapper, no direnv reload needed"
	@echo "    make run                         # single command (update + play in subshell)"
	@echo ""
	@echo "Why 'lathe update' (the CLI) or source was sometimes needed before:"
	@echo "  The CLI 'lathe update' subcommand runs inside whatever python invoked it."
	@echo "  If your shell hasn't activated the .venv yet, it may target the wrong env."
	@echo "  make recipes run in child subshells and cannot change your parent shell's PATH."
	@echo "  Hence 'make update' (which does the activation + pip inside its own shell)"
	@echo "  + the ./bin/lathe wrapper (full path to .venv/bin/lathe) give a reliable"
	@echo "  one-liner experience without you having to type source yourself."
	@echo "  'lathe update' still works great once you are activated (e.g. via direnv or make shell)."

setup:
	python3 -m venv .venv
	. .venv/bin/activate && \
		python3 -m pip install --upgrade pip && \
		python3 -m pip install -e '.[ollama]'
	@echo "Setup complete."

update:
	python3 -m venv .venv
	. .venv/bin/activate && \
		python3 -m pip install --upgrade pip && \
		python3 -m pip install -e '.[ollama]' --upgrade
	@echo "Update complete."
	@echo ""
	@echo "Now do the second line:"
	@echo "  lathe new"
	@echo ""
	@echo "Full two-line session (with direnv):"
	@echo "  make update && direnv reload"
	@echo "  lathe new"
	@echo ""
	@echo "(Wrapper alternative that needs no reload: ./bin/lathe new )"

clean:
	rm -rf .venv
	@echo "Cleaned .venv. Run 'make update' (or make setup) to recreate."

run: update
	# The 'run' recipe runs in its own subshell (after the update prereq has
	# completed in previous recipe shells). Activation here only affects this
	# invocation of the game.
	. .venv/bin/activate && lathe new

shell: update
	@echo "Starting new shell with venv activated..."
	@. .venv/bin/activate && exec $$SHELL

.PHONY: setup update clean run shell help
