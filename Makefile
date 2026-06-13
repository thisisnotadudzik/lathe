# Simple helpers for the-lathe-of-heaven development.
# Use `make setup` for fresh venv / upgrades on each iteration (explicit control).
# .envrc (with direnv) only auto-*activates* after you run `make setup`; it never auto-upgrades.

.PHONY: setup clean run help

help:
	@echo "Targets:"
	@echo "  setup   - Create/refresh .venv and install editable with [ollama]"
	@echo "  run     - Activate venv and run 'lathe new' (for quick test)"
	@echo "  shell   - Start a new interactive shell with the venv already activated"
	@echo "  clean   - Remove .venv (for fresh iteration)"
	@echo ""
	@echo "Why 'source .venv/bin/activate' is still needed after plain 'make setup':"
	@echo "  Shell activation only affects the *current* shell. 'make' runs its recipes"
	@echo "  in a subshell, so the activation dies when make finishes."
	@echo ""
	@echo "With direnv (see .envrc): 'cd' into the dir auto-activates (no manual source),"
	@echo "but .envrc will NOT auto-run pip installs or upgrades (only 'make setup' does)."
	@echo "Then bare 'lathe new' works with zero manual steps after explicit setup."

setup:
	python3 -m venv .venv
	. .venv/bin/activate && \
		python3 -m pip install --upgrade pip && \
		python3 -m pip install -e '.[ollama]'
	@echo "Setup complete."
	@echo ""
	@echo "To activate in this shell:"
	@echo "  source .venv/bin/activate"
	@echo ""
	@echo "Or (recommended for zero-friction):"
	@echo "  Install direnv, hook it in your shell, then 'direnv allow' once in this dir."
	@echo "  Future 'cd' into here will auto-activate."

clean:
	rm -rf .venv
	@echo "Cleaned .venv. Run 'make setup' (or cd with direnv) to recreate."

run: setup
	. .venv/bin/activate && lathe new

shell: setup
	@echo "Starting new shell with venv activated..."
	@. .venv/bin/activate && exec $$SHELL

.PHONY: setup clean run shell help
