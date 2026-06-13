# Simple helpers for the-lathe-of-heaven development.
# Use `make setup` for fresh venv / upgrades on each iteration (explicit control).
# .envrc (with direnv) only auto-*activates* after you run `make setup`; it never auto-upgrades.

.PHONY: setup clean run help

help:
	@echo "Targets:"
	@echo "  setup   - Create/refresh .venv and install editable with [ollama]"
	@echo "  run     - Activate venv and run 'lathe new' (assumes 'make setup' or 'lathe update' done)"
	@echo "  shell   - Start a new interactive shell with the venv already activated"
	@echo "  clean   - Remove .venv (for fresh iteration)"
	@echo ""
	@echo "After 'make setup' (or for upgrades), use 'lathe update' (the nice command)"
	@echo "to upgrade/reinstall lathe and deps. Then 'lathe new' to play."
	@echo ""
	@echo "Why you sometimes still type 'source .venv/bin/activate' after 'make setup':"
	@echo "  'make' runs recipes in *subshells*. Activation (PATH, VIRTUAL_ENV) does not"
	@echo "  propagate to your interactive shell. 'lathe update' (run while activated)"
	@echo "  upgrades in-place; the lathe command in your current shell becomes the new"
	@echo "  version immediately (no re-source required for normal upgrades)."
	@echo "  After a brand new 'make setup', use source (or direnv cd) once."
	@echo ""
	@echo "With direnv (see .envrc): after make setup just 'cd .' (or direnv reload);"
	@echo "it auto-activates. No auto-upgrade ever. Explicit 'make setup' / 'lathe update' for changes."

setup:
	python3 -m venv .venv
	. .venv/bin/activate && \
		python3 -m pip install --upgrade pip && \
		python3 -m pip install -e '.[ollama]'
	@echo "Setup complete."
	@echo ""
	@echo "If not using direnv: 'source .venv/bin/activate' in this shell now."
	@echo "Then you can use the convenient 'lathe update' for future iterations (it upgrades"
	@echo "the active env in place; follow-on 'lathe new' in same shell will see the update"
	@echo "with no extra source)."
	@echo ""
	@echo "Recommended for zero-friction: brew install direnv, add hook to rc, 'direnv allow' here."
	@echo "After any 'make setup', just 'cd .' (or direnv reload) to auto-activate the venv."

clean:
	rm -rf .venv
	@echo "Cleaned .venv. Run 'make setup' (or cd with direnv) to recreate."

run:
	. .venv/bin/activate && lathe new

shell: setup
	@echo "Starting new shell with venv activated..."
	@. .venv/bin/activate && exec $$SHELL

.PHONY: setup clean run shell help
