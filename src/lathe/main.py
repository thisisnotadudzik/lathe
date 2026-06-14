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

    print("Only 'lathe new' (or just 'lathe') is supported. Run 'lathe' or 'lathe new'.")
    sys.exit(1)


if __name__ == "__main__":
    main()
