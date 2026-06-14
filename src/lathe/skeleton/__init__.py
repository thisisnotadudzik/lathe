"""Direct player + Narrator skeleton for lathe new.

This is the core engine. You can use it directly from Python code
(without the `lathe` executable) like this:

    from lathe.skeleton import create_narrator, run_file_session
    narrator = create_narrator(model="your-ollama-tag-or-/path/to.gguf", debug=True)
    run_file_session(narrator, log_file="ai_plays/session.txt")

See create_narrator() for details on real model server usage.
The file channel (/tmp/lathe_in as in-port, /tmp/lathe_view) lets an AI
"player" read generated text and write moves asynchronously.
"""

from .__main__ import create_narrator
from .narrator import Narrator
from .server import run_file_session, run_server
from .conversation import run_conversation, Conversation

__all__ = [
    "create_narrator",
    "Narrator",
    "run_file_session",
    "run_server",
    "run_conversation",
    "Conversation",
]
