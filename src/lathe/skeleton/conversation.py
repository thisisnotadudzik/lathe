"""
Direct player + Narrator loop (the entire "game" for now).

Flow:
1. Static prompt (the single allowed exception): ask player for one concrete
   desire / element they want to see occur in the story.
2. Narrator emits two paragraphs. By the second it is clear the desire is
   being built toward in a specific, particular situation.
3. Player types freely (more desires, actions, "make X happen", dialogue...).
   Narrator continues directly in register, advancing so the desire becomes
   real through ordinary story logic.
4. No other agents. No over-prompting. No hard-coded content after the ask.

Transcript kept minimal. Special commands: :quit / :q , :log / :transcript
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from ..llm import LLMClient, render_prompt
from .narrator import Narrator


@dataclass
class Transcript:
    desire: str = ""
    lines: list[str] = field(default_factory=list)  # "Player: ..." or "Narrator:\n<two or more paras>"

    def set_desire(self, d: str) -> None:
        self.desire = d.strip()

    def append_player(self, text: str) -> None:
        self.lines.append(f"Player: {text.strip()}")

    def append_narrator(self, text: str) -> None:
        self.lines.append(f"Narrator:\n{text.strip()}")

    def recent_for_continuation(self, n_blocks: int = 3) -> str:
        narr_blocks: list[str] = []
        for line in reversed(self.lines):
            if line.startswith("Narrator:"):
                body = line.split(":", 1)[1].strip()
                narr_blocks.append(body)
                if len(narr_blocks) >= n_blocks:
                    break
        narr_blocks.reverse()
        recent = "\n\n".join(narr_blocks) if narr_blocks else ""
        last_player = ""
        for line in reversed(self.lines):
            if line.startswith("Player:"):
                last_player = line
                break
        if last_player:
            recent = (recent + "\n\n" + last_player).strip()
        return recent

    def full_context_for_debug(self) -> str:
        out = []
        if self.desire:
            out.append(f"[Original desire: {self.desire}]")
        out.extend(self.lines)
        return "\n".join(out)


class Conversation:
    def __init__(self, narrator: Narrator, *, log_prompts: bool = False) -> None:
        self.narrator = narrator
        self.log_prompts = log_prompts or (os.environ.get("LATHE_LOG_PROMPTS", "").lower() in ("1", "true", "yes"))
        if hasattr(narrator, "log_prompts"):
            narrator.log_prompts = self.log_prompts
        self.transcript = Transcript()
        self.turn = 0

    def _maybe_log(self, system: str, user: str, params: Any = None) -> None:
        if self.log_prompts:
            try:
                print(render_prompt(system, user, params))
            except Exception:
                pass

    def ask_for_desire(self) -> str:
        """The single static prompt to the player. Everything after is generated."""
        print("\n(The new story begins with one concrete wish from you.)\n")
        print("Describe something you want to occur in the story.")
        print("Be as specific and concrete as you like (an object, an event, a meeting, a change...).\n")
        print("Special commands at any time: :quit  :status  :log\n")
        while True:
            try:
                raw = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye.")
                return "__QUIT__"
            if raw:
                if raw.lower() in (":q", ":quit", "quit", "exit"):
                    return "__QUIT__"
                if raw.lower() in (":status", ":desire"):
                    print(f"[Your desire that will shape the story: {self.transcript.desire or raw}]")
                    continue
                self.transcript.set_desire(raw)
                return raw
            print("(Please describe something concrete you want to happen.)")

    def opening(self) -> str:
        desire = self.transcript.desire
        if not desire:
            desire = "the event occurs"
        opening = self.narrator.generate_opening(desire)
        self.transcript.append_narrator(opening)
        self.turn = 1
        return opening

    def player_turn(self, raw_input: str) -> str | None:
        text = raw_input.strip()
        if not text:
            return None
        low = text.lower()
        if low in (":q", ":quit", "quit", "exit"):
            return "__QUIT__"
        if low in (":log", ":transcript", ":history"):
            self._print_log()
            return None

        self.transcript.append_player(text)
        recent = self.transcript.recent_for_continuation(3)
        reply = self.narrator.generate_continuation(
            original_desire=self.transcript.desire,
            recent_narration=recent,
            player_input=text,
        )
        self.transcript.append_narrator(reply)
        self.turn += 1
        return reply

    def _print_log(self) -> None:
        print("\n--- TRANSCRIPT ---")
        if self.transcript.desire:
            print(f"[Desire that started this story: {self.transcript.desire}]\n")
        for line in self.transcript.lines:
            print(line)
            print()
        print("--- END ---\n")


def run_conversation(narrator: Narrator, *, log_prompts: bool = False) -> None:
    conv = Conversation(narrator, log_prompts=log_prompts)

    print("\n>>> lathe new (player + Narrator only)")
    print("    Type one concrete thing you want to see happen.")
    print("    The narrator will open with two paragraphs; by the second it is")
    print("    already building the world in which your desire occurs.")
    print("    Keep typing to continue. All story text after the first line is AI-generated.\n")

    desire = conv.ask_for_desire()
    if desire == "__QUIT__":
        print("Goodbye.")
        return

    print("\n(The narrator opens the story.)\n")
    opening = conv.opening()
    print(opening)
    print()

    while True:
        try:
            raw = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break

        result = conv.player_turn(raw)
        if result == "__QUIT__":
            print("Goodbye.")
            break
        if result is None:
            continue
        print(result)
        print()
