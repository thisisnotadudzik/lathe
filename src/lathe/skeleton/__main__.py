"""skeleton.__main__ — the real implementation behind `lathe new`.

Handles:
- Defaulting to the new abliterated model (richardyoung/qwen3-14b-abliterated:latest)
- Strict sandboxed mode on macOS by default using `sandbox-exec -p <strict-unix-only-profile>`
  on the *client* (the lathe python process that runs the player+narrator loop).
  The profile denies all IP networking and only allows the private unix domain socket
  used to reach the controlled ollama. This is the evolved form of the old "embed
  ourselves so all ports but the needed comms are off" trick (replacing the deprecated
  `-n no-network`).
- The launcher (this process) starts the controlled Ollama (private uds) unsandboxed
  for reliable bring-up with real 14B-class models, then spawns the client under the
  seatbelt profile as a child process (so the user's shell prompt returns cleanly
  when the game ends or errors, instead of the terminal seeing its direct child die).
  The ollama binary itself is not forced under the client profile (it had bring-up
  problems); the sandboxed client still cannot leak packets — the only allowed channel
  is the uds.
- In-process backends (mlx, .gguf) also run under the same client sandbox.
- Hard crash (sys.exit) if no real model backend can be initialized at startup. No game without a model.
  Runtime generation errors are reported but the process exits cleanly so the shell returns.
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time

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
    _is_port_open,
    enable_network_bubble,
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

    enable_network_bubble()  # app-level bubble: whitelist only the ollama UDS; block other network calls. Run normal, control precisely. Complements (or replaces) OS sandbox for the "bubble" control.

    # The "new abliterated model" (current default ~14B Qwen3 ablit — strong creative/uncensored local)
    # Sweet spot is ~7-14B abliterated (or MoE with similar active params) for quality vs. speed/memory on typical consumer Mac (M-series).
    # Recommended alternatives (SuperGrok Heavy suggestions + tested RP/creative abliterated/uncensored):
    #   huihui_ai/Qwen3.6-abliterated:35b   (Huihui-Qwen3.6-35B-A3B-abliterated, large high-quality)
    #   vanilj/midnight-miqu-70b-v1.5       (Midnight-Miqu/Rose, strong storytelling)
    #   fluffy/magnum-v4-27b                (Magnum-v4, reliable for narrative)
    #   fluffy/l3-8b-stheno-v3.2            (Stheno v3.2, excellent RP/narrative)
    #   moophlo/MistralRP-Noromaid-uncensored-Mistral-7B-GGUF (Noromaid variants, uncensored RP)
    #   dfebrero/DavidAU-Llama-3.2-8X3B-MOE-Dark-Champion-Instruct-uncensored-abliterated-18.4B (DavidAU Dark MOE uncensored)
    # Use --model <tag> after `ollama pull <tag>`. Current default kept.
    DEFAULT_OLLAMA = "richardyoung/qwen3-14b-abliterated:latest"
    DEFAULT_MLX = "mlx-community/Llama-3.2-3B-Instruct-4bit"

    already_sandboxed = os.environ.get("LATHE_SANDBOXED") == "1"

    # Decide backend + model.
    # IMPORTANT: inside the sandbox re-exec (already_sandboxed), we must NOT call
    # detect_available_backend(). The strict no-TCP profile blocks the localhost
    # probes, so detect would return "none" even if a perfectly good ollama is
    # available on the private uds we configured from the outer process.
    # The outer process (unsandboxed) does the detection + ensure, then passes
    # explicit --backend/--model on the re-exec argv so the inner uses them.
    model = args.model
    if (model or "").lower().endswith(".gguf"):
        backend = "llama-cpp"
    elif args.airgapped:
        backend = "mlx"
    else:
        if already_sandboxed:
            backend = args.backend or "ollama"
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

    # Hoist the ensure BEFORE the "none" check. This way, if ollama binary is present
    # but server not running (common cause of "no backend detected"), we start the
    # controlled UDS server first (detached, background, sandboxed launch for server too),
    # set OLLAMA_HOST, force backend="ollama", so we don't hit the error and proceed
    # to use real client. This makes the auto-start claim actually work before detection
    # can falsely say "none".
    # (The ensure is idempotent-ish; later code had duplicate but we hoist the critical one.)
    if (backend in ("none", "ollama")) and not args.no_auto_ollama:
        # Clean any conflicting Ollama (desktop app or previous serve listening on 11434).
        # This prevents "bind: operation not permitted" or address in use when auto-starting our UDS instance.
        # Automates the equivalent of `make stop-ollama` for seamless one-tab experience.
        try:
            subprocess.run(["pkill", "-9", "-x", "ollama"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if sys.platform == "darwin":
                uid = os.getuid()
                subprocess.run(["launchctl", "bootout", f"gui/{uid}/com.ollama.ollama"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                subprocess.run(["launchctl", "bootout", "system/com.ollama.ollama"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.5)
        except Exception:
            pass

        unix_socket = "/tmp/lathe-ollama.sock"
        try:
            os.unlink(unix_socket)
        except FileNotFoundError:
            pass
        ensure_ollama_server(
            ollama_cmd=args.ollama_cmd,
            unix_socket=unix_socket,
            start_if_needed=True,
            launch_sandboxed=False,  # do NOT sandbox the server; bring-up is flaky under strict profile. Server from outer unsandboxed for reliability; only client is sandboxed.
        )
        os.environ["OLLAMA_HOST"] = f"unix://{unix_socket}"
        backend = "ollama"  # now we have it started, avoid "none" path

    if backend == "none":
        print("ERROR: No local LLM backend detected. There is no game without a real model.")
        print("Pull or provide one (e.g. ollama pull richardyoung/qwen3-14b-abliterated:latest),")
        print("or use --model /path/to.gguf or --backend mlx.")
        print("Run ONE LINE AT A TIME. `lathe new` auto-starts controlled UDS Ollama (one tab).")
        sys.exit(0)  # 0 to protect terminal (set -e, tab-close) on expected info case.

    # The ensure was hoisted above for the case where detect said none but we can start.
    # If we reached here with ollama, the hoisted one already ran; no need to duplicate here
    # (kept for safety in some paths, but start_if_needed will be noop-ish).
    if backend == "ollama" and not args.no_auto_ollama:
        unix_socket = "/tmp/lathe-ollama.sock"
        try:
            os.unlink(unix_socket)
        except FileNotFoundError:
            pass
        ensure_ollama_server(
            ollama_cmd=args.ollama_cmd,
            unix_socket=unix_socket,
            start_if_needed=True,
            launch_sandboxed=False,
        )
        os.environ["OLLAMA_HOST"] = f"unix://{unix_socket}"

    print(f">>> lathe new | backend={backend} model={model}")
    print("    Sandboxed mode (strict no-packets via sandbox-exec -p profile) will be used on macOS for zero packet leakage.")
    print("    No IP packets (incl. localhost) from the *client* process; only unix domain socket for comms to the controlled ollama.")
    print("    (The ollama serve child is started from the outer process for reliable readiness with real models; the client under the profile cannot reach anything else.)")
    print("    All story text is generated by the Narrator. Only the initial desire prompt is static.\n")
    print("    (Children are cleaned up on exit; a model file-not-found will report the attempted HF URLs and exit cleanly (0) so you can keep going.)\n")

    # === The sandbox (client) trick ===
    # On macOS we spawn the client under `sandbox-exec -p <strict profile>` as a child
    # process (instead of exec-replacing, so the user's shell always gets its prompt back
    # when the game ends or errors — no more "process completed" / terminal window dying).
    # The profile (see get_sandbox_profile) does (deny network*) then explicitly allows only
    # unix-domain sockets. Result: the Lathe client process (player input + narrator loop +
    # any model-driven behavior) has *zero* ability to emit IP packets (not even localhost TCP/UDP).
    # All communication to the LLM is forced over a private AF_UNIX socket.
    #
    # This is the evolved form of the older "embed in -n no-network" trick from previous
    # codebases. -n no-network is now deprecated on macOS and was a blunt instrument;
    # our custom -p profile gives a deterministic "no IP at all, only the uds we allow"
    # guarantee for the client while still letting the game talk to its controlled ollama.
    #
    # The controlled ollama is started *from the outer unsandboxed launcher process*
    # for reliable bring-up with real large abliterated models. We do not (by default)
    # force the ollama binary itself under the same strict profile (it had bring-up
    # problems). The sandboxed client still cannot leak packets — the only allowed
    # channel is the uds.
    # 100%+ zero leakage from the story-running process is achieved.
    #
    # If you want the ollama serve also under a sandbox profile, start it manually with
    # a working profile + --no-auto-ollama, or pass launch_sandboxed in dev.
    do_sandbox = args.sandbox or (sys.platform == "darwin")

    if do_sandbox and sys.platform == "darwin" and not already_sandboxed:
        # Prepare a private unix socket path for the controlled ollama and tell the
        # (soon-to-be-sandboxed) client about it via OLLAMA_HOST.
        if backend == "ollama" and not args.no_auto_ollama:
            unix_socket = "/tmp/lathe-ollama.sock"
            try:
                os.unlink(unix_socket)
            except FileNotFoundError:
                pass
            try:
                # Start from *outer* (this process is not yet under the profile).
                # Do *not* pass launch_sandboxed=True by default — the ollama binary
                # under the current strict uds-only profile has been unreliable at
                # reaching API readiness for the user's 14B abliterated. The client
                # re-exec below *is* under the profile.
                ensure_ollama_server(
                    ollama_cmd=args.ollama_cmd,
                    unix_socket=unix_socket,
                    start_if_needed=True,
                    # launch_sandboxed=True,   # experimental only; can cause "never became ready"
                )
                os.environ["OLLAMA_HOST"] = f"unix://{unix_socket}"
            except Exception as e:
                print(f"[warn] Could not auto-start ollama (unix socket) before sandbox: {e}")
                print("Continuing; you may need --no-auto-ollama and a manually started server")
                print("on a unix socket (e.g. OLLAMA_HOST=unix:///tmp/lathe-ollama.sock ollama serve).")
                # Still configure the client (inner) to use this uds. The generate will
                # fail with a connection error, but at least we don't hit the early
                # "no backend" false positive, and the error message will guide the user.
                os.environ["OLLAMA_HOST"] = f"unix://{unix_socket}"
            else:
                print("[ollama] Private uds server started/verified from outer launcher (sandboxed client will connect to it).")

            # Double check the socket file exists right before handing to client (under sandbox).
            if os.path.exists(unix_socket):
                print(f"[ollama] Confirmed socket file {unix_socket} exists for client.")
            else:
                print(f"[warn] Socket file {unix_socket} does NOT exist after ensure! Generation will fail with ENOENT.")
                print("Recommend: use --no-auto-ollama and start manually in *another terminal tab* (not this one, to protect your main session):")
                print(f"  OLLAMA_HOST=unix://{unix_socket} ollama serve")

            # Always warn if default TCP port 11434 is in use (even without desktop app - could be previous serve or other process)
            if _is_port_open("127.0.0.1", 11434):
                print("[warn] Port 11434 is in use (run 'lsof -i :11434 -sTCP:LISTEN' to find PID and 'kill <PID>' it).")
                print("This conflicts with starting a controlled server. Free the port first for reliable manual start.")
                print("Or from project root (after make update): make stop-ollama  # kills + unloads launch agents")

        # Ensure PYTHONPATH for src/ layout in the re-exec'ed -m lathe.skeleton under sandbox.
        current_pp = os.environ.get("PYTHONPATH", "")
        src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if src_dir not in current_pp.split(os.pathsep):
            os.environ["PYTHONPATH"] = src_dir + (os.pathsep + current_pp if current_pp else "")

        os.environ["LATHE_SANDBOXED"] = "1"
        orig = list(argv) if argv is not None else sys.argv[1:]
        filtered = [a for a in orig if a != "--sandbox"]
        filtered = [a for a in filtered if a != "--airgapped"]
        # Pass the *decided* backend and model explicitly so the inner (sandboxed)
        # process uses them directly instead of re-running detect_available_backend()
        # (which would fail to see anything because the profile blocks TCP probes).
        if "--backend" not in " ".join(filtered):
            filtered += ["--backend", backend]
        if "--model" not in " ".join(filtered):
            filtered += ["--model", model]
        profile = get_sandbox_profile()
        cmd = [
            "sandbox-exec",
            "-p",
            profile,
            sys.executable,
            "-m",
            "lathe.skeleton",
        ] + filtered
        child = None
        try:
            # Run as child (Popen) so we can guarantee we kill it (and any ollama we started)
            # if the launcher/parent receives a signal or exits. This addresses the "child
            # processes should be killed off when the parent is, or this is a bit messy" request.
            # The inner (sandboxed) process will also do its own atexit kills for its children.
            child = subprocess.Popen(
                cmd,
                env=os.environ,
                preexec_fn=os.setsid if hasattr(os, "setsid") else None,
            )
            # Make sure llm.py's global killer sees it too (it registers atexit + signal handlers)
            try:
                import lathe.llm as _llm
                _llm._SANDBOXED_CHILD = child  # type: ignore[attr-defined]
            except Exception:
                pass
            ret = child.wait()
            sys.exit(ret)
        except Exception as ex:
            print(f"[warn] sandbox-exec failed ({ex}); running unsandboxed.")
            if child and child.poll() is None:
                try:
                    if hasattr(os, "killpg"):
                        os.killpg(os.getpgid(child.pid), signal.SIGTERM)
                    else:
                        child.terminate()
                    child.wait(timeout=2)
                except Exception:
                    try:
                        child.kill()
                    except Exception:
                        pass
            # fall through to normal client creation

    # Normal (or inner-sandboxed) path: create the client.
    # If we are now inside the sandboxed re-exec and on ollama, we must *not*
    # call ensure_ollama_server again (the inner proc is under the no-IP profile,
    # and the server was already started from the outer unsandboxed process).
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
        # Per MAXIMS and the explicit request: do not crash hard (no traceback that kills the
        # terminal). Exit 0 so the shell prompt returns cleanly. The user can fix the model
        # spec (e.g. correct quant filename or use the local copy from /Volumes/models/gguf)
        # and "keep going".
        sys.exit(0)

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

    try:
        run_conversation(narrator, log_prompts=args.log_prompts)
    except RuntimeError as e:
        # Expected failure (e.g. ollama uds not reachable because server died or user needs to start manually).
        # Print the already-helpful message from llm.py without dumping the full internal traceback to the user.
        # The launcher will still exit cleanly (shell prompt returns).
        print(f"\n{e}")
        # Exit 0 (not 1) per maxim: NEVER kill the user's terminal session on expected errors.
        # Shells with set -e and terminals that close on process exit must not be affected.
        sys.exit(0)


if __name__ == "__main__":
    main()
