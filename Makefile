# Simple helpers for the-lathe-of-heaven development.
# Use `make setup` for fresh venv on each iteration.
# With direnv (see .envrc), just cd into the dir (it auto-creates .venv if needed).

.PHONY: setup clean run help

help:
	@echo "Targets:"
	@echo "  setup   - Create/refresh .venv and install editable with [ollama]"
	@echo "  run     - Activate venv and run 'lathe new' (for quick test)"
	@echo "  clean   - Remove .venv (for fresh iteration)"
	@echo ""
	@echo "With direnv installed and hooked: just 'cd .' into this dir to auto-setup/activate."
	@echo "Then bare 'lathe new' works (no source needed)."

setup:
	python3 -m venv .venv
	. .venv/bin/activate && \
		python3 -m pip install --upgrade pip && \
		python3 -m pip install -e '.[ollama]'
	@echo "Setup complete. Activate with: source .venv/bin/activate"
	@echo "Or use direnv for automatic activation on cd."

clean:
	rm -rf .venv
	@echo "Cleaned .venv. Run 'make setup' (or cd with direnv) to recreate."

run: setup
	. .venv/bin/activate && lathe new
