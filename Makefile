# Simple helpers for the-lathe-of-heaven development.
# Use `source ./update` for the UPDATE COMMAND (does venv + upgrade + activates
# the current shell so the next line can be bare "lathe new").
# .envrc (with direnv) only auto-activates (never upgrades).
# Desired session: exactly two lines -- source ./update then "lathe new".

.PHONY: setup update clean run shell help

help:
	@echo "Targets:"
	@echo "  setup       - Create .venv + install (for a fresh clone or after clean)"
	@echo "  update      - Upgrade only (using full venv paths; does *not* activate your shell)"
	@echo "  stop-ollama - Kill Ollama processes + unload macOS launch agents (stops relaunch on 11434)"
	@echo "  run         - update + run the game (in an activated subshell)"
	@echo "  shell       - Start a new interactive shell with venv activated"
	@echo "  clean       - Remove .venv"
	@echo ""
	@echo "Recommended two-line session for each new session:"
	@echo "  source ./update"
	@echo "  lathe new"
	@echo ""
	@echo "  (Exactly the two lines you want. 'source ./update' is the UPDATE COMMAND;"
	@echo "   it performs the upgrade *and* activates the venv in your current shell"
	@echo "   so that bare 'lathe new' works on the second line.)"
	@echo "  If you alias it in ~/.zshrc (e.g. alias update='source ./update'), that alias is permanent"
	@echo "  across new shells. The project never touches your ~/.zshrc automatically."
	@echo ""
	@echo "  Alternatives (no sourcing required):"
	@echo "    make update && ./bin/lathe new   # the wrapper always finds the venv's lathe"
	@echo "    make run                         # one command that does everything + plays"
	@echo ""
	@echo "To make bare 'lathe' (and 'lathe new') work from ANY directory (globally):"
	@echo "  Add this line to your ~/.zshrc (like you did for the 'update' alias):"
	@echo "    export PATH=\"/full/path/to/the-lathe-of-heaven/bin:\$PATH\""
	@echo "  Then 'source ~/.zshrc'. The ./bin/lathe wrapper handles the venv for you."
	@echo "  The project never auto-edits your ~/.zshrc."
	@echo ""
	@echo "Note: the game now runs as a child of the launcher (not exec-replacing the shell"
	@echo "process). Errors or :quit will return you to your normal shell prompt instead of"
	@echo "making the terminal think its direct child died (\"[Process completed]\" / window close)."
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
	@echo "Update complete (make target)."
	@echo ""
	@echo "To get the exact two-line flow with bare 'lathe new' on line 2,"
	@echo "use the dedicated script instead of the make target:"
	@echo "  source ./update"
	@echo "  lathe new"
	@echo ""
	@echo "(The ./update script does the upgrade + activates the venv in the"
	@echo "current shell because it is sourced. The make target cannot do that.)"

stop-ollama:
	@echo "Stopping any Ollama processes and disabling macOS auto-relaunch (launch agents)..."
	@echo "  (This targets common launch agents that cause relaunch on 11434 even without desktop app.)"
	-pkill -9 -f ollama || true
	-killall -9 Ollama ollama 2>/dev/null || true
	-brew services stop ollama 2>/dev/null || true
	-for plist in ~/Library/LaunchAgents/*ollama*.plist /Library/LaunchAgents/*ollama*.plist /Library/LaunchDaemons/*ollama*.plist; do \
		if [ -f "$$plist" ]; then \
			echo "  Unloading $$plist"; \
			launchctl unload -w "$$plist" 2>/dev/null || true; \
			launchctl bootout gui/$$(id -u) "$$plist" 2>/dev/null || true; \
		fi; \
	done
	-sleep 1
	-pkill -9 -f ollama || true
	@echo "Ollama killed and launch agents unloaded (with -w to persist disable)."
	@echo "Verify with these (should show nothing):"
	@echo "  launchctl list | grep -i ollama"
	@echo "  ps aux | grep -i ollama | grep -v grep"
	@echo "  lsof -i :11434 -sTCP:LISTEN"
	@echo ""
	@echo "To re-enable later (after your Lathe session):"
	@echo "  launchctl load ~/Library/LaunchAgents/com.ollama.ollama.plist"
	@echo "  # or brew services start ollama"
	@echo ""
	@echo "Then start controlled UDS server in a *separate tab* (see README or error messages for exact commands)."
	@true  # Always exit 0. Per maxim: NEVER kill the user's terminal on expected cases (non-zero make would trigger set -e in shell or tab close).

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

.PHONY: setup update stop-ollama clean run shell help
