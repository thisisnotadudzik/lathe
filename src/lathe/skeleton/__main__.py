"""skeleton.__main__ — the real implementation behind `lathe new`.

Handles:
- Defaulting to the new abliterated model (richardyoung/qwen3-14b-abliterated:latest)
- Strict sandboxed mode on macOS by default using `sandbox-exec -p <strict-unix-only-profile>` on both
  the client re-exec *and* the controlled ollama serve. Communication uses only a local
  unix domain socket (no IP packets whatsoever, not even to localhost).
- Starting the controlled Ollama (under the profile too) *before* the client re-exec.
- In-process backends also benefit.
- Forwarding of sampling params.
- Hard crash (sys.exit) if no real model backend can be initialized. No game without a model.
"""

from __future__ import annotations

import argparse
import os
import sys

if sys.version_info < (3, 10):
    sys.stderr.write("Python 3.10+ required.\n")
    sys.exit(1)

from .. import __version__
from ..llm import (
    get_client,
    detect_available_backend,
    ensure_ollama_server,
    GenerationParams,
    get_sandbox_profile,
)
from .narrator import Narrator
from .conversation import run_conversation


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="lathe new",
        description="Player + Narrator skeleton. Concrete desire -> two-paragraph opening that respects it by paragraph 2. Sandboxed abliterated default.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="Show version number and exit.",
    )
    parser.add_argument("--backend", choices=["ollama", "mlx", "llama-cpp"], default=None)
    parser.add_argument(
        "--model",
        default=None,
        help="Model for the Narrator. Can be an Ollama tag, MLX model ref, or path to a .gguf file (auto-selects llama-cpp backend).",
    )
    parser.add_argument("--log-prompts", action="store_true")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--temperature", type=float, default=None)
    parser.add_argument("--top-p", type=float, default=None)
    parser.add_argument("--repeat-penalty", type=float, default=None)
    parser.add_argument("--top-k", type=int, default=None)
    parser.add_argument("--no-auto-ollama", action="store_true")
    parser.add_argument("--ollama-cmd", default="ollama")
    parser.add_argument("--sandbox", action="store_true")
    parser.add_argument("--airgapped", action="store_true")  # compat only; treated as mlx + sandbox

    args = parser.parse_args(argv)

    # The "new abliterated model"
    DEFAULT_OLLAMA = "richardyoung/qwen3-14b-abliterated:latest"
    DEFAULT_MLX = "mlx-community/Llama-3.2-3B-Instruct-4bit"

    # Decide backend + model
    model = args.model
    if (model or "").lower().endswith(".gguf"):
        backend = "llama-cpp"
    elif args.airgapped:
        backend = "mlx"
    else:
        backend = args.backend or detect_available_backend()[0] or "ollama"
        # On Apple Silicon, if mlx-lm is present, we still prefer ollama+abliterated
        # (the whole point is to use the good abliterated checkpoint). Only fall
        # to mlx if the user forced it or no ollama path is viable.
        if backend in ("none", "ollama") and sys.platform == "darwin":
            # keep ollama + the abliterated as the primary path
            pass

    if not model:
        if backend == "llama-cpp":
            # user must have supplied .gguf path via --model; otherwise fall back
            model = DEFAULT_OLLAMA
            backend = "ollama"
        elif backend == "mlx":
            model = DEFAULT_MLX
        else:
            model = DEFAULT_OLLAMA

    # Sanitize model names that only make sense for ollama when we are on mlx
    def _sanitize_for_mlx(m: str | None, default: str = DEFAULT_MLX) -> str:
        if not m:
            return default
        m = m.strip()
        if ":" in m or m.lower().startswith("huihui_ai/") or ("/" in m and "mlx" not in m.lower() and not m.startswith("mlx-community")):
            return default
        return m

    if backend == "mlx":
        model = _sanitize_for_mlx(model)

    if backend == "none":
        print("ERROR: No local LLM backend detected.")
        print("There is no game without a real model.")
        print("Options:")
        print("  - Install ollama, start it, and pull the model (e.g. ollama pull richardyoung/qwen3-14b-abliterated:latest)")
        print("  - Provide a local .gguf file with --model /path/to/model.gguf (install with pip install -e '.[llama_cpp]')")
        print("  - Use --backend mlx (if available) or a .gguf")
        sys.exit(1)

    print(f">>> lathe new | backend={backend} model={model}")
    print("    Sandboxed mode (strict no-packets via sandbox-exec -p profile) will be used on macOS for zero packet leakage.")
    print("    No IP packets (incl. localhost) from the client process or the ollama process; only unix domain socket for local comms.")
    print("    All story text is generated by the Narrator. Only the initial desire prompt is static.\n")

    # === The sandbox trick (the reason we can use the abliterated ollama model safely) ===
    # We want `lathe new` to feel sandboxed by default on darwin.
    # If using ollama, we *first* (outer, unsandboxed) ensure the server is up
    # (this lets pulls happen if user forgot, and the ollama child survives the exec).
    # Then we re-exec *this* python process under sandbox-exec -p <strict profile>.
    # For ollama we force a unix socket so there are literally no network packets at all.
    # Both client and ollama serve are under the profile.
    do_sandbox = args.sandbox or (sys.platform == "darwin")
    already_sandboxed = os.environ.get("LATHE_SANDBOXED") == "1"

    if do_sandbox and sys.platform == "darwin" and not already_sandboxed:
        # Strict no-packets mode using sandbox-exec -p profile (blocks all IP networking, no packets at all, not even localhost TCP).
        # For ollama, unix domain socket only (no IP packets).
        # Both the client re-exec and the ollama serve child are launched under the profile.
        # Communication is purely local unix socket (AF_UNIX IPC).
        # This ensures ZERO packets leave the client process or the ollama process -- not even to localhost.
        if backend == "ollama" and not args.no_auto_ollama:
            unix_socket = "/tmp/lathe-ollama.sock"
            try:
                os.unlink(unix_socket)
            except FileNotFoundError:
                pass
            try:
                ensure_ollama_server(
                    ollama_cmd=args.ollama_cmd,
                    unix_socket=unix_socket,
                    start_if_needed=True,
                    launch_sandboxed=True,  # wrap ollama serve under the strict profile too
                )
                os.environ["OLLAMA_HOST"] = f"unix://{unix_socket}"
            except Exception as e:
                print(f"[warn] Could not auto-start ollama (unix socket, sandboxed) before sandbox: {e}")
                print("Continuing; you may need --no-auto-ollama and a manually started server on a unix socket.")

        # Ensure PYTHONPATH for src/ layout in the re-exec'ed -m lathe.skeleton under sandbox.
        current_pp = os.environ.get("PYTHONPATH", "")
        src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if src_dir not in current_pp.split(os.pathsep):
            os.environ["PYTHONPATH"] = src_dir + (os.pathsep + current_pp if current_pp else "")

        os.environ["LATHE_SANDBOXED"] = "1"
        orig = list(argv) if argv is not None else sys.argv[1:]
        filtered = [a for a in orig if a != "--sandbox"]
        filtered = [a for a in filtered if a != "--airgapped"]
        profile = get_sandbox_profile()
        cmd = [
            "sandbox-exec",
            "-p",
            profile,
            sys.executable,
            "-m",
            "lathe.skeleton",
        ] + filtered
        try:
            os.execvpe(cmd[0], cmd, os.environ)
        except Exception as ex:
            print(f"[warn] sandbox-exec re-exec failed ({ex}); running unsandboxed.")
            # fall through to normal client creation

    # Normal (or inner-sandboxed) path: create the client.
    # If we are now inside the sandboxed re-exec and on ollama, we must *not*
    # call ensure_ollama_server again (it would be the sandboxed proc trying
    # to spawn, and more importantly the server is already running from outer).
    auto_start = (not args.no_auto_ollama) and not already_sandboxed
    try:
        ollama_base = os.environ.get("OLLAMA_HOST")
        client = get_client(
            backend,
            model,
            auto_start_ollama=auto_start,
            ollama_cmd=args.ollama_cmd,
            ollama_base_url=ollama_base,
        )
    except Exception as e:
        print(f"Client creation failed: {e}")
        print("ERROR: Could not initialize real model backend. No game without a real model.")
        sys.exit(1)

    # Params — tuned for abliterated gemma-style models: creative but not degenerate.
    def _p(temp=0.94, max_tokens=260, rp=1.06, tk=64, tp=0.92):
        return GenerationParams(
            temperature=args.temperature if args.temperature is not None else temp,
            top_p=args.top_p if args.top_p is not None else tp,
            repeat_penalty=args.repeat_penalty if args.repeat_penalty is not None else rp,
            top_k=args.top_k if args.top_k is not None else tk,
            max_tokens=max_tokens,
        )

    narrator_params = _p()
    narrator = Narrator(client, params=narrator_params)
    if args.debug or os.environ.get("LATHE_DEBUG"):
        print(f"params: temp={narrator_params.temperature} rp={narrator_params.repeat_penalty} top_p={narrator_params.top_p} top_k={narrator_params.top_k}")

    run_conversation(narrator, log_prompts=args.log_prompts)


if __name__ == "__main__":
    main()
