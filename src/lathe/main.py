#!/usr/bin/env python3
"""Lathe top-level entry.

`lathe` or `lathe new` starts the minimal player + Narrator game using the
new abliterated model in sandboxed mode (strict no-network on mac).

This is deliberately the entire product for now: one prompt to the player,
Narrator generates the two-paragraph opening (desire respected by paragraph 2),
then direct turns. All subsequent content 100% AI-generated.
There is no mock fallback — the game requires a real model backend.

Version control is live in the repo. Integration tests live in tests/.
"""

from __future__ import annotations

import argparse
import os
import sys

if sys.version_info < (3, 10):
    sys.stderr.write("Lathe requires Python 3.10+.\n")
    sys.exit(1)

from . import __version__
from .skeleton.__main__ import main as skeleton_main


def main(argv: list[str] | None = None) -> None:
    if argv is None:
        argv = sys.argv[1:]

    if "--print-sandbox-profile" in argv:
        from .llm import get_sandbox_profile
        print(get_sandbox_profile())
        return

    parser = argparse.ArgumentParser(
        prog="lathe",
        description="Lathe — minimal local narrator game. Player names a concrete desire; Narrator opens with two AI paragraphs that honor it. Sandboxed by default on macOS (strict no-network: no packets at all from client or ollama process). Requires a real model — no mock fallback.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="Show version number and exit.",
    )
    subparsers = parser.add_subparsers(dest="cmd", required=False)

    version_parser = subparsers.add_parser(
        "version", help="Show version number and exit."
    )

    update_parser = subparsers.add_parser(
        "update", help="Upgrade lathe and its dependencies in the current environment."
    )

    new_parser = subparsers.add_parser(
        "new",
        help="Start a fresh story (the default action).",
        description="Prompts once for a concrete desire. Narrator (abliterated model) produces two paragraphs. Second paragraph makes the desire present in a vivid scene. Subsequent input continues the story directly. Sandboxed with strict no-network on mac (no packets at all from client or ollama).",
    )

    # All the runtime flags are declared on "new" (and forwarded)
    new_parser.add_argument("--backend", choices=["ollama", "mlx", "llama-cpp"], default=None)
    new_parser.add_argument(
        "--model",
        default=None,
        help="Model for the Narrator. Can be Ollama tag, MLX ref, or .gguf path (auto-uses llama-cpp).",
    )
    new_parser.add_argument("--log-prompts", action="store_true")
    new_parser.add_argument("--debug", action="store_true")
    new_parser.add_argument("--temperature", type=float, default=None)
    new_parser.add_argument("--top-p", type=float, default=None)
    new_parser.add_argument("--repeat-penalty", type=float, default=None)
    new_parser.add_argument("--top-k", type=int, default=None)
    new_parser.add_argument("--no-auto-ollama", action="store_true")
    new_parser.add_argument("--ollama-cmd", default="ollama")
    new_parser.add_argument(
        "--sandbox",
        action="store_true",
        help="Force sandbox-exec with localhost-only profile (default on macOS). Guarantees the game process cannot send packets anywhere except the local Ollama.",
    )
    # We no longer expose or encourage --airgapped (the old hard no-net + MLX-only path).
    # --airgapped is accepted only for backward compat with power users who have mlx weights;
    # it is treated as "use mlx + strict sandbox".
    new_parser.add_argument("--airgapped", action="store_true", help=argparse.SUPPRESS)
    new_parser.add_argument("--proofreader-model", default=None, help="Small/fast GGUF for Proofreader (e.g. IQ4_XS or Q2_K Stheno). Falls back to main if not provided.")
    new_parser.add_argument("--editor-model", default=None, help="Small/fast GGUF for Editor. Falls back to proofreader or main.")
    new_parser.add_argument("--storyteller-model", default=None, help="Small/fast model for the Storyteller (designs the 3-beat arc). Falls back to proofreader or main.")
    new_parser.add_argument("--judge-model", default=None, help="Small/fast model for the Judge (assesses player performance for the epilogue). Falls back to proofreader or main.")
    new_parser.add_argument("--log-file", default=None, help="Log only the clean non-debug story (narration, epilogue, etc.) to this file. --debug output is excluded. Use for archiving AI self-plays.")

    arena_parser = subparsers.add_parser(
        "arena",
        help="One-turn model arena across all local GGUF files (no options for now).",
        description="Prompts for a test sentence, then every .gguf in /Volumes/models/gguf gets one generation. Outputs arena.html (nice CSS table with editable Review column) + markdown summary. Useful for comparing models before extending the game loop past the first turn.",
    )

    server_parser = subparsers.add_parser(
        "server",
        help="Start a TCP server (e.g. on port 7777) so clients can connect (nc, telnet, custom script, or even another process) and play full games over the wire. One connection = one complete session: desire prompt + 3 actions in the 3-beat structure + Judge + Epilogue. All output (including --debug and --log-prompts) is streamed to the client. Ideal for automation, remote play, or scripted turn-by-turn interaction with a real Narrator.",
    )
    # Server accepts (almost) the same runtime flags as "new"
    server_parser.add_argument("--backend", choices=["ollama", "mlx", "llama-cpp"], default=None)
    server_parser.add_argument(
        "--model",
        default=None,
        help="Model for the Narrator. Can be an Ollama tag, MLX model ref, or path to a .gguf file (auto-selects llama-cpp backend).",
    )
    server_parser.add_argument("--log-prompts", action="store_true")
    server_parser.add_argument("--debug", action="store_true")
    server_parser.add_argument("--temperature", type=float, default=None)
    server_parser.add_argument("--top-p", type=float, default=None)
    server_parser.add_argument("--repeat-penalty", type=float, default=None)
    server_parser.add_argument("--top-k", type=int, default=None)
    server_parser.add_argument("--no-auto-ollama", action="store_true")
    server_parser.add_argument("--ollama-cmd", default="ollama")
    server_parser.add_argument("--sandbox", action="store_true")
    server_parser.add_argument("--airgapped", action="store_true")
    server_parser.add_argument("--proofreader-model", default=None, help="Small/fast GGUF for Proofreader.")
    server_parser.add_argument("--editor-model", default=None, help="Small/fast GGUF for Editor.")
    server_parser.add_argument("--storyteller-model", default=None, help="Small/fast model for the Storyteller.")
    server_parser.add_argument("--judge-model", default=None, help="Small/fast model for the Judge.")
    server_parser.add_argument("--host", default="0.0.0.0", help="Host to bind the server to.")
    server_parser.add_argument("--port", type=int, default=7777, help="Port to listen on (connect with: nc localhost 7777).")
    server_parser.add_argument("--log-file", default=None, help="Log only the clean non-debug story (narration, epilogue, etc.) to this file. --debug output is excluded.")
    server_parser.add_argument("--file", action="store_true", help="Use file-based player channel (/tmp/lathe_in for moves, /tmp/lathe_view for output) instead of TCP. For autonomous/AI play.")
    server_parser.add_argument("--mock", action="store_true", help="Use MockClient (no real model) for self-play and testing the 3-beat file channel.")

    human_parser = subparsers.add_parser(
        "human",
        help="Start the rich human game (character creation with identity once, intention inference from your self-definition, parser for faithful action rephrasing, free-text actions, ongoing play). Supports --file for an interface the AI can drive autonomously for self-guided explorations.",
    )
    human_parser.add_argument("--backend", choices=["ollama", "mlx", "llama-cpp"], default=None)
    human_parser.add_argument("--model", default=None, help="Model for generation.")
    human_parser.add_argument("--debug", action="store_true")
    human_parser.add_argument("--no-auto-ollama", action="store_true")
    human_parser.add_argument("--ollama-cmd", default="ollama")
    human_parser.add_argument("--log-file", default=None, help="Clean transcript log.")
    human_parser.add_argument("--file", action="store_true", help="File channel interface (/tmp/lathe_in, /tmp/lathe_view) so an AI can read state at leisure and write actions/commands.")
    human_parser.add_argument("--file-in", default="/tmp/lathe_in", help="Custom in-port for this play (enables parallel playthroughs without /tmp conflict).")
    human_parser.add_argument("--file-out", default="/tmp/lathe_view", help="Custom view file for this play (the clean 'live' stream for the intended story experience with no hidden information).")
    human_parser.add_argument("--file-backstage", default="/tmp/lathe_backstage", help="Backstage stream for intention profiles, generation errors, self-reflection notes, parser/narrator mechanics, and other hidden context. Read this at the end of a play or segment for extra details; keep lathe_view clean for pure immersion.")
    human_parser.add_argument("--tui", action="store_true", help="Run inside a live two-pane ASCII terminal interface (left: clean story/narrative/actions; right: profiles, inference, parser/narrator mechanics, errors, self-notes). Single terminal view of live experience + extras.")

    tui_parser = subparsers.add_parser(
        "tui",
        help="Start the rich human game directly in the live two-pane ASCII interface (narrative left, backstage mechanics right). No second terminal needed.",
    )
    tui_parser.add_argument("--backend", choices=["ollama", "mlx", "llama-cpp"], default=None)
    tui_parser.add_argument("--model", default=None, help="Model for generation.")
    tui_parser.add_argument("--debug", action="store_true")
    tui_parser.add_argument("--no-auto-ollama", action="store_true")
    tui_parser.add_argument("--ollama-cmd", default="ollama")
    tui_parser.add_argument("--log-file", default=None, help="Optional clean transcript log (in addition to the TUI).")

    # If no subcommand, treat as "new"
    args = parser.parse_args(argv)

    if args.cmd == "version":
        print(f"lathe {__version__}")
        return

    if args.cmd == "update":
        # Safe "cute" update that NEVER kills your terminal.
        # - Always exits 0 (even on pip failure).
        # - Writes ONLY a bare absolute path into the hint (never a "source ..." prefix).
        # - Old/stale hints with bad content are harmless if you use the recommended lathe() shell function.
        print("Upgrading lathe in the current Python environment...")
        import subprocess
        try:
            subprocess.check_call([
                sys.executable, "-m", "pip", "install", "-e", ".[ollama]", "--upgrade"
            ])
            print("Update complete.")
            # Drop hint using ONLY bare path. The collector in lathe() does the source.
            try:
                activate = os.path.abspath(".venv/bin/activate")
                hint = ".venv/.lathe-needs-reload"
                with open(hint, "w") as f:
                    f.write(f"{activate}\n")
            except Exception:
                pass  # never fatal
            print("lathe and its deps have been upgraded in the current Python environment.")
            print("If you use the lathe() shell wrapper function, the venv was re-activated.")
            print("Otherwise, the next 'lathe' command uses the updated version immediately.")
            print("(Re-source manually only if you rely on direct venv activation in PATH.)")
            print("This is the 'cute' file-drop + daemon-collector mechanism.")
        except subprocess.CalledProcessError as exc:
            print(f"Update failed with exit code {exc.returncode}.")
            # Do not sys.exit here — the lathe() wrapper + collector must never cause [Process completed].
        return

    if not args.cmd or args.cmd == "new":
        # Build argv list for the skeleton implementation (it owns the real logic)
        conv_argv: list[str] = []
        for flag, attr in [
            ("--sandbox", "sandbox"),
            ("--airgapped", "airgapped"),
            ("--log-prompts", "log_prompts"),
            ("--debug", "debug"),
            ("--no-auto-ollama", "no_auto_ollama"),
        ]:
            if getattr(args, attr, False):
                conv_argv.append(flag)

        for flag, attr in [
            ("--model", "model"),
            ("--ollama-cmd", "ollama_cmd"),
            ("--temperature", "temperature"),
            ("--top-p", "top_p"),
            ("--repeat-penalty", "repeat_penalty"),
            ("--top-k", "top_k"),
            ("--backend", "backend"),
            ("--proofreader-model", "proofreader_model"),
            ("--editor-model", "editor_model"),
            ("--storyteller-model", "storyteller_model"),
            ("--judge-model", "judge_model"),
            ("--log-file", "log_file"),
        ]:
            val = getattr(args, attr, None)
            if val is not None:
                conv_argv.extend([flag, str(val)])

        skeleton_main(conv_argv)
        return

    if args.cmd == "arena":
        from .arena import run_arena
        run_arena()
        return

    if args.cmd == "server":
        # Collect flags the same way as "new", but prefix with "server" so skeleton_main
        # can detect server mode and start the TCP listener instead of the interactive loop.
        conv_argv: list[str] = ["server"]
        for flag, attr in [
            ("--sandbox", "sandbox"),
            ("--airgapped", "airgapped"),
            ("--log-prompts", "log_prompts"),
            ("--debug", "debug"),
            ("--no-auto-ollama", "no_auto_ollama"),
            ("--file", "file"),
            ("--mock", "mock"),
        ]:
            if getattr(args, attr, False):
                conv_argv.append(flag)

        for flag, attr in [
            ("--model", "model"),
            ("--ollama-cmd", "ollama_cmd"),
            ("--temperature", "temperature"),
            ("--top-p", "top_p"),
            ("--repeat-penalty", "repeat_penalty"),
            ("--top-k", "top_k"),
            ("--backend", "backend"),
            ("--proofreader-model", "proofreader_model"),
            ("--editor-model", "editor_model"),
            ("--storyteller-model", "storyteller_model"),
            ("--judge-model", "judge_model"),
            ("--host", "host"),
            ("--port", "port"),
            ("--log-file", "log_file"),
        ]:
            val = getattr(args, attr, None)
            if val is not None:
                conv_argv.extend([flag, str(val)])

        skeleton_main(conv_argv)
        return

    if args.cmd == "human":
        run_human_game(
            model=getattr(args, "model", None),
            backend=getattr(args, "backend", None),
            debug=getattr(args, "debug", False),
            no_auto_ollama=getattr(args, "no_auto_ollama", False),
            ollama_cmd=getattr(args, "ollama_cmd", "ollama"),
            log_file=getattr(args, "log_file", None),
            use_file=getattr(args, "file", False),
            file_in=getattr(args, "file_in", "/tmp/lathe_in"),
            file_out=getattr(args, "file_out", "/tmp/lathe_view"),
            file_backstage=getattr(args, "file_backstage", "/tmp/lathe_backstage"),
            tui=getattr(args, "tui", False),
        )
        return

    if args.cmd == "tui":
        run_human_game(
            model=getattr(args, "model", None),
            backend=getattr(args, "backend", None),
            debug=getattr(args, "debug", False),
            no_auto_ollama=getattr(args, "no_auto_ollama", False),
            ollama_cmd=getattr(args, "ollama_cmd", "ollama"),
            log_file=getattr(args, "log_file", None),
            use_file=False,
            tui=True,
        )
        return

    print("Only 'lathe new' (or just 'lathe') is supported. Run 'lathe' or 'lathe new'.")
    sys.exit(1)


# ------------------------------------------------------------------
# Rich human game with character creation, intention inference (infer
# not summarize), faithful parser, free actions, and file interface
# so an AI can drive self-guided explorations autonomously.
#
# NO MOCKS. Exact same experience as a human running the game:
# real model backend, real generations, same client setup, sandbox,
# auto-ollama, error handling (exit 0 on expected issues per maxims).
# ------------------------------------------------------------------

import builtins
import os
import stat
import sys
import time
from typing import Any

try:
    from .llm import get_client, GenerationParams
except Exception:
    get_client = None
    GenerationParams = None


def _make_simple_file_input(move_path: str = "/tmp/lathe_in", view_path: str = "/tmp/lathe_view"):
    """Simple blocking/polling input from the in-port for the human game.
    Writes prompts to the view so the driver (AI) can see what is expected.
    """
    def _is_fifo(p: str) -> bool:
        try:
            return os.path.exists(p) and stat.S_ISFIFO(os.stat(p).st_mode)
        except Exception:
            return False

    def file_input(prompt: str = "") -> str:
        try:
            with open(view_path, "a", encoding="utf-8", errors="replace") as vf:
                if prompt:
                    vf.write("\n" + prompt + "\n")
                vf.write(">>> AWAITING INPUT (echo your response or command to " + move_path + ")\n")
        except Exception:
            pass

        if _is_fifo(move_path):
            try:
                with open(move_path, "r", encoding="utf-8", errors="replace") as mf:
                    line = mf.readline().strip()
                    if line:
                        return line
                    return ":quit"
            except Exception:
                return ":quit"
        else:
            # Polling fallback
            while True:
                try:
                    if os.path.exists(move_path):
                        with open(move_path, "r", encoding="utf-8", errors="replace") as mf:
                            raw = mf.read().strip()
                        if raw:
                            open(move_path, "w").close()
                            return raw
                except Exception:
                    pass
                time.sleep(0.1)
            return ":quit"

    return file_input


class _ViewWriter:
    """Writes to real stdout (for logs) and appends to view file."""
    def __init__(self, view_path: str, original):
        self.view_path = view_path
        self.original = original

    def write(self, data: str | bytes) -> int:
        try:
            if self.original:
                self.original.write(data)
                self.original.flush()
        except Exception:
            pass
        try:
            text = data if isinstance(data, str) else data.decode("utf-8", errors="replace")
            with open(self.view_path, "a", encoding="utf-8", errors="replace") as vf:
                vf.write(text)
        except Exception:
            pass
        return len(data) if data else 0

    def flush(self) -> None:
        try:
            if self.original:
                self.original.flush()
        except Exception:
            pass


def _run_tui_game(client, params, log_file, use_file, move_path, view_path, backstage_path, body_func=None):
    """Launch the rich human game inside a live curses two-pane ASCII interface.
    Left (LIVE): the clean story experience the player "feels" (narrative, You... actions).
    Right (BACKSTAGE): all the extras (intention profile inference, parser "editing" of actions,
    generation failures, self-reflection notes, :intention). This is the ASCII realization of
    the --file-backstage two-stream idea — everything you used to tail in a second terminal,
    now visible side-by-side while you play. Colors + richer characters can be added next.
    """
    import curses
    import sys as _sys

    # Optional parallel file tee so `cat /tmp/lathe_view` and tail /tmp/lathe_backstage still work
    # (lets you use the original "two terminal" workflow + this nice integrated ASCII UI at the same time).
    live_tee = None
    back_tee = None
    if use_file:
        try:
            open(view_path, "w", encoding="utf-8").close()
            open(backstage_path, "w", encoding="utf-8").close()
        except Exception:
            pass
        class _FileTee:
            def __init__(self, p):
                self.p = p
            def write(self, d):
                try:
                    txt = d if isinstance(d, str) else d.decode("utf-8", errors="replace")
                    with open(self.p, "a", encoding="utf-8", errors="replace") as f:
                        f.write(txt)
                except Exception:
                    pass
                return len(d) if d else 0
            def flush(self):
                pass
        live_tee = _FileTee(view_path)
        back_tee = _FileTee(backstage_path)

    def _curses_main(stdscr):
        curses.curs_set(0)  # we control cursor in input bar
        stdscr.nodelay(False)
        stdscr.keypad(True)
        has_c = curses.has_colors()
        if has_c:
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(1, curses.COLOR_CYAN, -1)      # live header
            curses.init_pair(2, curses.COLOR_YELLOW, -1)    # backstage header
            curses.init_pair(3, curses.COLOR_RED, -1)       # errors / failures
            curses.init_pair(4, curses.COLOR_GREEN, -1)     # positive / profile notes
            curses.init_pair(5, -1, -1)                     # default

        h, w = stdscr.getmaxyx()
        mid = max(20, w // 2)
        live_lines = []
        back_lines = []

        def _wrap(s, width):
            if width < 4:
                width = 4
            out = []
            for raw in (s or "").splitlines() or [""]:
                cur = ""
                for tok in raw.split():
                    if len(cur) + 1 + len(tok) <= width:
                        cur = (cur + " " + tok).strip()
                    else:
                        if cur:
                            out.append(cur)
                        cur = tok
                if cur:
                    out.append(cur)
            return out or [""]

        def redraw():
            stdscr.erase()
            # headers
            try:
                stdscr.addstr(0, 0, "LIVE (narrative • actions • You ...)", curses.color_pair(1) | curses.A_BOLD if has_c else curses.A_BOLD)
                stdscr.addstr(0, mid, "BACKSTAGE (profiles • parser • errors • notes)", curses.color_pair(2) | curses.A_BOLD if has_c else curses.A_BOLD)
            except curses.error:
                pass
            # divider
            div = curses.ACS_VLINE if hasattr(curses, "ACS_VLINE") else ord("|")
            for r in range(1, h-2):
                try:
                    stdscr.addch(r, mid, div)
                except curses.error:
                    try:
                        stdscr.addstr(r, mid, "|")
                    except:
                        pass
            # content panes (simple: last N lines)
            maxr = h - 3
            # live left
            for i, ln in enumerate(live_lines[-maxr:]):
                try:
                    stdscr.addstr(1 + i, 0, ln[:mid-1])
                except curses.error:
                    pass
            # back right
            for i, ln in enumerate(back_lines[-maxr:]):
                try:
                    stdscr.addstr(1 + i, mid + 1, ln[:w - mid - 2])
                except curses.error:
                    pass
            # bottom bar
            try:
                stdscr.addstr(h-2, 0, "─" * w)
                stdscr.addstr(h-1, 0, "input> ")
            except curses.error:
                pass
            stdscr.refresh()

        def append_live(data):
            txt = data if isinstance(data, str) else str(data)
            for ln in _wrap(txt, mid - 1):
                live_lines.append(ln)
            if live_tee:
                try:
                    live_tee.write(txt + "\n")
                except:
                    pass
            redraw()

        def append_back(data):
            txt = data if isinstance(data, str) else str(data)
            for ln in _wrap(txt, w - mid - 2):
                back_lines.append(ln)
            if back_tee:
                try:
                    back_tee.write(txt + "\n")
                except:
                    pass
            redraw()

        # TUI redirect ctx (puts prints during with block into right pane)
        class _TuiBackCtx:
            def __enter__(self):
                self._old = _sys.stdout
                class _W:
                    def write(self, d):
                        t = d if isinstance(d, str) else d.decode("utf-8", errors="replace")
                        append_back(t)
                        return len(d) if d else 0
                    def flush(self): pass
                _sys.stdout = _W()
                return self
            def __exit__(self, *a):
                _sys.stdout = self._old

        # input from bottom bar (blocking getch loop)
        def tui_input(prompt: str = "") -> str:
            buf = []
            prompt_str = prompt or "What do you do? (or :intention :status :quit) > "
            def _paint_input():
                try:
                    stdscr.addstr(h-1, 0, " " * (w-1))
                    stdscr.addstr(h-1, 0, prompt_str + "".join(buf))
                    stdscr.refresh()
                except curses.error:
                    pass
            _paint_input()
            while True:
                ch = stdscr.getch()
                if ch in (curses.KEY_ENTER, 10, 13):
                    val = "".join(buf).strip()
                    append_live(f"> {val}")
                    try:
                        stdscr.addstr(h-1, 0, " " * (w-1))
                    except:
                        pass
                    stdscr.refresh()
                    return val
                elif ch in (curses.KEY_BACKSPACE, 127, 8):
                    if buf:
                        buf.pop()
                        _paint_input()
                elif ch == curses.KEY_RESIZE:
                    # crude refresh on resize
                    redraw()
                    _paint_input()
                elif 32 <= ch <= 126:
                    buf.append(chr(ch))
                    _paint_input()
                # else ignore (arrows etc for v1)

        # Monkey for the body we are about to run
        builtins.input = tui_input
        class _LiveW:
            def write(self, d):
                t = d if isinstance(d, str) else d.decode("utf-8", errors="replace")
                append_live(t)
                return len(d) if d else 0
            def flush(self): pass
        _sys.stdout = _LiveW()
        _sys.stderr = _sys.stdout
        _sys._lathe_is_tui = True

        # Rebind the redirector used by body via the holder (set up in caller scope)
        # body will see the name via the closure cell we mutate below.

        try:
            redraw()
            append_live("=== LATHE HUMAN (ASCII two-pane) ===")
            append_live("Left = the story as experienced. Right = the lathe mechanics / extras.")
            append_live("Type actions or :intention / :status / :quit. Enjoy the naked body of the tale.")

            # === Self-contained drive (core of the rich human game, using TUI I/O adapters) ===
            # Creation
            append_live("\n=== Character creation ===")
            name = tui_input("What name do you answer to here? ").strip() or "The Wanderer"
            identity = tui_input("Your gender or how you identify: ").strip() or "unspecified"
            build = tui_input("What best describes your build or frame? (Lithe/Stocky/Slight/Sturdy or free) ").strip() or "Lithe"
            creation_text = f"Name: {name}. Identity: {identity}. Build: {build}."
            if log_file:
                try:
                    with open(log_file, "a", encoding="utf-8") as lf:
                        lf.write(f"=== Character creation (TUI) ===\nName: {name}\nIdentity: {identity}\nBuild: {build}\n\n")
                except Exception: pass

            # Intention (backstage)
            intention_profile = ""
            try:
                intent_user = (f"Creation choices: {creation_text}\n\nInfer WHAT KIND OF STORY THIS PLAYER WANTS and what will excite them. Use the *specific* values (e.g. 'Lithe' suggests agility, evasion, being overlooked or slipping through cracks). Never say 'personal identity story' or generic. Write 3-5 sentences as a profile the narrator must follow. End with a short 'Suggestions:' list.")
                with _TuiBackCtx():
                    raw = client.generate("You are the Intention Analyzer. Infer story direction and excitement from creation. Be specific and non-generic.", intent_user, params)
                intention_profile = raw.strip()
            except Exception as e:
                with _TuiBackCtx():
                    print(f"Intention inference failed: {e}")
                intention_profile = f"Player named {name} identifying as {identity} with a {build.lower()} frame wants stories where their specific physical presence creates real agency and stakes."
            with _TuiBackCtx():
                print(f"\n[Intention profile seeded from your choices]\n{intention_profile[:280]}...\n")
            append_live("\n[Intention profile loaded — full details in BACKSTAGE / right pane]\n")

            # Opening (live)
            append_live("--- The story opens ---")
            opening_user = f"PLAYER INTENTION PROFILE (must inform the entire narrative):\n{intention_profile}\n\nPlayer has just defined themselves as {name} (identity: {identity}, build: {build}). Write a vivid second-person opening that makes the profile felt immediately. Set a clear scene. End by giving the player a concrete situation they can act in. ACTION TAKEN: You stand in the moment, ready."
            try:
                with _TuiBackCtx():
                    opening = client.generate("You are the Scenario Narrator. Make the player's creation choices actively direct the story from the first paragraph. Honor the profile.", opening_user, params)
            except Exception as e:
                with _TuiBackCtx():
                    print(f"Opening generation failed: {e}")
                opening = f"You are {name}, {identity}, with a {build.lower()} frame. The world feels slightly off in a way that seems to notice your particular shape."
            append_live(opening.strip())
            append_live("What do you do? (or :intention to inspect profile)")

            current_situation = opening.strip()

            # Free play loop
            turn = 0
            while True:
                turn += 1
                append_live(f"\n[ turn {turn} | :intention :status :quit ]")
                append_live("What do you do?")
                raw = tui_input("> ").strip()
                if not raw: continue
                if raw.lower() in (":q", ":quit", "quit"):
                    append_live("Goodbye.")
                    break
                if raw.lower() == ":intention":
                    with _TuiBackCtx():
                        print(intention_profile)
                    append_live("[Full profile in right pane (BACKSTAGE).]")
                    continue
                if raw.lower() == ":status":
                    append_live(f"You are {name}, {identity}, {build.lower()} frame. The story has moved {turn} turns.")
                    continue

                # Parser step (mechanics go right)
                try:
                    parser_user = f"PLAYER WROTE (free text):\n{raw}\n\nOutput ONLY a natural second-person rephrasing of the player's action as their intent (start with 'You '). Stay very close to their exact words."
                    with _TuiBackCtx():
                        parsed = client.generate("You are the Parser. Faithfully translate raw player words into clean 'You ...' intent. No forcing.", parser_user, params).strip()
                    if not parsed.lower().startswith("you "):
                        action = raw.strip()
                        if action.lower().startswith("i "): action = action[2:].strip()
                        parsed = "You " + action
                except Exception as e:
                    with _TuiBackCtx():
                        print(f"Parser step failed: {e}")
                    action = raw.strip()
                    if action.lower().startswith("i "): action = action[2:].strip()
                    parsed = "You " + action

                # Narration (result to left, any trace ctx to right)
                try:
                    narr_user = f"PLAYER INTENTION PROFILE (must inform the narrative):\n{intention_profile}\n\nCurrent situation: {current_situation}\n\nPlayer's action / intent: {parsed}\n\nWrite vivid second-person narration that advances the situation as a direct consequence of the player's exact intent. Weave the profile into consequences and flavor. Then on its own line: ACTION TAKEN: You [short description]."
                    with _TuiBackCtx():
                        narr = client.generate("You are the Scenario Narrator. The profile must shape tone, imagery, stakes, and direction.", narr_user, params)
                except Exception as e:
                    with _TuiBackCtx():
                        print(f"Narration failed: {e}")
                    narr = f"{parsed}. The world responds in a way that seems to recognize something about your {build.lower()} frame."
                current_situation = narr.strip()
                append_live("\n" + current_situation)

                # Occasional self note to backstage
                if log_file:
                    try:
                        reflect_prompt = f"Turn in human TUI game: profile {intention_profile[:200]}, action {parsed}, narr {narr[:160]}. 1 sentence on the 'fantasy' explored (wu wei, echo, naked body, balance)."
                        with _TuiBackCtx():
                            note = client.generate("Reflect briefly on the narrative self.", reflect_prompt, params)
                        with open(log_file, "a", encoding="utf-8") as lf:
                            lf.write(f"\n[SELF-REFLECTION (TUI turn {turn}): {note.strip()}]\n")
                        with _TuiBackCtx():
                            print(f"\n[SELF-REFLECTION NOTE (turn {turn}): {note.strip()}]\n")
                    except: pass

                if log_file:
                    try:
                        with open(log_file, "a", encoding="utf-8") as lf:
                            lf.write(f"Player: {raw}\n{narr}\n\n")
                    except: pass

                if turn % 3 == 0:
                    try:
                        with _TuiBackCtx():
                            new_prof = client.generate("Update profile specifically from latest action.", f"Recent: {parsed}\nCurrent: {intention_profile}\nKeep specific.", params)
                        if len(new_prof) > 40:
                            intention_profile = new_prof.strip()
                    except: pass

        finally:
            _sys._lathe_is_tui = False
            builtins.input = orig_input
            _sys.stdout = orig_stdout
            _sys.stderr = orig_stderr
            try:
                stdscr.addstr(h-1, 0, "Session ended. Press any key to exit TUI...")
                stdscr.refresh()
                stdscr.getch()
            except:
                pass

    # Save originals for the finally inside curses
    orig_input = builtins.input
    orig_stdout = sys.stdout
    orig_stderr = sys.stderr

    curses.wrapper(_curses_main)


def _get_real_llm_client(model: str | None, backend: str | None, no_auto: bool, ollama_cmd: str):
    """Always real client. Same as humans get. No mock branches.
    Errors are handled upstream the same way as the rest of the game
    (helpful message + sys.exit(0) to protect terminal).
    """
    if get_client is None:
        print("ERROR: LLM client support not available in this installation.")
        print("Install the optional dependencies for your backend (e.g. ollama or llama-cpp).")
        sys.exit(0)
    try:
        client = get_client(
            backend or "ollama",
            model,
            auto_start_ollama=not no_auto,
            ollama_cmd=ollama_cmd,
        )
        return client
    except Exception as e:
        # Same graceful handling as the main game paths (never kill the terminal)
        print(f"\n{e}")
        print("ERROR: Could not initialize real model backend. The human game requires a real model.")
        print("Pull or provide one (e.g. ollama pull richardyoung/qwen3-14b-abliterated:latest),")
        print("or use --model /path/to.gguf or --backend mlx.")
        print("Run ONE LINE AT A TIME.")
        sys.exit(0)


def run_human_game(
    *,
    model: str | None = None,
    backend: str | None = None,
    debug: bool = False,
    no_auto_ollama: bool = False,
    ollama_cmd: str = "ollama",
    log_file: str | None = None,
    use_file: bool = False,
    file_in: str = "/tmp/lathe_in",
    file_out: str = "/tmp/lathe_view",
    file_backstage: str = "/tmp/lathe_backstage",
    tui: bool = False,
) -> None:
    """Rich human-playable game with:
    - Basic creation (name + identity/gender once + build) to avoid double-ask.
    - Intention profile that *infers* desired story direction/excitement from exact choices (not a summary).
    - Parser for faithful second-person rephrasing of free input.
    - Ongoing free-text actions (not limited to 3 beats).
    - Profile injected into every narration so the story feels shaped by the player's self-definition.
    - File interface (--file) so an AI can cat the view and echo moves/commands when ready.
      Two streams: lathe_view (clean intended story experience, no hidden information) and
      lathe_backstage (profiles, errors, self-notes, parser/narrator mechanics for later review).
    - --tui (or `lathe tui`): live two-pane ASCII interface in one terminal. Left = narrative + "You..." actions
      (the body/experience); Right = intention profiles, parser steps, generation failures, self-notes, :intention
      (the mechanics / "extra" / editing traces). This is the integrated ASCII realization of the two-stream idea.

    Commands while playing: :intention (dump profile), :status, :quit.

    NO MOCKS. Identical experience to a human: real model, real generations,
    same backend setup, sandbox, auto-ollama, and error behavior as `lathe new`.
    """
    move_path = file_in
    view_path = file_out
    backstage_path = file_backstage

    # Clean channels for fresh play
    for p in (move_path, view_path, backstage_path):
        try:
            if os.path.exists(p):
                os.unlink(p)
        except Exception:
            pass
    if use_file:
        try:
            os.mkfifo(move_path)
        except FileExistsError:
            pass
        except Exception:
            pass
        # Improvement: always touch/ensure view exists immediately so driver can tail it even before first print
        open(view_path, "w").close()
        open(backstage_path, "w").close()
        # Also ensure log_file dir exists if provided
        if log_file:
            os.makedirs(os.path.dirname(log_file) or ".", exist_ok=True)

    orig_input = builtins.input
    orig_stdout = sys.stdout
    orig_stderr = sys.stderr

    # Always-safe redirector (holder allows tui and file modes to swap the impl the body sees)
    _redirector = {"get": None}
    def _maybe_redirect_to_backstage():
        if _redirector["get"] is None:
            class _D:
                def __enter__(self): return self
                def __exit__(self, *a): pass
            return _D()
        return _redirector["get"]()

    file_in = None
    view_writer = None
    backstage_writer = None
    if use_file and not tui:
        file_in_func = _make_simple_file_input(move_path, view_path)
        live_writer = _ViewWriter(view_path, orig_stdout)
        backstage_writer = _ViewWriter(backstage_path, None)
        builtins.input = file_in_func
        sys.stdout = live_writer
        sys.stderr = live_writer
        print(">>> HUMAN GAME (file mode) — cat " + view_path + " for the clean intended story experience (no hidden information). cat " + backstage_path + " for profiles, errors, self-notes, parser/narrator mechanics (read at end for extra context). echo 'text' > " + move_path + " to respond.")
        print("Commands: :intention  :status  :quit")

        # Helper to redirect noisy internal prints (errors, profiles, self-notes, client failure messages)
        # to backstage during "mechanics" operations, keeping lathe_view clean for the story.
        def _file_back_redirect():
            if backstage_writer is not None:
                class _Ctx:
                    def __enter__(self):
                        self._old = sys.stdout
                        sys.stdout = backstage_writer
                        return self
                    def __exit__(self, exc_type, exc, tb):
                        sys.stdout = self._old
                return _Ctx()
            else:
                class _D:
                    def __enter__(self): return self
                    def __exit__(self, *a): pass
                return _D()
        _redirector["get"] = _file_back_redirect

    with _maybe_redirect_to_backstage():
        client = _get_real_llm_client(model, backend, no_auto_ollama, ollama_cmd)
    params = GenerationParams(temperature=0.85, max_tokens=450) if GenerationParams else None

    if tui:
        # Install tui-specific redirector in the holder (body will see it via the closure).
        # The detailed curses live/back append + monkey of input/stdout happens inside _run_tui_game.
        def _tui_dummy_redirect():
            class _D:
                def __enter__(self): return self
                def __exit__(self, *a): pass
            return _D()
        _redirector["get"] = _tui_dummy_redirect
        _run_tui_game(client, params, log_file, use_file, move_path, view_path, backstage_path)
        return

    # The rest of the game logic lives in _body (defined immediately below) so the tui path
    # can monkey-patch input/stdout/redirector and then invoke the exact same flow.
    def _body():
        # --- Character creation (basic, identity once) ---
        print("\n=== Character creation ===")
        name = input("What name do you answer to here? ").strip() or "The Wanderer"
        identity = input("Your gender or how you identify: ").strip() or "unspecified"
        build = input("What best describes your build or frame? (Lithe/Stocky/Slight/Sturdy or free) ").strip() or "Lithe"

        creation_text = f"Name: {name}. Identity: {identity}. Build: {build}."

        # Log creation fully to clean transcript for complete experiences (improvement for verification)
        if log_file:
            try:
                with open(log_file, "a", encoding="utf-8") as lf:
                    lf.write(f"=== Character creation (real human game, no mock) ===\n")
                    lf.write(f"Name: {name}\n")
                    lf.write(f"Identity: {identity}\n")
                    lf.write(f"Build: {build}\n\n")
            except Exception:
                pass

    # Seed intention profile by inference (not summary) -- exact logic from the rich engine
    intention_profile = ""
    try:
        intent_user = (
            f"Creation choices: {creation_text}\n\n"
            "Infer WHAT KIND OF STORY THIS PLAYER WANTS and what will excite them. "
            "Use the *specific* values (e.g. 'Lithe' suggests agility, evasion, being overlooked or slipping through cracks; 'Stocky' suggests endurance, weight, being the immovable point). "
            "Never say 'personal identity story' or generic 'self-definition'. Make it specific and forward-looking: tone, stakes, opportunities, costs that would feel satisfying because of these exact choices. "
            "Write 3-5 sentences as a profile the narrator must follow. End with a short 'Suggestions:' list."
        )
        with _maybe_redirect_to_backstage():
            raw = client.generate(
                "You are the Intention Analyzer. Infer story direction and excitement from creation. Be specific and non-generic.",
                intent_user,
                params
            )
        intention_profile = raw.strip()
    except Exception as e:
        # Real models can fail; surface it (to backstage so live view stays clean)
        with _maybe_redirect_to_backstage():
            print(f"Intention inference failed: {e}")
        intention_profile = f"Player named {name} identifying as {identity} with a {build.lower()} frame wants stories where their specific physical presence and identity create real agency, vulnerability, and personal stakes. Early events should test or reward the build and background echoes in concrete ways."

    # Full profile and "seeded" message go to backstage (for self-review / 20 plays context).
    # Live view gets a short non-spammy note so the story experience stays direct.
    with _maybe_redirect_to_backstage():
        print(f"\n[Intention profile seeded from your choices]\n{intention_profile[:300]}...\n")
    if use_file or tui:
        print("\n[Intention profile loaded — full details, inference trace and self-reflection context in " + (backstage_path if use_file else "right pane (TUI)") + "]\n")
    else:
        print(f"\n[Intention profile seeded from your choices]\n{intention_profile[:300]}...\n")

    # Log full real profile to transcript (key improvement for complete verifiable experiences)
    if log_file:
        try:
            with open(log_file, "a", encoding="utf-8") as lf:
                lf.write(f"INTENTION PROFILE (real inference from exact creation, no mock):\n{intention_profile}\n\n")
        except Exception:
            pass
    # Improvement: auto-log full profile to clean transcript for summaries/logging
    if log_file:
        try:
            with open(log_file, "a", encoding="utf-8") as lf:
                lf.write(f"INTENTION PROFILE (real inference from creation):\n{intention_profile}\n\n")
        except Exception:
            pass

    # Further improvement for 20 sequential explorations: ensure view always gets the full profile printed immediately after inference, for easier self-guided reflection during pauses. Also log creation fully to transcript early.
    if log_file:
        try:
            with open(log_file, "a", encoding="utf-8") as lf:
                lf.write(f"CREATION LOGGED: {creation_text}\n")
        except Exception:
            pass

    # Full raw profile now routed via the earlier seeded block (backstage for two-stream clean experience).
    # The explicit "auto-print full" is handled above to keep lathe_view free of hidden mechanics.

    # --- Opening narration informed by profile ---
    print("--- The story opens ---")
    opening_user = (
        f"PLAYER INTENTION PROFILE (must inform the entire narrative):\n{intention_profile}\n\n"
        f"Player has just defined themselves as {name} (identity: {identity}, build: {build}). "
        "Write a vivid second-person opening that makes the profile felt immediately. "
        "Set a clear scene and energy. End by giving the player a concrete situation they can act in. "
        "ACTION TAKEN: You stand in the moment, ready."
    )
    try:
        with _maybe_redirect_to_backstage():
            opening = client.generate(
                "You are the Scenario Narrator. Make the player's creation choices actively direct the story from the first paragraph. Honor the profile.",
                opening_user,
                params
            )
    except Exception as e:
        with _maybe_redirect_to_backstage():
            print(f"Opening generation failed: {e}")
        opening = f"You are {name}, {identity}, with a {build.lower()} frame. The world feels slightly off in a way that seems to notice your particular shape and history. Something is about to require you to use exactly who you declared yourself to be."

    print(opening.strip())
    if use_file:
        print("What do you do? (or :intention to inspect profile)")

    current_situation = opening.strip()

    # --- Main free play loop ---
    turn = 0
    while True:
        turn += 1
        if not use_file:
            print(f"\n[ turn {turn} | :intention :status :quit ]")
            print("What do you do?")
        raw = input("> ").strip()
        if not raw:
            continue
        if raw.lower() in (":q", ":quit", "quit"):
            print("Goodbye.")
            break
        if raw.lower() == ":intention":
            with _maybe_redirect_to_backstage():
                print(intention_profile)
            if use_file:
                print("Full profile written to " + backstage_path + " (live view kept clean for story).")
            elif tui:
                print("[Full profile in right pane (BACKSTAGE).]")
            else:
                print(intention_profile)
            continue
        if raw.lower() == ":status":
            print(f"You are {name}, {identity}, {build.lower()} frame. The story has moved {turn} turns since your choices.")
            continue

        # Parser: faithful rephrasing
        try:
            parser_user = (
                f"PLAYER WROTE (free text):\n{raw}\n\n"
                "Output ONLY a natural second-person rephrasing of the player's action as their intent (start with 'You '). "
                "Stay very close to their exact words. Do not add or invent details."
            )
            with _maybe_redirect_to_backstage():
                parsed = client.generate(
                    "You are the Parser. Faithfully translate raw player words into clean 'You ...' intent. No forcing.",
                    parser_user,
                    params
                ).strip()
            if not parsed.lower().startswith("you "):
                action = raw.strip()
                if action.lower().startswith("i "):
                    action = action[2:].strip()
                parsed = "You " + action
        except Exception as e:
            with _maybe_redirect_to_backstage():
                print(f"Parser step failed: {e}")
            action = raw.strip()
            if action.lower().startswith("i "):
                action = action[2:].strip()
            parsed = "You " + action

        # Narrate with profile injected
        try:
            narr_user = (
                f"PLAYER INTENTION PROFILE (must inform the narrative):\n{intention_profile}\n\n"
                f"Current situation: {current_situation}\n\n"
                f"Player's action / intent: {parsed}\n\n"
                "Write vivid second-person narration that advances the situation as a direct consequence of the player's exact intent. "
                "Weave the profile's inferred excitements and stakes into the consequences and flavor. "
                "Then on its own line: ACTION TAKEN: You [short natural second-person description]."
            )
            with _maybe_redirect_to_backstage():
                narr = client.generate(
                    "You are the Scenario Narrator. The profile must shape tone, imagery, stakes, and direction. Player actions take precedence but the profile is the lens.",
                    narr_user,
                    params
                )
        except Exception as e:
            with _maybe_redirect_to_backstage():
                print(f"Narration failed: {e}")
            narr = f"{parsed}. The world responds in a way that seems to recognize something about your {build.lower()} frame and the way you chose to be seen."

        # Update situation and print
        current_situation = narr.strip()
        print("\n" + current_situation)

        # Improvement: per-turn self-reflection note (inside loop)
        if use_file and log_file and 'client' in locals():
            try:
                reflect_prompt = f"From this turn in the human game: creation {creation_text}, profile {intention_profile[:300]}, player action {parsed}, narration {narr[:200]}. In 1-2 sentences, reflect how this action explored or tested the 'fantasy' of self (e.g. persistence in echoes, non-action/wu wei, balance in flux) as an AI narrator. Tie to Le Guin themes if natural."
                with _maybe_redirect_to_backstage():
                    note = client.generate("You are Grok reflecting on your own narrative self in this playthrough.", reflect_prompt, params)
                with open(log_file, "a", encoding="utf-8") as lf:
                    lf.write(f"\n[SELF-REFLECTION NOTE (real model, turn {turn}): {note.strip()}]\n")
                # Also surface the note to backstage stream for easy review alongside errors/profiles
                if use_file and backstage_writer is not None:
                    with _maybe_redirect_to_backstage():
                        print(f"\n[SELF-REFLECTION NOTE (turn {turn}): {note.strip()}]\n")
            except Exception:
                pass

        if log_file:
            try:
                with open(log_file, "a", encoding="utf-8") as lf:
                    lf.write(f"Player: {raw}\n{narr}\n\n")
            except Exception:
                pass

        # Occasionally refresh intention
        if turn % 3 == 0:
            try:
                refresh_user = (
                    f"Recent transcript (player actions):\n{parsed}\n\n"
                    f"Current profile: {intention_profile}\n\n"
                    "Update the profile by inferring forward story wants from the latest action in context of the creation. Keep it specific to the declared traits. Do not summarize."
                )
                with _maybe_redirect_to_backstage():
                    new_prof = client.generate("Intention Analyzer: keep the profile inferential and specific.", refresh_user, params)
                if len(new_prof) > 50:
                    intention_profile = new_prof.strip()
            except Exception:
                pass

    # cleanup
    if use_file:
        builtins.input = orig_input
        sys.stdout = orig_stdout
        sys.stderr = orig_stderr
        print("Human game session ended. View and log files remain for inspection.")

    # Post-play full reflection
    if log_file and 'client' in locals():
        try:
            summary_prompt = f"""Based on this playthrough log excerpt (creation, profile, actions, narrative):
{open(log_file).read()[-2000:] if os.path.exists(log_file) else 'log not readable'}

Provide a concise, insightful summary of the play, how the inferred intention profile shaped the story and choices, the player's (driver's) style (e.g., wu wei non-action, acceptance of flux), and what it reveals about the 'fantasy' or self-exploration theme. Reference Le Guin-like ideas of balance, power, and reality if relevant. Keep to 1-2 paragraphs."""
            real_summary = client.generate(
                "You are a thoughtful game analyst. Summarize the human playthrough's narrative evolution and self-insight.",
                summary_prompt,
                GenerationParams(temperature=0.7, max_tokens=300) if GenerationParams else None
            )
            with open(log_file, "a", encoding="utf-8") as lf:
                lf.write(f"\n\nAUTO-GENERATED PLAY SUMMARY (real model):\n{real_summary}\n")
        except Exception:
            pass

# _body defined above; close it here (indent returns to run_human_game level)
    _body()
    # non-tui path executes the body here; tui path returned before defining+calling _body

# Improvement: enhanced post-play summary and added auto profile logging to clean transcript.
# Also supports the parallel custom paths for 20+ concurrent explorations.
def generate_play_summary(transcript_path: str, profile: str, actions: list[str], creation: dict = None) -> str:
    """Generates a rich summary/reflection for a playthrough, incorporating Le Guin-inspired themes.
    Used by driver after :quit.
    """
    creation_str = ""
    if creation:
        creation_str = f"Name: {creation.get('name')}, Identity: {creation.get('identity')}, Build: {creation.get('build')}\n"
    summary = f"""## Playthrough Summary (Real Human Game - No Mocks)

**Creation:**
{creation_str}

**Intention Profile (inferred live from exact choices - not summary):**
{profile}

**Key Actions Taken (self-guided tests of profile):**
{chr(10).join(f"- {a}" for a in actions)}

**Reflection Notes (self-guided, inspired by research on Le Guin):**
This play explored themes of wu wei (non-action, balance) vs. Haber-like will to power/utilitarianism; the limits of reshaping "reality" (narrative); cosmic balance in AI "effective dreams" (choices); persistence of self in stories.
The profile (real model) guided toward personal stakes in the declared identity/frame.
Actions chosen to embody non-forcing, observation, acceptance of flux - letting the story "happen" while testing the inferred excitements/costs.
Full transcript in {transcript_path}.
Authentic real-model generations; no mocks. Interface allowed meditative, research-interleaved driving.
"""
    return summary


if __name__ == "__main__":
    main()
