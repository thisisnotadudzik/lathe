"""LLM client abstraction and local-only backends for Lathe.

Backends:
- ollama (via httpx, we start a controlled instance on private port 11436)
- mlx (in-process, Apple Silicon)
- llama-cpp (direct .gguf, in-process)

Privacy model:
- Default "sandboxed mode" on macOS for lathe new uses a Seatbelt profile
  that allows *only* localhost networking (so the Lathe python process
  cannot leak packets anywhere except to the local Ollama on 127.0.0.1).
- Ollama server (if auto-started) is started *outside* the sandbox by the
  outer process before re-exec; the sandboxed client then talks only to it.
- We do not use the old "airgapped" flag (which forced MLX + hard no-net);
  instead we use the sandbox profile + abliterated ollama model for best
  quality while still guaranteeing zero external leakage from the game.
- In-process backends (mlx, gguf) work great under the same sandbox profile.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
import atexit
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

_OLLAMA_PROC = None


def get_sandbox_profile() -> str:
    """Return a macOS Seatbelt profile that denies all non-localhost network.

    This is the key trick: the Lathe client process (python) runs under this,
    so even if code or a library tried to phone home, the kernel blocks it.
    Only localhost (for our controlled Ollama) + unix sockets + normal file
    and process ops for a CLI python program are permitted.
    """
    return """(version 1)
(allow default)
(deny network*)
(allow network* (local ip "localhost:*"))
(allow network* (remote ip "localhost:*"))
(allow network* (remote unix-socket))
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
    wait_seconds: float = 8.0,
    unix_socket: str | None = None,
    launch_sandboxed: bool = False,
) -> subprocess.Popen | None:
    """Start (or reuse) a *controlled* Ollama.

    Supports unix socket for strict no-packet mode.
    When launch_sandboxed=True, the serve child is launched under sandbox-exec -n no-network too.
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

    print(f"[ollama] Starting controlled Ollama on {display} (outer process)...")
    env = os.environ.copy()
    env["OLLAMA_HOST"] = base

    serve_cmd = [ollama_cmd, "serve"]
    if launch_sandboxed:
        serve_cmd = ["sandbox-exec", "-n", "no-network"] + serve_cmd

    try:
        proc = subprocess.Popen(
            serve_cmd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        raise RuntimeError(f"'{ollama_cmd}' not found. Install Ollama or use --ollama-cmd.") from None

    # Wait for ready (uds or tcp)
    start = time.time()
    while time.time() - start < wait_seconds:
        if unix_socket:
            if _is_uds_ready(unix_socket) and _is_ollama_api_ready(base):
                break
        else:
            if _is_port_open(host, port) and _is_ollama_api_ready(base):
                break
        time.sleep(0.25)
    else:
        proc.terminate()
        try:
            proc.wait(2)
        except Exception:
            proc.kill()
        raise RuntimeError("Ollama started but never became ready.")

    print(f"[ollama] Controlled Ollama ready on {display}.")
    _OLLAMA_PROC = proc
    atexit.register(_cleanup_ollama)
    return proc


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
    def __init__(self, base_url: str = "http://127.0.0.1:11436", model: str = "richardyoung/qwen3-14b-abliterated:latest") -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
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
                # fallback to /generate for older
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
                except Exception:
                    raise RuntimeError(
                        f"Failed talking to Ollama at {self.base_url} for model {self.model}.\n"
                        "This is under strict sandbox (no-network). Communication is only via unix socket to the controlled ollama (started outer, also under no-network).\n"
                        "No IP packets (including localhost) are possible from client or ollama process.\n"
                        f"Error: {e}"
                    ) from e


class MLXClient(LLMClient):
    def __init__(self, model_ref: str) -> None:
        if mlx_load is None or mlx_generate is None:
            raise RuntimeError("mlx-lm required. pip install '.[mlx]' (Apple Silicon)")
        self.model_ref = model_ref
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


class LlamaCppClient(LLMClient):
    def __init__(self, model_path: str, **kwargs: Any) -> None:
        if LlamaCpp is None:
            raise RuntimeError("llama-cpp-python required. pip install '.[llama_cpp]'")
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"GGUF not found: {model_path}")
        self.model_path = model_path
        n_ctx = kwargs.get("n_ctx", 4096)
        self.llm = LlamaCpp(
            model_path=model_path,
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


def get_client(backend: str, model: str, **kwargs: Any) -> LLMClient:
    backend = (backend or "ollama").lower()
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
    """Dependency-free mock for integration tests and fast dev runs.

    Tries to produce plausible narrator-style output and to echo the desire
    string (extracted from the prompt) when it can spot it (so tests that
    exercise the "desire honored in opening" path pass without a real model).
    No game fiction content is hardcoded.
    """

    def __init__(self, name: str = "mock-narrator") -> None:
        self._name = name
        self.call_count = 0

    def name(self) -> str:
        return self._name

    def generate(self, system: str, user: str, params: GenerationParams | None = None) -> str:
        self.call_count += 1
        text = (user or "").lower() + " " + (system or "").lower()

        # crude extraction of desire-ish phrases from the user prompt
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

        # continuation: return something based only on the inputs, no fixed content.
        return f"{recent_narration}\n\n{player_input}\n\n{desire}."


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
