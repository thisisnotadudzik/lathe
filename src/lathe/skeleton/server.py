"""
`lathe server` — TCP server mode for playing (or automating) the full game over a port.

One TCP connection = one complete session:
- Desire (first line)
- Exactly 3 player actions (subsequent lines), driving the 3-beat Storyteller + Narrator + Proofreader/Editor + Judge + Epilogue flow.

All output (narrative + [DEBUG ...] logs when --debug/--log-prompts) is streamed back to the client.
This makes it trivial to script/automate turn-by-turn play with a *real* model (no mocks).

Example client (one turn at a time):
    nc localhost 7777
    I want to fight a dragon.
    <see Beat 1 + debug>
    I examine the locket...
    <see Beat 2>
    ... (two more actions)
    <see Judge + Epilogue + Game Over>

Or from Python (for automation / AI play):
    import socket, time
    s = socket.create_connection(("127.0.0.1", 7777))
    s.sendall(b"I want to fight a dragon.\n")
    print(s.recv(8192).decode())
    s.sendall(b"My first action based on the output\n")
    ...

The server re-uses the exact same Narrator (with all its clients, entity memory, editing loops, etc.)
so you get the real Stheno (or whatever --model) generations and the full milestone logic.
"""

from __future__ import annotations

import builtins
import socketserver
import sys
from typing import Any

from .conversation import run_conversation
from .narrator import Narrator


class _SocketWriter:
    """Minimal file-like object so print() goes over the wire."""

    def __init__(self, wfile: Any):
        self.wfile = wfile

    def write(self, data: str | bytes) -> int:
        if isinstance(data, str):
            data = data.encode("utf-8", errors="replace")
        try:
            self.wfile.write(data)
            self.wfile.flush()
        except Exception:
            pass  # client went away
        return len(data)

    def flush(self) -> None:
        try:
            self.wfile.flush()
        except Exception:
            pass


class GameHandler(socketserver.StreamRequestHandler):
    """
    Each connection plays exactly one full game.
    We temporarily replace builtins.input and sys.stdout so the normal
    run_conversation / ask_for_desire / player_turn loops "just work"
    over the socket (line-based, \n terminated).
    """

    def handle(self) -> None:
        # Save originals so we can restore even on errors
        orig_input = builtins.input
        orig_stdout = sys.stdout
        orig_stderr = sys.stderr

        def net_input(prompt: str = "") -> str:
            if prompt:
                try:
                    self.wfile.write((prompt + "\n").encode("utf-8", errors="replace"))
                    self.wfile.flush()
                except Exception:
                    return ":quit"
            try:
                line = self.rfile.readline()
                if not line:  # EOF / client closed
                    return ":quit"
                return line.decode("utf-8", errors="replace").rstrip("\r\n")
            except Exception:
                return ":quit"

        sock_writer = _SocketWriter(self.wfile)

        builtins.input = net_input
        sys.stdout = sock_writer
        sys.stderr = sock_writer

        try:
            # This runs the *exact* same game the interactive `lathe new` uses:
            # desire -> Storyteller plan (debug logged) -> 3 beats with full
            # Proofreader/Editor (plan + entity context injected) -> Judge ->
            # Epilogue. All the new comprehensive debug logging goes straight
            # to the client.
            run_conversation(
                self.server.narrator,
                log_prompts=getattr(self.server, "log_prompts", False),
                log_file=getattr(self.server, "log_file", None),
            )
        except Exception as e:
            # Don't kill the server on one bad session
            try:
                self.wfile.write(f"\n[server error] {e}\n".encode("utf-8", errors="replace"))
            except Exception:
                pass
        finally:
            builtins.input = orig_input
            sys.stdout = orig_stdout
            sys.stderr = orig_stderr


class LatheTCPServer(socketserver.TCPServer):
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], narrator: Narrator, log_prompts: bool = False, log_file: str | None = None):
        self.narrator = narrator
        self.log_prompts = log_prompts
        self.log_file = log_file
        super().__init__(server_address, GameHandler)


def run_server(
    narrator: Narrator,
    host: str = "0.0.0.0",
    port: int = 7777,
    log_prompts: bool = False,
    log_file: str | None = None,
) -> None:
    """
    Start the listener. One game per accepted connection.
    The supplied narrator (already loaded with real model + any
    --xxx-model clients for Storyteller/Judge/Proof/Editor) is reused
    for every session (cheap after the first load).
    """
    print(f"lathe server listening on {host}:{port}")
    print("Connect with:  nc localhost {0}   (or telnet, python socket, etc.)".format(port))
    print("Each connection plays one full session (desire + exactly 3 actions).")
    print("All narrative + [DEBUG ...] (including full prompts when --log-prompts) is streamed to you.")
    print("Use Ctrl-C here to stop the server.")
    print()
    sys.stdout.flush()
    # Also force flush the earlier banner from skeleton/__main__.py that says ">>> lathe new | ..."
    # (it runs before we get here) by flushing here too.

    try:
        with LatheTCPServer((host, port), narrator, log_prompts, log_file) as server:
            server.serve_forever()
    except KeyboardInterrupt:
        print("\nlathe server stopped.")
        sys.stdout.flush()
    except Exception as e:
        print(f"lathe server fatal: {e}")
        sys.stdout.flush()
        raise


# --- File-based player channel for autonomous / background / AI play ---
# This directly addresses the need for the "player" (including an AI that wants to
# explore the story/fantasy while also hunting bugs) to read state "whenever you wanted"
# and write the next in-game move into a file when ready, without keeping a live
# human or socket in the synchronous loop.
#
# Usage example:
#   lathe server --file --debug --model /path/to/Stheno-Q6.gguf
# Then (from anywhere, any time):
#   cat /tmp/lathe_view          # or tail -f /tmp/lathe_game.log for the *full* debug (all prompts, Proofreader/Editor rounds, entity memory, Judge, etc.)
#   # ... think, research, decide an interesting action that exercises the 3-beat + editing + judge logic ...
#   echo "I charge the beast anyway, trying to free the apprentice first." > /tmp/lathe_in
# The server blocks on the move file between beats. The game can idle for hours/days.
# The view file gets the player-facing prompts + narration; the game.log gets everything for bug analysis.
# Perfect for "play while reviewing docs or looking up papers".

import atexit
import os
import stat
import time

def _is_fifo(p: str) -> bool:
    """Check if path is a FIFO (named pipe / 'port' for streaming input)."""
    try:
        return os.path.exists(p) and stat.S_ISFIFO(os.stat(p).st_mode)
    except Exception:
        return False

def _make_file_input(move_path: str = "/tmp/lathe_in", view_path: str = "/tmp/lathe_view"):
    """Return a drop-in replacement for builtins.input that sources the next action
    from an *in-port* (preferred: FIFO/named pipe for true blocking "send" semantics)
    or regular file written by an external/AI player.

    This implements the "in-port rather than an in-file" suggestion:
    - Prefer mkfifo for move_path so open() blocks like a port/pipe until data arrives.
    - Writing a move is "sending" to the port: echo 'action text' > /tmp/lathe_in
    - No polling loop needed for FIFO; efficient and port-like.
    - Falls back to polling+truncate for plain files if FIFO creation fails.
    - View remains the output file the AI can read "whenever you wanted".

    Before waiting, it appends the prompt to the view file so the player can read the
    current situation (full history + debug + marker) at their leisure.
    """
    def _is_fifo(p: str) -> bool:
        try:
            return os.path.exists(p) and stat.S_ISFIFO(os.stat(p).st_mode)
        except Exception:
            return False

    def file_input(prompt: str = "") -> str:
        # Surface the prompt / situation to the view file (append so full history + debug stays).
        # The autonomous player cats this (or better the game.log for everything) whenever ready.
        try:
            with open(view_path, "a", encoding="utf-8", errors="replace") as vf:
                if prompt:
                    vf.write("\n" + prompt + "\n")
                vf.write(">>> AWAITING ACTION: write one line to the move *port* to advance this beat.\n")
                vf.write(f">>> (in-port / move: {move_path} — echo 'your action' > {move_path})\n")
        except Exception:
            pass

        # Read from the in-port (FIFO) or file.
        # For FIFO (the "port"): open() blocks until a writer sends a line — true port semantics.
        # Writing a move "sends" it: no truncate needed, pipe drains.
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
            # Regular file fallback (polling for echo > file usage).
            while True:
                try:
                    if os.path.exists(move_path):
                        with open(move_path, "r", encoding="utf-8", errors="replace") as mf:
                            raw = mf.read()
                        if raw and raw.strip():
                            for ln in raw.splitlines():
                                ln = ln.strip()
                                if ln:
                                    open(move_path, "w").close()  # consume for next
                                    return ln
                except Exception:
                    pass
                time.sleep(0.2)
            return ":quit"

    return file_input


class _FileViewWriter:
    """File-like that writes to original stdout (which the launcher can redirect
    to the persistent game.log) *and* to the player view file.
    This way the autonomous player gets both the clean story and the rich [DEBUG]
    context (entities, full Proofreader/Editor/Storyteller/Judge prompts + responses)
    simply by reading the view or (better) the game.log.
    """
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


def run_file_session(
    narrator: Narrator,
    move_path: str = "/tmp/lathe_in",
    view_path: str = "/tmp/lathe_view",
    log_prompts: bool = False,
    log_file: str | None = None,
    backstage_path: str | None = None,
) -> None:
    """Drive a complete 3-beat + Judge + Epilogue game via files.

    With --file-backstage (or backstage_path), this now supports a two-stream split
    so you can keep using `lathe new --file --file-backstage /tmp/lathe_backstage`:

    - view_path (/tmp/lathe_view by default): clean "intended experience" — the story
      narration, "What do you do?" prompts, epilogue, your echoed actions. The body of
      the tale, free of noise.

    - backstage_path: the "extra" stuff / editing ( [DEBUG ...] blocks, Storyteller
      3-beat plan, Proofreader arguments + rounds, Editor drafts/critiques/revisions,
      Judge assessment, full prompts when logging, entity memory, etc.). Tail this in
      a second terminal exactly like the human game's --file-backstage.

    If no backstage_path, previous behavior is preserved (view gets story + all the
    rich debug/editing context).

    The external/AI player advances by writing exactly one line — the concrete
    in-game action for the current beat — to the move file.
    """
    orig_input = builtins.input
    orig_stdout = sys.stdout
    orig_stderr = sys.stderr

    # === Lifecycle support for autonomous stop/start while fixing bugs ===
    # Write a PID file so the AI (or scripts) can reliably discover and kill *this* session
    # without fragile ps/grep. On restart after edits we rm it + the fifos.
    pid_path = "/tmp/lathe_session.pid"
    try:
        with open(pid_path, "w", encoding="utf-8") as pf:
            pf.write(str(os.getpid()))
    except Exception:
        pass

    def _cleanup_pid():
        try:
            if os.path.exists(pid_path):
                os.unlink(pid_path)
        except Exception:
            pass
    atexit.register(_cleanup_pid)

    # For repeated dev cycles (stop on bug, edit code, start again): always begin with a
    # fresh in-port. Stale FIFO from a killed previous session can cause blocking weirdness;
    # unlinking here guarantees mkfifo succeeds for this run. (View is truncated below anyway.)
    try:
        if os.path.exists(move_path):
            os.unlink(move_path)
    except Exception:
        pass

    file_in = _make_file_input(move_path, view_path)

    # Set up the *in-port* (now guaranteed fresh).
    try:
        if not os.path.exists(move_path):
            os.mkfifo(move_path)
            print(f"[file session] created in-port (FIFO): {move_path}")
    except Exception as e:
        print(f"[file session] could not create FIFO in-port at {move_path} ({e}); will use file polling fallback.")

    try:
        if os.path.exists(view_path):
            open(view_path, "w").close()
    except Exception:
        pass

    if backstage_path:
        try:
            if os.path.exists(backstage_path):
                open(backstage_path, "w").close()
        except Exception:
            pass

    # Prepare the (possibly split) writers. view_writer here is the surface one when splitting.
    view_writer = _FileViewWriter(view_path, orig_stdout)
    backstage_writer = None
    if backstage_path:
        backstage_writer = _FileViewWriter(backstage_path, None)

    class _SplitWriter:
        """Dispatcher: full trace (incl. all editing extras) always to backstage if present;
        only clean surface story/narration/prompts to the view. This keeps `cat view` as the
        intended experience while `tail backstage` shows the 'extra stuff e.g. editing'."""
        def __init__(self, view_w, back_w, orig):
            self.view_w = view_w
            self.back_w = back_w
            self.orig = orig

        def _is_extra(self, text: str) -> bool:
            if not text:
                return False
            t = text.strip()
            if not t:
                return False
            low = t.lower()
            markers = ("[debug", "storyteller", "proofreader", "editor", "judge", "entity",
                       "full prompt", "plan:", "round", "critique", "revision", "memory update")
            return any(m in low for m in markers) or t.startswith("[") or len(t) > 350

        def write(self, data: str | bytes) -> int:
            try:
                if self.orig:
                    self.orig.write(data)
                    self.orig.flush()
            except Exception:
                pass
            try:
                txt = data if isinstance(data, str) else data.decode("utf-8", errors="replace")
            except Exception:
                txt = str(data)
            if self.back_w:
                try:
                    self.back_w.write(data)  # complete record + all extras to the backstage file
                except Exception:
                    pass
            if self.back_w is None or not self._is_extra(txt):
                # clean view: story only (or everything, for backward compat when no backstage)
                try:
                    self.view_w.write(data)
                except Exception:
                    pass
            return len(data) if data else 0

        def flush(self) -> None:
            try:
                if self.orig:
                    self.orig.flush()
            except Exception:
                pass

    if backstage_writer is not None:
        surface_view_writer = _FileViewWriter(view_path, None)  # no double orig for split path
        stdout_target = _SplitWriter(surface_view_writer, backstage_writer, orig_stdout)
    else:
        stdout_target = view_writer

    builtins.input = file_in
    sys.stdout = stdout_target
    sys.stderr = stdout_target

    print(f"[file session] in-port (move): {move_path}")
    print(f"[file session] clean view (intended story experience, no hidden info): {view_path}")
    if backstage_path:
        print(f"[file session] backstage (extras e.g. editing, [DEBUG], Storyteller/Proofreader/Editor/Judge, plans): {backstage_path}")
        print("[file session] Tail the backstage in a second terminal for the mechanics while using the view for the clean narrative.")
    else:
        print("[file session] (no --file-backstage: view contains story + debug/editing as before; add --file-backstage for split)")
    print("[file session] Autonomous/AI player: cat/tail the view any time. echo 'action' > the in-port to advance.")
    print("[file session] The server blocks on the in-port until a move is sent. Game can idle for hours/days while you do other work.")
    sys.stdout.flush()

    try:
        run_conversation(narrator, log_prompts=log_prompts, log_file=log_file)
    finally:
        builtins.input = orig_input
        sys.stdout = orig_stdout
        sys.stderr = orig_stderr
        print("\n[file session] game ended. View and log contain the full record (including epilogue).")
