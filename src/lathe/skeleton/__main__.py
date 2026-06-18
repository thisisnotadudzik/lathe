"""skeleton.__main__ — the real implementation behind `lathe new`.

For direct execution from Python code (recommended for AI self-play, no executable):

    from lathe.skeleton import create_narrator, run_file_session
    n = create_narrator(model="ollama-tag-or-/path/to.gguf", debug=True)
    run_file_session(n, log_file="ai_plays/session.txt")

See create_narrator for real model server details. The file/in-port channel
(/tmp/lathe_in for moves, /tmp/lathe_view for output) lets you drive play
by reading generated text and writing the next action.

(The CLI below is for the `lathe` executable with full sandbox security.)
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
from .server import run_server, run_file_session


def create_narrator(
    model: str | None = None,
    proofreader_model: str | None = None,
    editor_model: str | None = None,
    storyteller_model: str | None = None,
    judge_model: str | None = None,
    debug: bool = False,
    log_prompts: bool = False,
    temperature: float | None = None,
    top_p: float | None = None,
    repeat_penalty: float | None = None,
    top_k: int | None = None,
    max_tokens: int = 260,
) -> Narrator:
    """Create a Narrator configured for direct Python execution (no CLI/executable needed).

    This is the straightforward API for playing the game by executing code.

    Supports real model servers (ollama tag or local GGUF path).

    Sub-agent models (for speed) default to sharing the main or proof client.

    Example (direct execution with real model):

        from lathe.skeleton import create_narrator, run_file_session
        narrator = create_narrator(
            model="/Volumes/models/gguf/L3-8B-Stheno-v3.2-Q6_K.gguf",  # or ollama tag
            debug=True,
            log_prompts=False,
        )
        run_file_session(
            narrator,
            move_path="/tmp/lathe_in",
            view_path="/tmp/lathe_view",
            log_file="ai_plays/my_session.txt",
        )

    Then the AI/player interacts via the files (cat the view, echo moves to in-port).
    Exactly like using the lathe executable, but from pure Python code.
    """
    # Simple backend choice for direct use (bypasses full CLI/sandbox detection)
    if model and model.endswith(".gguf"):
        backend = "llama-cpp"
        # Use the model's full training context (8192 for this Stheno) so we don't get the
        # "n_ctx_seq (4096) < n_ctx_train (8192)" warning and actually utilize the model.
        # Pass n_ctx and n_batch for better performance/compatibility with the GGUF.
        client = get_client(backend, model, n_ctx=8192, n_batch=512)
    else:
        backend = "ollama"
        client = get_client(backend, model)

    try:
        # The try is only needed for the non-gguf path in some error cases; gguf already created above.
        if not model or not model.endswith(".gguf"):
            client = get_client(backend, model)
    except RuntimeError as e:
        if "llama-cpp-python" in str(e):
            raise RuntimeError(
                f"{e}\n\n"
                "To use a local GGUF model directly (as in create_narrator for AI self-play):\n"
                "  cd /path/to/the-lathe-of-heaven-2/Lathe\n"
                "  python -m pip install -e '.[llama_cpp]'\n"
                "Or install just the dep: python -m pip install llama-cpp-python\n"
                "Then re-run your python -c with the create_narrator call (no PYTHONPATH needed after editable install).\n"
                "This will also fix the global 'lathe' command if using the same python/pip."
            ) from e
        raise

    proof_client = None
    if proofreader_model:
        pback = "llama-cpp" if proofreader_model.endswith(".gguf") else "ollama"
        proof_client = get_client(pback, proofreader_model)

    edit_client = None
    if editor_model:
        eback = "llama-cpp" if editor_model.endswith(".gguf") else "ollama"
        edit_client = get_client(eback, editor_model)
    elif proof_client:
        edit_client = proof_client

    storyteller_client = None
    if storyteller_model:
        sback = "llama-cpp" if storyteller_model.endswith(".gguf") else "ollama"
        storyteller_client = get_client(sback, storyteller_model)
    elif proof_client:
        storyteller_client = proof_client

    judge_client = None
    if judge_model:
        jback = "llama-cpp" if judge_model.endswith(".gguf") else "ollama"
        judge_client = get_client(jback, judge_model)
    elif proof_client:
        judge_client = proof_client
    elif storyteller_client:
        judge_client = storyteller_client

    params = GenerationParams(
        temperature=temperature if temperature is not None else 0.94,
        top_p=top_p if top_p is not None else 0.92,
        repeat_penalty=repeat_penalty if repeat_penalty is not None else 1.06,
        top_k=top_k if top_k is not None else 64,
        max_tokens=max_tokens,
    )

    return Narrator(
        client,
        proof_client=proof_client,
        edit_client=edit_client,
        storyteller_client=storyteller_client,
        judge_client=judge_client,
        params=params,
        debug=debug,
        log_prompts=log_prompts,
    )


def main(argv: list[str] | None = None) -> None:
    raw_argv = list(argv) if argv is not None else None
    is_server_mode = False
    if raw_argv and raw_argv[0] in ("server", "new"):
        if raw_argv[0] == "server":
            is_server_mode = True
        raw_argv = raw_argv[1:]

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
    parser.add_argument("--proofreader-model", default=None, help="Small/fast GGUF for Proofreader (e.g. IQ4_XS or Q2_K Stheno). Falls back to main if not provided.")
    parser.add_argument("--editor-model", default=None, help="Small/fast GGUF for Editor. Falls back to proofreader or main.")
    parser.add_argument("--storyteller-model", default=None, help="Small/fast model for the Storyteller (designs the 3-beat arc). Falls back to proofreader or main.")
    parser.add_argument("--judge-model", default=None, help="Small/fast model for the Judge (assesses player performance for the epilogue). Falls back to proofreader or main.")
    # For `lathe server` mode (TCP listener so external clients/scripts can connect and play turn-by-turn)
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind (server mode only).")
    parser.add_argument("--port", type=int, default=7777, help="Port to listen on (server mode only). Connect with `nc localhost 7777` etc.")
    # File-based autonomous player channel (for AI/background play without keeping a human or live socket in the I/O loop)
    parser.add_argument("--file", action="store_true", help="Run with file player channel (writes player view + debug to --file-out / reads moves from --file-in). Allows the AI player to cat the state whenever ready and drop moves later. See server.py run_file_session.")
    parser.add_argument("--file-in", default="/tmp/lathe_in", help="File/FIFO the autonomous player writes its in-game action (one line) to.")
    parser.add_argument("--file-out", default="/tmp/lathe_view", help="File the engine writes the current player-facing text/prompts (and debug) to for the AI to read at leisure.")
    parser.add_argument("--file-backstage", default=None, help="When using --file, write the 'extra' stuff ( [DEBUG] blocks, Storyteller/Proofreader/Editor/Judge editing details, full plans/prompts) to this separate file so you can tail the mechanics/editing while keeping --file-out as the clean story view.")
    parser.add_argument("--mock", action="store_true", help="Use MockClient (no real model load) for self-play, testing the file channel, 3-beat loop, editing, entities, judge/epilogue with the AI driving moves via files. Ideal for AI to play itself in any env.")
    parser.add_argument("--log-file", default=None, help="Append only the clean non-debug story output (narration, beat text, epilogue, input prompts, Game Over) to this file. All [DEBUG] and agent prompts stay on the console (only if --debug). Use this to keep a directory of clean play transcripts for AI self-play sessions.")

    args = parser.parse_args(raw_argv)

    # Allow `... --file-backstage /tmp/lathe_backstage` (even without explicit --file) to enable the
    # file two-stream workflow for `lathe new --file-backstage ...` etc.
    if getattr(args, "file_backstage", None):
        setattr(args, "file", True)

    # Debug logging (all the [DEBUG ...] agent activity, full prompts, entity dumps, etc.) is off by default.
    # Non-story/debug output only appears when --debug is passed. Use --log-file for a clean transcript of the actual story.
    debug_enabled = getattr(args, 'debug', False)

    # --mock support for AI self-play / file-driven testing without any model or ollama.
    # Lets the AI drive the exact 3-beat + editing + judge + epilogue + entity flow using files,
    # choosing real reactive actions after inspecting the full debug in the view/log.
    if getattr(args, "mock", False):
        from ..llm import MockClient
        client = MockClient("ai-self-play")
        proof_client = MockClient("ai-proof")
        edit_client = proof_client
        storyteller_client = MockClient("ai-story")
        judge_client = MockClient("ai-judge")
        # Skip all backend, sandbox, ensure, etc. for self-play.
        print(">>> lathe (MOCK mode for AI self-play via --file)")
        print("    Using MockClient so no real model/ollama needed. Full 3-beat + editing + entities + judge/epilogue exercised.")
        print("    File channel lets the AI read state (including all [DEBUG]) any time and write moves when ready.")
        print("    Usage: python -m lathe.skeleton server --file --mock --debug   (or without 'server')")
        print("    AI drives: read /tmp/lathe_view (accumulates story+debug) or /tmp/lathe_game.log , then echo 'action' > /tmp/lathe_in")
        # Define _p early for mock (uses the module-level GenerationParams import to avoid shadowing)
        def _p(temp=0.94, max_tokens=260, rp=1.06, tk=64, tp=0.92):
            return GenerationParams(
                temperature=args.temperature if args.temperature is not None else temp,
                top_p=args.top_p if args.top_p is not None else tp,
                repeat_penalty=args.repeat_penalty if args.repeat_penalty is not None else rp,
                top_k=args.top_k if args.top_k is not None else tk,
                max_tokens=max_tokens,
            )
        narrator_params = _p()
        narrator = Narrator(
            client,
            proof_client=proof_client,
            edit_client=edit_client,
            storyteller_client=storyteller_client,
            judge_client=judge_client,
            params=narrator_params,
            debug=debug_enabled
        )
        logf = getattr(args, "log_file", None)
        if getattr(args, "file", False):
            run_file_session(
                narrator,
                move_path=getattr(args, "file_in", "/tmp/lathe_in"),
                view_path=getattr(args, "file_out", "/tmp/lathe_view"),
                log_prompts=args.log_prompts,
                log_file=logf,
                backstage_path=getattr(args, "file_backstage", None),
            )
            return
        elif is_server_mode:
            run_server(
                narrator,
                host=getattr(args, "host", "0.0.0.0"),
                port=getattr(args, "port", 7777),
                log_prompts=args.log_prompts,
                log_file=logf,
            )
            return
        else:
            # direct (non-file) mock run
            run_conversation(narrator, log_prompts=args.log_prompts, log_file=logf)
            return

    else:
        enable_network_bubble()  # app-level bubble...  (only for real backends)

    # Default: L3-8B-Stheno-v3.2-Q6_K.gguf (local GGUF via llama-cpp) if the file exists on /Volumes/models/gguf.
    # Arena testing showed it as the clear winner: jumps right into action with excellent quality; Q6 not much slower than Q4_K_M.
    # Falls back to strong abliterated Ollama or MLX if no local GGUF. Sweet spot ~7-14B class for quality/speed on consumer Macs.
    # Recommended alternatives (SuperGrok Heavy suggestions + tested RP/creative abliterated/uncensored):
    #   huihui_ai/Qwen3.6-abliterated:35b   (Huihui-Qwen3.6-35B-A3B-abliterated, large high-quality)
    #   vanilj/midnight-miqu-70b-v1.5       (Midnight-Miqu/Rose, strong storytelling)
    #   fluffy/magnum-v4-27b                (Magnum-v4, reliable for narrative)
    #   fluffy/l3-8b-stheno-v3.2            (Stheno v3.2, excellent RP/narrative) -- Q6_K.gguf preferred
    #   moophlo/MistralRP-Noromaid-uncensored-Mistral-7B-GGUF (Noromaid variants, uncensored RP)
    #   dfebrero/DavidAU-Llama-3.2-8X3B-MOE-Dark-Champion-Instruct-uncensored-abliterated-18.4B (DavidAU Dark MOE uncensored)
    # Use --model /path/to/foo.gguf or `ollama pull <tag>`. Local GGUF default if present.
    DEFAULT_OLLAMA = "richardyoung/qwen3-14b-abliterated:latest"
    DEFAULT_MLX = "mlx-community/Llama-3.2-3B-Instruct-4bit"
    DEFAULT_GGUF = "/Volumes/models/gguf/L3-8B-Stheno-v3.2-Q6_K.gguf"  # User's preferred default (excellent action, quality/speed balance; Q6 not much slower than Q4)

    already_sandboxed = os.environ.get("LATHE_SANDBOXED") == "1"

    # Decide backend + model.
    # IMPORTANT: inside the sandbox re-exec (already_sandboxed), we must NOT call
    # detect_available_backend(). The strict no-TCP profile blocks the localhost
    # probes, so detect would return "none" even if a perfectly good ollama is
    # available on the private uds we configured from the outer process.
    # The outer process (unsandboxed) does the detection + ensure, then passes
    # explicit --backend/--model on the re-exec argv so the inner uses them.
    model = args.model
    # Prefer the strong local GGUF default (Stheno Q6) if no --model given and the file exists.
    # This makes the best arena-tested model the out-of-box experience for GGUF users.
    if not model and os.path.exists(DEFAULT_GGUF):
        model = DEFAULT_GGUF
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
    print("    3-beat milestone: Storyteller plans the arc, you take 3 actions, Judge assesses your play, Narrator delivers a conclusive epilogue + Game Over.\n")
    print("    (Children are cleaned up on exit; a model file-not-found will report the attempted HF URLs and exit cleanly (0) so you can keep going.)\n")

    # Load optional smaller/faster models for the Editing phase (Proofreader + Editor) and the new milestone agents (Storyteller + Judge).
    # Use --proofreader-model / --editor-model / --storyteller-model / --judge-model (e.g. the IQ4_XS / Q2_K / IQ2_M Stheno variants).
    # Falls back to main model if not given. Different (small) models per agent keep the critics, planner, and judge fast while main generation stays high quality.
    proof_client = None
    edit_client = None
    storyteller_client = None
    judge_client = None

    pr_model = getattr(args, "proofreader_model", None)
    ed_model = getattr(args, "editor_model", None)
    st_model = getattr(args, "storyteller_model", None)
    ju_model = getattr(args, "judge_model", None)

    if pr_model and os.path.exists(pr_model):
        print(f"    Proofreader using fast model: {os.path.basename(pr_model)}")
        proof_client = get_client("llama-cpp", pr_model)
    if ed_model and os.path.exists(ed_model):
        print(f"    Editor using fast model: {os.path.basename(ed_model)}")
        edit_client = get_client("llama-cpp", ed_model)
    elif proof_client:
        edit_client = proof_client

    if st_model and os.path.exists(st_model):
        print(f"    Storyteller using fast model: {os.path.basename(st_model)}")
        storyteller_client = get_client("llama-cpp", st_model)
    elif proof_client:
        storyteller_client = proof_client

    if ju_model and os.path.exists(ju_model):
        print(f"    Judge using fast model: {os.path.basename(ju_model)}")
        judge_client = get_client("llama-cpp", ju_model)
    elif proof_client:
        judge_client = proof_client
    elif storyteller_client:
        judge_client = storyteller_client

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
    narrator = Narrator(
        client,
        proof_client=proof_client,
        edit_client=edit_client,
        storyteller_client=storyteller_client,
        judge_client=judge_client,
        params=narrator_params,
        debug=debug_enabled
    )
    if args.debug or os.environ.get("LATHE_DEBUG"):
        print(f"params: temp={narrator_params.temperature} rp={narrator_params.repeat_penalty} top_p={narrator_params.top_p} top_k={narrator_params.top_k}")

    if is_server_mode:
        if getattr(args, "file", False):
            run_file_session(
                narrator,
                move_path=getattr(args, "file_in", "/tmp/lathe_in"),
                view_path=getattr(args, "file_out", "/tmp/lathe_view"),
                log_prompts=args.log_prompts,
                log_file=getattr(args, "log_file", None),
                backstage_path=getattr(args, "file_backstage", None),
            )
            return
        run_server(
            narrator,
            host=getattr(args, "host", "0.0.0.0"),
            port=getattr(args, "port", 7777),
            log_prompts=args.log_prompts,
            log_file=getattr(args, "log_file", None),
        )
        return

    if getattr(args, "file", False):
        run_file_session(
            narrator,
            move_path=getattr(args, "file_in", "/tmp/lathe_in"),
            view_path=getattr(args, "file_out", "/tmp/lathe_view"),
            log_prompts=args.log_prompts,
            log_file=getattr(args, "log_file", None),
            backstage_path=getattr(args, "file_backstage", None),
        )
        return

    try:
        run_conversation(narrator, log_prompts=args.log_prompts, log_file=getattr(args, "log_file", None))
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
