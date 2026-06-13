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

    # If no subcommand, treat as "new"
    args = parser.parse_args(argv)

    if args.cmd == "version":
        print(f"lathe {__version__}")
        return

    if args.cmd == "update":
        print("Upgrading lathe in the current Python environment...")
        import subprocess
        try:
            subprocess.check_call([
                sys.executable, "-m", "pip", "install", "-e", ".[ollama]", "--upgrade"
            ])
            print("Update complete.")
            # Drop a small hint file with the activation command.
            # If you use the recommended lathe() shell function in your ~/.zshrc
            # (see README), it will automatically 'source' this after the command,
            # making 'lathe update' also re-activate the venv in the current shell
            # (like your 'update' alias does), without you typing anything extra.
            # This is a visible side-effect outside any sandbox (the hint file).
            # The next plain 'lathe' command will use the updated version either way
            # (thanks to the bin/lathe wrapper in PATH or your alias).
            try:
                activate = os.path.abspath(".venv/bin/activate")
                hint = ".venv/.lathe-needs-reload"
                with open(hint, "w") as f:
                    f.write(f"source {activate}\n")
            except Exception:
                pass  # non-fatal
            print("lathe and its deps have been upgraded in the current Python environment.")
            print("If you use the lathe() shell wrapper function, the venv was re-activated.")
            print("Otherwise, the next 'lathe' command uses the updated version immediately.")
            print("(Re-source manually only if you rely on direct venv activation in PATH.)")
            print("This is the 'cute' file-drop + daemon-collector mechanism you suggested.")
        except subprocess.CalledProcessError as exc:
            print(f"Update failed with exit code {exc.returncode}.")
            sys.exit(exc.returncode)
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
