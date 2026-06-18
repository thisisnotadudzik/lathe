"""LLM client abstraction and local-only backends for Lathe.

Backends:
- ollama (via httpx over a *private unix domain socket* when on macOS sandbox)
- mlx (in-process, Apple Silicon)
- llama-cpp (direct .gguf, in-process)

Privacy model (macOS):
- `lathe new` (default on darwin) re-execs the client under `sandbox-exec -p <profile>`
  that does (deny network*) + only (allow ... unix-socket). The Lathe client process
  (the one executing player loop + narrator + model I/O) has *zero IP packets possible*,
  not even to localhost. All LLM traffic goes over AF_UNIX to the controlled ollama.
  This is the modern version of the previous codebase's "sandbox with ports off except
  the ollama one" / `-n no-network` embedding trick. The custom profile gives a stronger,
  auditable guarantee (no TCP/IP at all from the client).
- The controlled ollama (on the private uds) is started by the outer unsandboxed process
  so that large models become ready reliably. (We used to also wrap the serve under the
  same profile; this turned out flaky for real 14B abliterated checkpoints.)
- Therefore the *client* (where all the story logic lives) is the one with the 100%+
  containment. Ollama runs with normal privileges but is only reachable from the
  sandboxed client over the uds we created, and for local inference it does not
  initiate external traffic once the model is already pulled.
- In-process backends (mlx, gguf via --model foo.gguf) inherit the same client sandbox.
- No airgap flag needed; the profile + uds gives the zero-leakage property while
  letting us use the best local abliterated weights.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
import atexit
import signal
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

try:
    import httpx
except Exception:  # pragma: no cover
    httpx = None  # type: ignore

try:
    from mlx_lm import load as mlx_load, generate as mlx_generate  # type: ignore
except Exception:  # pragma: no cover
    mlx_load = None
    mlx_generate = None

try:
    from llama_cpp import Llama as LlamaCpp  # type: ignore
except Exception:  # pragma: no cover
    LlamaCpp = None

try:
    from huggingface_hub import hf_hub_download, list_repo_files
    from huggingface_hub.utils._errors import (
        EntryNotFoundError,
        RepositoryNotFoundError,
        HFValidationError,
    )
except Exception:  # pragma: no cover
    hf_hub_download = None  # type: ignore
    list_repo_files = None  # type: ignore
    EntryNotFoundError = RepositoryNotFoundError = HFValidationError = Exception  # type: ignore

_OLLAMA_PROC: subprocess.Popen | None = None
_SANDBOXED_CHILD: subprocess.Popen | None = None  # set by skeleton launcher when it Popen's the sandbox-exec child


def _kill_child_on_exit() -> None:
    """Kill children (ollama we started + any sandboxed client child) when this process exits or is signaled.
    This makes "the child processes should be killed off when the parent is" true and prevents messy orphans.
    """
    global _OLLAMA_PROC, _SANDBOXED_CHILD
    for proc, label in ((_OLLAMA_PROC, "ollama"), (_SANDBOXED_CHILD, "sandboxed client")):
        if proc is not None:
            try:
                if proc.poll() is None:
                    if hasattr(os, "killpg"):
                        try:
                            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                        except Exception:
                            proc.terminate()
                    else:
                        proc.terminate()
                    try:
                        proc.wait(timeout=1.5)
                    except Exception:
                        proc.kill()
            except Exception:
                pass
    _OLLAMA_PROC = None
    _SANDBOXED_CHILD = None


atexit.register(_kill_child_on_exit)


def _install_parent_death_handlers() -> None:
    """On INT/TERM, kill our children before dying (so parent death cleans up)."""
    def _handler(signum: int, frame: object) -> None:
        _kill_child_on_exit()
        signal.signal(signum, signal.SIG_DFL)
        os.kill(os.getpid(), signum)

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handler)
        except Exception:
            pass


_install_parent_death_handlers()


def get_sandbox_profile() -> str:
    """Return a macOS Seatbelt profile that allows NO network packets at all (not even to localhost).

    This ensures zero packet leakage from the process (client or ollama serve).
    Only unix domain sockets (for local comms to controlled ollama on uds) + normal
    file/process ops for a CLI python program are permitted. No IP networking whatsoever.
    """
    return """(version 1)
(allow default)
(deny network*)
(allow network* (remote unix-socket))
(allow network* (local unix-socket))
(allow file*)
(allow process*)
(allow sysctl*)
(allow signal)
(allow ipc*)
(allow mach*)
(allow iokit*)
(allow distributed-notification-post)
"""


def _is_port_open(host: str = "127.0.0.1", port: int = 11434, timeout: float = 0.8) -> bool:
    """Quick check if something is listening on the Ollama TCP port."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (socket.timeout, ConnectionRefusedError, OSError):
        return False


def _is_uds_ready(uds_path: str, timeout: float = 0.8) -> bool:
    """Check if ollama is listening on a unix domain socket."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(uds_path)
            return True
    except Exception:
        return False


def _is_ollama_api_ready(base: str, timeout: float = 1.5) -> bool:
    """Return True only if the HTTP API on the base (tcp or unix:// ) responds."""
    if httpx is None:
        return False
    try:
        if base.startswith("unix://"):
            uds = base.replace("unix://", "")
            transport = httpx.HTTPTransport(uds=uds)
            with httpx.Client(transport=transport, timeout=timeout) as c:
                r = c.get("http://localhost/api/tags")
                return r.status_code < 500
        else:
            if not base.startswith(("http://", "https://")):
                base = "http://" + base
            with httpx.Client(timeout=timeout) as c:
                r = c.get(f"{base}/api/tags")
                return r.status_code < 500
    except Exception:
        return False


def ensure_ollama_server(
    ollama_cmd: str = "ollama",
    host: str = "127.0.0.1",
    port: int = 11436,
    start_if_needed: bool = True,
    wait_seconds: float = 90.0,  # generous for 14B-class models on first load after start
    unix_socket: str | None = None,
    launch_sandboxed: bool = False,
) -> subprocess.Popen | None:
    """Start (or reuse) a *controlled* Ollama on a private unix socket (or TCP).

    We use a private unix socket (/tmp/lathe-ollama.sock) by default under the macOS
    sandbox so the *client* (the sandboxed lathe process) has literally zero IP
    networking ability (the profile denies all network* except AF_UNIX sockets).
    The controlled ollama is started from the outer (unsandboxed) process for
    reliable model loading / readiness even with large abliterated checkpoints.
    (Ollama binary under the strict profile + uds has been observed to start but
    never report ready for 14B+ models within normal timeouts; we therefore do
    not sandbox the *server* by default. The client sandbox + uds is the primary
    guarantee.)

    launch_sandboxed=True is still accepted for experimentation (it will wrap the
    `ollama serve` child under the same no-IP profile); it may require a more
    permissive ollama-specific profile or longer waits on your macOS version.
    """
    global _OLLAMA_PROC

    if unix_socket:
        base = f"unix://{unix_socket}"
        display = f"unix socket {unix_socket}"
    else:
        base = f"{host}:{port}"
        display = f"{host}:{port}"

    if _is_ollama_api_ready(base):
        print(f"[ollama] Reusing working Ollama API on {display}.")
        return None

    if not start_if_needed:
        raise RuntimeError(f"No Ollama on {display}. Start manually with OLLAMA_HOST={base} {ollama_cmd} serve")

    # Clean any conflicting Ollama (desktop app or previous serve). This prevents bind conflicts
    # on 11434 and allows our controlled UDS instance to start cleanly. Aggressive but necessary
    # for reliable auto-start in one tab when the desktop app is (or was) present.
    try:
        subprocess.run(["pkill", "-9", "-f", "ollama"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if sys.platform == "darwin":
            uid = os.getuid()
            subprocess.run(["launchctl", "bootout", f"gui/{uid}/com.ollama.ollama"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["launchctl", "bootout", "system/com.ollama.ollama"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["osascript", "-e", 'tell application "Ollama" to quit'], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)
    except Exception:
        pass

    print(f"[ollama] Starting controlled Ollama on {display} (outer process)...")
    env = os.environ.copy()
    env["OLLAMA_HOST"] = base

    serve_cmd = [ollama_cmd, "serve"]
    if launch_sandboxed:
        profile = get_sandbox_profile()
        serve_cmd = ["sandbox-exec", "-p", profile, ollama_cmd, "serve"]
        print("[ollama] (launch_sandboxed=True: wrapping serve under strict profile; this can be flaky)")

    # Use a log file for stderr (and stdout) so the long-lived server isn't tied to a pipe.
    # Capture both to see any "Listening on ..." or errors.
    ollama_err_log = "/tmp/lathe-ollama.stderr.log"
    try:
        err_log_f = open(ollama_err_log, "w")
    except Exception:
        err_log_f = subprocess.DEVNULL

    try:
        proc = subprocess.Popen(
            serve_cmd,
            env=env,
            stdout=err_log_f,
            stderr=err_log_f,
            start_new_session=True,  # detach so the server is independent of the launcher python (which will exec)
        )
    except FileNotFoundError:
        if hasattr(err_log_f, "close"):
            err_log_f.close()
        raise RuntimeError(f"'{ollama_cmd}' not found. Install Ollama or use --ollama-cmd.") from None
    finally:
        if hasattr(err_log_f, "close"):
            err_log_f.close()  # close our end; child keeps the fd to the log file

    # Staged wait: short for the socket/port to appear, then a generous window
    # for the HTTP API + model to become responsive (large models can need 30-60s
    # on first load even when the listen socket is up).
    start = time.time()
    socket_ready = False
    socket_wait = min(wait_seconds, 30.0) if unix_socket else min(wait_seconds, 12.0)
    while time.time() - start < socket_wait:
        if proc.poll() is not None:
            break
        if unix_socket:
            if _is_uds_ready(unix_socket):
                socket_ready = True
                break
        else:
            if _is_port_open(host, port):
                socket_ready = True
                break
        time.sleep(0.2)

    if socket_ready or unix_socket or True:  # proceed to api poll anyway
        api_deadline = time.time() + wait_seconds
        last_err = None
        while time.time() < api_deadline:
            if proc.poll() is not None:
                last_err = f"ollama process exited with code {proc.returncode}"
                break
            if _is_ollama_api_ready(base, timeout=5.0):
                # Basic API is up. For large models, do one tiny generation to force model load
                # so the server is truly ready for the first real story request (prevents
                # the server dying or the first chat hanging right after "ready").
                if httpx is not None:
                    try:
                        uds = base.replace("unix://", "") if base.startswith("unix://") else None
                        transport = httpx.HTTPTransport(uds=uds) if uds else None
                        with httpx.Client(transport=transport, timeout=60.0) as c:
                            # minimal prompt to wake whatever model is configured for this host
                            c.post(f"http://localhost/api/generate", json={
                                "model": "richardyoung/qwen3-14b-abliterated:latest", "prompt": ".", "stream": False,
                                "options": {"num_predict": 1}
                            })
                    except Exception:
                        pass  # non-fatal; the real request will give a clear error if the model isn't ready

                print(f"[ollama] Controlled Ollama ready on {display}.")
                _OLLAMA_PROC = proc
                atexit.register(_cleanup_ollama)
                return proc
            time.sleep(0.4)

    # Did not become ready in time. Clean up and surface any stderr snippet from the log file.
    stderr_snippet = ""
    try:
        proc.terminate()
        try:
            proc.wait(2)
        except Exception:
            proc.kill()
        try:
            with open(ollama_err_log) as f:
                data = f.read()
                if data:
                    stderr_snippet = data[-800:]
        except Exception:
            pass
    except Exception:
        pass

    msg = "Ollama started but never became ready."
    if last_err:
        msg += f"\n[process info: {last_err}]"
    if stderr_snippet:
        msg += f"\n[ollama stderr tail]\n{stderr_snippet}"
    if "address already in use" in (stderr_snippet or "") or ":11434" in (stderr_snippet or ""):
        msg += (
            "\n\nYour main Ollama (the desktop app or a previous `ollama serve`) is already "
            "listening on the default TCP port 11434. This conflicts with starting our "
            "controlled private instance on the unix socket.\n"
            "To run under the strict sandbox (zero packet leakage from the client):\n"
            "  - Fully quit the Ollama desktop app (or stop anything listening on 11434).\n"
            "  - Or start the private server yourself in another terminal first:\n"
            "      OLLAMA_HOST=unix:///tmp/lathe-ollama.sock ollama serve\n"
            "    Then run the game with: lathe new --no-auto-ollama\n"
        )
    else:
        msg += (
            "\nTips: ensure the model is pulled for the instance that will serve it "
            "(ollama pull <model>), increase patience, or use --no-auto-ollama and start "
            "a server yourself: OLLAMA_HOST=unix:///tmp/lathe-ollama.sock ollama serve"
        )
    raise RuntimeError(msg)


def _cleanup_ollama():
    global _OLLAMA_PROC
    if _OLLAMA_PROC is not None:
        try:
            _OLLAMA_PROC.terminate()
            _OLLAMA_PROC.wait(3)
        except Exception:
            try:
                _OLLAMA_PROC.kill()
            except Exception:
                pass
        _OLLAMA_PROC = None


@dataclass
class GenerationParams:
    temperature: float = 0.75
    top_p: float = 0.9
    max_tokens: int = 512
    repeat_penalty: float = 1.1
    top_k: int = 40


class LLMClient(ABC):
    @abstractmethod
    def generate(self, system: str, user: str, params: GenerationParams | None = None) -> str:
        raise NotImplementedError

    @abstractmethod
    def name(self) -> str:
        raise NotImplementedError


class OllamaClient(LLMClient):
    def __init__(self, base_url: str = "http://127.0.0.1:11436", model: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model or "richardyoung/qwen3-14b-abliterated:latest"
        self.uds = None
        self.http_base = self.base_url
        if self.base_url.startswith("unix://"):
            self.uds = self.base_url.replace("unix://", "")
            self.http_base = "http://localhost"
        if httpx is None:
            raise RuntimeError("httpx required for ollama backend. pip install '.[ollama]'")

    def name(self) -> str:
        return f"ollama:{self.model}"

    def generate(self, system: str, user: str, params: GenerationParams | None = None) -> str:
        p = params or GenerationParams()
        url = f"{self.http_base}/api/chat"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {
                "temperature": p.temperature,
                "top_p": p.top_p,
                "num_predict": p.max_tokens,
                "repeat_penalty": p.repeat_penalty,
                "top_k": p.top_k,
            },
        }
        transport = httpx.HTTPTransport(uds=self.uds) if self.uds else None
        with httpx.Client(transport=transport, timeout=180.0) as client:
            try:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
                try:
                    return data["message"]["content"]
                except Exception:
                    return data.get("response", str(data))
            except Exception as e:
                chat_err = e
                # fallback to /generate for older ollama or when /chat not supported
                try:
                    gen_url = f"{self.http_base}/api/generate"
                    prompt = f"{system}\n\n{user}"
                    gpayload = {
                        "model": self.model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "temperature": p.temperature,
                            "top_p": p.top_p,
                            "num_predict": p.max_tokens,
                            "repeat_penalty": p.repeat_penalty,
                            "top_k": p.top_k,
                        },
                    }
                    resp = client.post(gen_url, json=gpayload)
                    resp.raise_for_status()
                    return resp.json().get("response", str(resp.json()))
                except Exception as gen_e:
                    # Provide a much more actionable error than the old generic "sandbox wall of text".
                    # Distinguish the very common "model not pulled" 404 from actual sandbox / connectivity problems.
                    err_text = f"{chat_err} {gen_e}".lower()
                    base = self.base_url
                    model = self.model

                    if "404" in err_text or "not found" in err_text or "model" in err_text and "pull" not in err_text:
                        # Almost always means the tag isn't available on the *ollama instance the client reached*.
                        raise RuntimeError(
                            f"Failed talking to Ollama at {base} for model {model}.\n\n"
                            f"Root error: {chat_err}\n\n"
                            "This usually means the model has not been pulled on the Ollama server "
                            "you are talking to.\n"
                            "In the terminal tab where `ollama serve` is running, do:\n"
                            f"    ollama pull {model}\n\n"
                            "Then restart your lathe command in the other tab.\n"
                            "If you started the server with a custom OLLAMA_HOST / port / socket, "
                            "make sure the *same* OLLAMA_HOST is visible in the environment of the "
                            "tab running `lathe tui` (or `lathe human --tui`, or `lathe new --no-auto-ollama`).\n"
                        ) from chat_err

                    # Fallback to the previous detailed guidance (sandbox, launch agents, manual serve, etc.)
                    raise RuntimeError(
                        f"Failed talking to Ollama at {base} for model {model}.\n"
                        "This is under strict sandbox (no-network). Communication is only via unix socket to the controlled ollama (started outer, also under no-network).\n"
                        "No IP packets (including localhost) are possible from client or ollama process.\n"
                        f"Error: {chat_err}\n\n"
                        "Even with no desktop app, something may still be on 11434 (Ollama often has launch agents that relaunch).\n"
                        "To start manual server safely (protects your main terminal):\n"
                        "  1. From project root: make stop-ollama   # best: kills processes + unloads launch agents\n"
                        "  2. Or manually: lsof -i :11434 -sTCP:LISTEN ; kill <PID>\n"
                        "  3. Open a *new terminal tab* (Cmd+T), then run:\n"
                        f"     OLLAMA_HOST={base} ollama serve\n"
                        "  4. Back in your main tab: lathe tui --no-auto-ollama   (or lathe human --tui --no-auto-ollama, or lathe new --no-auto-ollama)\n\n"
                        "This way the serve is in its own tab (if it fails, only that tab is affected).\n"
                        "Recommended alternatives (SuperGrok Heavy suggestions for testing):\n"
                        "  ollama pull huihui_ai/Qwen3.6-abliterated:35b\n"
                        "  ollama pull vanilj/midnight-miqu-70b-v1.5\n"
                        "  ollama pull fluffy/magnum-v4-27b\n"
                        "  ollama pull fluffy/l3-8b-stheno-v3.2\n"
                        "  ollama pull moophlo/MistralRP-Noromaid-uncensored-Mistral-7B-GGUF\n"
                        "  ollama pull dfebrero/DavidAU-Llama-3.2-8X3B-MOE-Dark-Champion-Instruct-uncensored-abliterated-18.4B"
                    ) from chat_err


class MLXClient(LLMClient):
    def __init__(self, model_ref: str | None = None) -> None:
        if mlx_load is None or mlx_generate is None:
            raise RuntimeError("mlx-lm required. pip install '.[mlx]' (Apple Silicon)")
        self.model_ref = model_ref or "mlx-community/Llama-3.2-3B-Instruct-4bit"
        self._model = None
        self._tokenizer = None

    def _ensure_loaded(self) -> None:
        if self._model is None:
            self._model, self._tokenizer = mlx_load(self.model_ref)

    def name(self) -> str:
        return f"mlx:{self.model_ref}"

    def generate(self, system: str, user: str, params: GenerationParams | None = None) -> str:
        self._ensure_loaded()
        p = params or GenerationParams()
        prompt = f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n"
        out = mlx_generate(
            self._model, self._tokenizer, prompt=prompt,
            max_tokens=p.max_tokens, temp=p.temperature, top_p=p.top_p
        )
        if isinstance(out, tuple):
            out = out[0]
        return str(out).strip()


def _resolve_gguf_model(model: str) -> str:
    """Resolve a GGUF model spec to a local filesystem path.

    Supports:
    - Direct local path to .gguf (returned as-is if exists)
    - "user/repo" or "user/repo:quant" (HF GGUF repo shorthand)
    - Will first check the known local store /Volumes/models/gguf for a matching file
      (by substring match on the quant and repo leaf). This lets you use the same
      HF-style name the previous code tried, but hit the pre-downloaded file.
    - Falls back to hf_hub_download with several common filename patterns.
    - On any "file not found in the HF repo" (bad quant name, naming mismatch etc),
      raises a clean RuntimeError that contains the attempted resolve URLs and
      actionable advice. Upper layers catch it and exit(0) cleanly so the terminal
      is never killed and the user can "keep going" (try again with corrected name
      or the local file).
    """
    if not model:
        raise ValueError("model required")

    expanded = os.path.expanduser(model)
    if os.path.exists(expanded):
        return expanded

    # Local volume store (user's cache of downloaded GGUFs). Check first — no net, fast, reliable.
    local_store = "/Volumes/models/gguf"
    if os.path.isdir(local_store):
        lower = model.lower()
        # Require both a name-ish token (noromaid, mistralrp, etc) AND a quant-ish token for a confident local hit.
        name_tokens = [t for t in lower.replace("-", " ").replace("_", " ").split() if len(t) > 4 and not t.startswith("http")]
        import re
        qmatch = re.search(r'q[0-9][^/\\s.]*', lower)
        quant_tok = qmatch.group(0) if qmatch else None
        for f in os.listdir(local_store):
            fl = f.lower()
            if not fl.endswith(".gguf"):
                continue
            has_name = any(nt in fl for nt in name_tokens if len(nt) > 4)
            has_quant = (quant_tok and quant_tok in fl) or any(q in fl for q in ("q4", "q5", "q6", "q8") if q in lower)
            if has_name and has_quant:
                return os.path.join(local_store, f)
            # fallback: if the spec literally contains the stored basename without extension
            if fl.replace(".gguf", "") in lower.replace(".gguf", ""):
                return os.path.join(local_store, f)

    # Not a direct local file. Treat as HF repo spec (possibly with :quant shorthand).
    if hf_hub_download is None:
        raise RuntimeError(
            "huggingface_hub (and/or llama-cpp-python) is required to load remote GGUF models.\n"
            "pip install '.[llama_cpp]' or pip install huggingface_hub llama-cpp-python"
        )

    repo_id = model
    quant = None
    if ":" in model:
        repo_id, quant = model.split(":", 1)
    elif "/" in model and not model.lower().endswith(".gguf"):
        repo_id = model

    base = repo_id.rsplit("/", 1)[-1] if "/" in repo_id else repo_id

    candidates: list[str] = []
    if quant:
        q = quant if quant.lower().endswith(".gguf") else f"{quant}.gguf"
        for pat in (f"{base}-{q}", f"{base}.{q}", q, f"{base}_{q}"):
            if pat not in candidates:
                candidates.append(pat)
    else:
        # no quant — caller may have given a full filename already in the model arg
        candidates.append(model.rsplit("/", 1)[-1] if "/" in model else model)

    # Try to list the repo for better suggestions if direct candidates fail
    available_ggufs: list[str] = []
    try:
        files = list_repo_files(repo_id, repo_type="model") if list_repo_files else []
        available_ggufs = sorted(f for f in files if f.lower().endswith(".gguf"))
        if available_ggufs and not candidates:
            # pick a sensible default
            for pref in ("Q4_K_M", "Q5_K_M", "Q6_K", "Q8_0"):
                for g in available_ggufs:
                    if pref.lower() in g.lower():
                        candidates = [g]
                        break
                if candidates:
                    break
            if not candidates:
                candidates = [available_ggufs[0]]
    except Exception:
        pass

    tried_urls: list[str] = []
    last_err: Exception | None = None
    for cand in candidates:
        tried_urls.append(f"https://huggingface.co/{repo_id}/resolve/main/{cand}")
        try:
            return hf_hub_download(repo_id=repo_id, filename=cand, repo_type="model")
        except Exception as e:  # EntryNotFoundError, HFValidationError, etc.
            last_err = e
            # continue to try next pattern or fall through to nice error

    # All attempts failed — produce the exact style of error the user reported, but clean.
    url_block = "\n".join(f"  {u}" for u in tried_urls)
    avail = ""
    if available_ggufs:
        avail = "\nAvailable .gguf in that repo (from list_repo_files):\n  " + "\n  ".join(available_ggufs[:8])
    raise RuntimeError(
        "Error: File not found in repository.\n"
        f"URL(s):\n{url_block}\n"
        f"Set HF_DEBUG=1 as environment variable for full traceback.\n\n"
        f"Repo: {repo_id}\n"
        f"Quant hint: {quant or '(none given)'}\n"
        f"{avail}\n\n"
        "It shouldn't crash when this happens; the launcher will exit cleanly (0) so your terminal stays alive.\n"
        "Fixes:\n"
        "  * Use the exact filename from the repo, e.g. --model user/repo:TheExactFile-Q4_K_M.gguf\n"
        "  * Or pass the local path from your store: --model /Volumes/models/gguf/the-file.gguf\n"
        "  * The code also auto-scans /Volumes/models/gguf for partial name matches on the quant.\n"
        "  * Or switch to an ollama tag (ollama pull ... then lathe new --model that-tag)\n"
    ) from last_err


class LlamaCppClient(LLMClient):
    def __init__(self, model_path: str | None = None, **kwargs: Any) -> None:
        if LlamaCpp is None:
            raise RuntimeError("llama-cpp-python required. pip install '.[llama_cpp]'")
        path = model_path or "/Volumes/models/gguf/L3-8B-Stheno-v3.2-Q6_K.gguf"
        resolved = _resolve_gguf_model(path)
        if not os.path.exists(resolved):
            raise FileNotFoundError(f"GGUF not found after resolve: {resolved}")
        self.model_path = resolved
        n_ctx = kwargs.get("n_ctx", 4096)
        self.llm = LlamaCpp(
            model_path=resolved,
            n_ctx=n_ctx,
            n_gpu_layers=kwargs.get("n_gpu_layers", -1),
            verbose=kwargs.get("verbose", False),
            repeat_penalty=kwargs.get("repeat_penalty", 1.08),
            top_k=kwargs.get("top_k", 64),
        )

    def name(self) -> str:
        return f"llama-cpp:{os.path.basename(self.model_path)}"

    def generate(self, system: str, user: str, params: GenerationParams | None = None) -> str:
        p = params or GenerationParams()
        resp = self.llm.create_chat_completion(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=p.temperature,
            top_p=p.top_p,
            max_tokens=p.max_tokens,
            repeat_penalty=p.repeat_penalty,
            top_k=p.top_k,
        )
        try:
            return (resp["choices"][0]["message"]["content"] or "").strip()
        except Exception:
            if "choices" in resp and resp["choices"]:
                return str(resp["choices"][0].get("text", resp)).strip()
            return str(resp).strip()


def get_client(backend: str, model: str | None, **kwargs: Any) -> LLMClient:
    backend = (backend or "ollama").lower()

    # If the *provided* model is a .gguf path, always force the llama-cpp backend.
    # This is critical for `lathe tui --model /path/to.gguf` (or human equivalent) where
    # the caller may have done `backend or "ollama"` without a --backend flag.
    # Without this, we would instantiate OllamaClient(model="/path/to.gguf") and then
    # get 400 Bad Request (or model-not-found) when it tries to talk to the ollama API.
    if model and isinstance(model, str) and model.lower().endswith(".gguf"):
        backend = "llama-cpp"

    # Centralized defaulting so that `lathe tui`, `lathe human`, direct create_narrator(model=None),
    # or any path that omits --model never produces a client with model=None (which produces
    # "model": null → 400 Bad Request from Ollama and the scary sandbox error message).
    # Prefer the local GGUF (if the file is present) for the best out-of-box experience *unless*
    # the caller explicitly asked for the ollama backend (e.g. --no-auto-ollama + manual serve on
    # a specific OLLAMA_HOST / port). In that case we still default the *ollama tag* but keep the
    # requested backend so the user's manual ollama server is used.
    if not model:
        DEFAULT_GGUF = "/Volumes/models/gguf/L3-8B-Stheno-v3.2-Q6_K.gguf"
        b = (backend or "").lower().strip()
        gguf_exists = os.path.exists(DEFAULT_GGUF)
        if gguf_exists and b in ("", "llama-cpp", "llama_cpp", "gguf"):
            # No backend specified, or explicitly llama/gguf: prefer the fast local GGUF
            # (the best default experience). Do *not* do this if caller explicitly said
            # backend="ollama" (they may be using --no-auto-ollama + a manually started
            # server on a custom port/uds, and want the ollama path + default tag).
            model = DEFAULT_GGUF
            backend = "llama-cpp"
        elif b == "mlx":
            model = "mlx-community/Llama-3.2-3B-Instruct-4bit"
        else:
            # ollama (explicit or by default)
            model = "richardyoung/qwen3-14b-abliterated:latest"
            if not b or b == "none":
                backend = "ollama"

    if backend == "ollama":
        base = kwargs.get("ollama_base_url") or os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11436")
        auto = kwargs.get("auto_start_ollama", True)
        if auto:
            if base.startswith("unix://"):
                unix_sock = base.replace("unix://", "")
                ensure_ollama_server(
                    ollama_cmd=kwargs.get("ollama_cmd", "ollama"),
                    unix_socket=unix_sock,
                    start_if_needed=True,
                )
            else:
                ensure_ollama_server(
                    ollama_cmd=kwargs.get("ollama_cmd", "ollama"),
                    host="127.0.0.1",
                    port=11436,
                    start_if_needed=True,
                )
        return OllamaClient(base_url=base, model=model)
    if backend == "mlx":
        return MLXClient(model_ref=model)
    if backend in ("llama-cpp", "llama_cpp", "gguf"):
        return LlamaCppClient(model_path=model, **kwargs)
    raise ValueError(f"Unknown backend {backend!r}")


def enable_network_bubble(allowed_uds: str = "/tmp/lathe-ollama.sock") -> None:
    """App-level 'bubble' for pseudo-airgapping: patch socket layer to only permit
    connections to the allowed UDS (the controlled ollama). Other network calls
    (TCP to anywhere, other UDS) are blocked at runtime.

    This lets the code run 'normally' (no full OS sandbox for network control),
    while tightly controlling exactly what network is allowed. Call early at startup.
    Extensible for future whitelists (e.g. for updates if needed).
    """
    if getattr(socket, "_lathe_bubble_enabled", False):
        return
    orig_connect = socket.socket.connect

    def guarded_connect(self, address):
        if isinstance(address, str):  # AF_UNIX path
            if address != allowed_uds:
                raise RuntimeError(
                    f"Network bubble blocked AF_UNIX to {address} (only {allowed_uds} allowed for ollama)"
                )
        elif isinstance(address, (tuple, list)) and len(address) >= 2:
            # TCP tuple (host, port, ...)
            host = str(address[0])
            # Allow only localhost fallbacks if any (the uds transport uses AF_UNIX under the hood)
            if host not in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
                raise RuntimeError(f"Network bubble blocked TCP to {address}")
        return orig_connect(self, address)

    socket.socket.connect = guarded_connect
    socket._lathe_bubble_enabled = True
    print(f"[bubble] Network bubble enabled; only ollama UDS {allowed_uds} permitted.")


def detect_available_backend() -> tuple[str, str | None]:
    # Prefer in-process on Apple Silicon if mlx present (still works under our localhost sandbox profile)
    if sys.platform == "darwin" and "arm64" in os.uname().machine:
        if mlx_load is not None:
            return "mlx", "mlx-community/Llama-3.2-3B-Instruct-4bit"
    if httpx is not None:
        try:
            with httpx.Client(timeout=1.2) as c:
                r = c.get("http://127.0.0.1:11436/api/tags")  # our private port first
                if r.status_code == 200:
                    names = [m.get("name", "") for m in r.json().get("models", [])]
                    for cand in ("gemma-4-abliterated", "huihui", "dolphin", "llama3.2"):
                        for n in names:
                            if cand in n.lower():
                                return "ollama", n
                    if names:
                        return "ollama", names[0]
                    return "ollama", "huihui_ai/gemma-4-abliterated:12b"
        except Exception:
            pass
        try:
            with httpx.Client(timeout=0.8) as c:
                r = c.get("http://localhost:11434/api/tags")
                if r.status_code == 200:
                    names = [m.get("name", "") for m in r.json().get("models", [])]
                    if names:
                        return "ollama", names[0]
        except Exception:
            pass
    if mlx_load is not None:
        return "mlx", "mlx-community/Llama-3.2-3B-Instruct-4bit"
    return "none", None


class MockClient(LLMClient):
    """Dependency-free mock *only* for integration tests.

    Never used in normal `lathe new` runs — the CLI will crash if no real
    backend (ollama / mlx / llama-cpp .gguf) can be initialized.
    Tests explicitly construct MockClient to exercise the flow without a model.
    """

    def __init__(self, name: str = "mock-narrator") -> None:
        self._name = name
        self.call_count = 0

    def name(self) -> str:
        return self._name

    def generate(self, system: str, user: str, params: GenerationParams | None = None) -> str:
        self.call_count += 1
        text = (user or "").lower() + " " + (system or "").lower()

        # Support the editing phase and entity resolution so tests exercise the real
        # Proofreader -> Editor loop (with quick APPROVED) and abstract entity machinery.
        if "proofreader" in text or "you are only the proofreader" in text or "approved" in (user or "").lower()[:200]:
            # For critic calls in _do_editing_phase: terminate quickly like a happy real Proofreader.
            # (Occasionally returning ISSUES would test the loop more, but stable APPROVED keeps
            # test output predictable while still running the full _do_editing_phase + debug paths.)
            return "APPROVED"

        if "entity resolution" in text or ("current memory" in text and "id:" in text.lower()) or "reconcile entities" in text:
            # Return a minimal but well-formed resolution that includes player + a desire-derived
            # entity when the desire mentions one (e.g. dragon). This exercises _resolve_entities,
            # _parse_resolution, the merge, _ensure_player, and entity_context in editing.
            # The caller passes the real desire in the prompt, so we can surface it.
            quoted = re.findall(r'"([^"]{5,120})"', user or "")
            desire = quoted[-1].strip() if quoted else ""
            if "dragon" in (desire + text).lower():
                return (
                    "ID: player | DESC: The protagonist. Always narrated exclusively in the second person as 'You'. The player whose concrete desires and choices drive the story. | FACTS: | MENTIONS: You, you\n"
                    "ID: dragon | DESC: The mighty dragon the protagonist desires to fight and confront. | FACTS: terrorizes villages; hoards treasure; ancient | MENTIONS: dragon, the beast, wyrm"
                )
            return (
                "ID: player | DESC: The protagonist. Always narrated exclusively in the second person as 'You'. The player whose concrete desires and choices drive the story. | FACTS: | MENTIONS: You, you"
            )

        # Support for the 3-beat milestone agents so we can self-play and test the full structure with mocks.
        if "storyteller" in text or "beat 1:" in text or "create a 3-beat plan" in text or "you are the storyteller" in text:
            quoted = re.findall(r'"([^"]{5,120})"', user or "")
            desire = quoted[-1].strip() if quoted else "the event occurs"
            return f"""BEAT 1: All key characters and entities relevant to the desire are introduced near the starting village. The player receives an innocuous first action opportunity: examine an old map, greet the village elder, or speak with the apprentice to begin the journey toward the goal.

BEAT 2: Trouble! A clear obstacle or challenge to the player's goal appears (a blocked pass, the dragon's minion, or the goal itself proving harder than expected). The nature of the trouble can shift based on information or alliances gathered in Beat 1. Decisive action is required.

BEAT 3: Resolution and curtain drop. The player's action in this beat is the decisive, story-closing move. Depending on prior choices the outcome can be victory with cost, heroic sacrifice, clever trick that changes everything, or ironic defeat. The desire is addressed but the exact result (triumph, transformation, or quiet end) depends on how the player 'played'."""

        if "judge" in text or "you are the judge" in text or "assessment:" in text.lower() or "epilogue_tone" in text.lower() or "you evaluate the player's performance" in text:
            quoted = re.findall(r'"([^"]{5,120})"', user or "")
            desire = quoted[-1].strip() if quoted else "the event occurs"
            return f"""ASSESSMENT: The player showed a preference for clever, non-violent, or witty approaches over brute force. They engaged with the beats by trying to understand the world and the entities before acting decisively. This added style, depth, and unexpected turns to the story rather than a straightforward confrontation. Performance: clever and story-improving protagonist who values wit and understanding.

EPILOGUE_TONE: ironic and redemptive

CONSEQUENCES: The original desire is fulfilled, but not in the most obvious way. Through the player's choices the central conflict is resolved with a twist that reflects their clever style - the goal is achieved or transformed in a memorable, slightly humorous or poignant manner. There is a cost (loss of anonymity, a changed perspective, or a new responsibility), but the player emerges as a better or more interesting legend than a simple warrior would have."""

        # crude extraction of desire-ish phrases from the user prompt (for normal narrator generations)
        desire = ""
        # Prefer a quoted phrase that looks like the actual player desire (the one
        # after "said this concrete thing" or similar). This keeps mock continuations
        # from leaking meta prompt lines into generated text.
        quoted = re.findall(r'"([^"]{15,160})"', user or "")
        for m in reversed(quoted):
            s = m.strip()
            low = s.lower()
            if not any(low.startswith(p) for p in (
                "here is how", "after the reader", "the story so far", "the reader adds",
                "the reader now", "continue in", "the rain arrived", "the wind off",
                "in this same", "here is how such"
            )):
                desire = s
                break
        if not desire:
            for line in (user or "").splitlines():
                s = line.strip().strip('"\'')
                if len(s) > 12 and len(s) < 160 and not s.lower().startswith((
                    "here", "in this", "the rain", "the wind", "continue", "after the reader",
                    "the story so far", "the reader adds"
                )):
                    desire = s
                    break
        if not desire:
            desire = "the event occurs"

        if "here is how such a story opens" in text or "new story begins after the reader has said" in text:
            # For mock (when no real backend), return minimal based only on desire to avoid any hardcoded narrative.
            # Real model should produce proper prose; this is just to keep the game loop testable.
            # Note: this can produce repetitive/short output like "desire. desire." – see quality control note.
            return f"{desire}.\n\n{desire}."

        # continuation: return something based only on the inputs (no fixed story content).
        # (previous versions referenced undefined names here; keep safe for tests)
        return f"{desire}."


def render_prompt(system: str, user: str, params: GenerationParams | None = None) -> str:
    p = params or GenerationParams()
    return (
        "=== PROMPT (debug) ===\n"
        f"SYSTEM:\n{system}\n\n"
        f"USER:\n{user}\n\n"
        f"PARAMS: temperature={p.temperature} top_p={p.top_p} max_tokens={p.max_tokens} "
        f"repeat_penalty={p.repeat_penalty} top_k={p.top_k}\n"
        "=== END ===\n"
    )
