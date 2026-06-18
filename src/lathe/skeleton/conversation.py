"""
Structured 3-beat + Judge + Epilogue game (the milestone delivery).

Flow:
1. Player states concrete desire (the single static prompt).
2. Storyteller (LLM agent) designs the 3-beat arc (intro/entities, trouble, resolution/curtain).
3. For each of 3 beats:
   - Narrator (following Storyteller plan for the beat + previous player action) writes the beat's scene.
   - Full Proofreader/Editor editing loop runs with plan + beat context so the critic can enforce structure and agency.
   - The beat text ends at the point the player must take their action for *this* beat.
   - Player provides their action (exactly 3 in-game actions).
4. After the third action: Judge (LLM) reviews the full transcript + plan and produces a subjective performance assessment (heroic style, cleverness, engagement, consequences for the player).
5. Narrator writes the epilogue (again through editing/proof with epilogue-specific checks). It is conclusive "Game Over", resolves the desire with cost or twist that reflects the Judge's verdict on the player's play.
6. Satisfying close. The Proofreader is the heavy lifter ensuring the whole pipeline (Storyteller plan fidelity, agency, beat structure, epilogue quality) holds together.

All creative hard parts (plot skeleton, subjective judging, consequence epilogue) are AI-driven.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from ..llm import LLMClient, render_prompt
from .narrator import Narrator, _clean_continuation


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
    def __init__(self, narrator: Narrator, *, log_prompts: bool = False, log_file: str | None = None) -> None:
        self.narrator = narrator
        self.log_prompts = log_prompts or (os.environ.get("LATHE_LOG_PROMPTS", "").lower() in ("1", "true", "yes"))
        if hasattr(narrator, "log_prompts"):
            narrator.log_prompts = self.log_prompts
        self.transcript = Transcript()
        self.turn = 0
        self.log_file = log_file  # clean (non-debug) story output only

    def _write_clean(self, text: str) -> None:
        """Write clean story/non-debug content to the log file if provided.
        Never writes [DEBUG] or agent internals. Used for archiving plays.
        """
        if not self.log_file:
            return
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(text.rstrip("\n") + "\n\n")
        except Exception:
            pass  # logging must never break gameplay

    def _maybe_log(self, system: str, user: str, params: Any = None) -> None:
        if self.log_prompts:
            try:
                print(render_prompt(system, user, params))
            except Exception:
                pass

    def ask_for_desire(self) -> str:
        """The single static prompt to the player. Everything after is generated."""
        desire_prompt = """\n(The new story begins with one concrete wish from you.)

Describe something you want to occur in the story.
Be as specific and concrete as you like (an object, an event, a meeting, a change...).

Special commands at any time: :quit  :log
"""
        print(desire_prompt)
        self._write_clean(desire_prompt)
        while True:
            try:
                raw = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye.")
                return "__QUIT__"
            if raw:
                if raw.lower() in (":q", ":quit", "quit", "exit"):
                    return "__QUIT__"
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


def run_conversation(narrator: Narrator, *, log_prompts: bool = False, log_file: str | None = None) -> None:
    """Run the milestone 3-beat structured game.

    Desire -> Storyteller plan -> 3 beats (narrator text edited w/ plan context -> player action) ->
    Judge assessment -> Epilogue (edited w/ judge context) -> Game Over.
    """
    conv = Conversation(narrator, log_prompts=log_prompts, log_file=log_file)

    banner = """\n>>> lathe new — 3-Beat Milestone
    The Storyteller will first outline a 3-beat arc from your desire.
    You will take exactly three in-game actions (one per beat).
    After your third action a Judge will assess your performance.
    The Narrator then delivers a conclusive epilogue and Game Over.
    Special commands: :quit  :log\n"""
    print(banner)
    conv._write_clean(banner)

    desire = conv.ask_for_desire()
    if desire == "__QUIT__":
        print("Goodbye.")
        return

    # Log the initial desire explicitly to the clean transcript (symmetric with the 3 "Player:" actions).
    desire_line = f"Player (initial desire): {desire}"
    print(desire_line)
    conv._write_clean(desire_line)

    # === Storyteller plans the three beats (AI for the hard structure work) ===
    storyteller_msg = "\n(The Storyteller is outlining the arc...)\n"
    print(storyteller_msg)
    conv._write_clean(storyteller_msg)
    if narrator.debug:
        print("[DEBUG CONVERSATION] Invoking Storyteller with desire for 3-beat plan (plan will be injected into all Proofreader/Editor calls for this beat).")
    plan = narrator.plan_story(desire)
    conv.transcript.lines.append(f"[Storyteller Plan]\n" + "\n".join(f"Beat {i+1}: {b}" for i, b in enumerate(plan.get("beats", []))))

    # Seed abstract entity memory immediately from desire + the full Storyteller plan.
    # This ensures Proofreader, Editor, Judge, and epilogue phases know about key objects
    # (e.g. the blacksmith's hammer, the dragon, Ashwood, the apprentice) from the very first
    # beat and can catch contradictions such as suddenly claiming the player lost a "family heirloom"
    # that was never in the story. The resolver LLM does the semantic work ("AI for everything").
    plan_text = "\n".join(f"BEAT {i+1}: {b}" for i, b in enumerate(plan.get("beats", [])))
    narrator._update_entities(f"Storyteller plan for desire: {desire}\n{plan_text}", desire)

    # Helper to build recent context for the next beat (includes prior beats + actions)
    def _recent_for_beat() -> str:
        return conv.transcript.recent_for_continuation(6) or ""

    last_action = None
    actions_taken: list[str] = []

    for beat in (1, 2, 3):
        beat_label = {1: "Introduction", 2: "Trouble", 3: "Resolution"}[beat]

        # For beat 1 we use the initial Storyteller plan.
        # For beats 2 and 3 we re-ask the Storyteller, now conditioning on the player's
        # actual actions and the story so far. This is the key improvement: the plan for
        # later beats works out "how the player is going to get their wish" *given what
        # they have already done*. Player inputs up to this point are fair game.
        if beat == 1:
            beat_desc = plan.get("beats", ["", "", ""])[beat - 1] or "Advance the story toward the player's desire."
        else:
            beat_desc = narrator.plan_beat(
                beat,
                desire,
                _recent_for_beat(),
                actions_taken,
            )
            # Keep the (now adapted) description in the plan object so Proofreader/Editor
            # and the final Judge still see a coherent wish-centered arc.
            if narrator.story_plan and "beats" in narrator.story_plan:
                beats_list = narrator.story_plan["beats"]
                if len(beats_list) >= beat:
                    beats_list[beat - 1] = beat_desc

        beat_header = f"\n--- Beat {beat}: {beat_label} ---\n"
        print(beat_header)
        conv._write_clean(beat_header)
        if narrator.debug:
            print(f"[DEBUG CONVERSATION] Generating Beat {beat} (plan context + previous action will be in Proofreader/Editor prompts).")

        # Narrator generates the beat text (setup for the player's action in *this* beat)
        beat_text = narrator.generate_beat(
            beat_number=beat,
            beat_desc=beat_desc,
            recent=_recent_for_beat(),
            player_action=last_action,
            desire=desire,
        )

        # Full editing loop, passing the plan + beat so Proofreader can check fidelity + agency
        edited_beat = narrator._do_editing_phase(
            beat_text,
            desire=desire,
            recent=_recent_for_beat(),
            player_input=last_action,
            plan=plan,
            current_beat=beat,
            phase="beat",
        )

        # Post-process lightly (reuse the continuation cleaner)
        cleaned_beat = _clean_continuation(edited_beat)

        # Update entities from the finalized beat text (keeps memory current for proof)
        narrator._update_entities(cleaned_beat, desire)

        print(cleaned_beat)
        print()
        conv._write_clean(cleaned_beat)
        conv.transcript.append_narrator(f"[Beat {beat}]\n{cleaned_beat}")

        # Player's action for this beat (the 3 actions that are not the initial desire)
        try:
            action = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return

        if action.lower() in (":q", ":quit", "quit", "exit"):
            print("Goodbye.")
            return
        if action.lower() in (":log", ":transcript", ":history"):
            conv._print_log()
            # re-prompt for the action
            try:
                action = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye.")
                return
            if action.lower() in (":q", ":quit", "quit", "exit"):
                print("Goodbye.")
                return

        if not action:
            action = "You hesitate, doing nothing in particular."

        conv.transcript.append_player(action)
        last_action = action
        actions_taken.append(action)
        conv._write_clean(f"Player: {action}")

        # For beat 3 the action is the curtain-dropper; we will let the epilogue show its full result.

    # === After the three beats and three player actions: the Judge ===
    judge_msg = "\n(The Judge is reviewing your performance...)\n"
    print(judge_msg)
    conv._write_clean(judge_msg)
    if narrator.debug:
        print("[DEBUG CONVERSATION] Invoking Judge with full transcript + plan. Assessment will be injected into Epilogue prompts and Proofreader/Editor for the epilogue phase.")
    full_transcript = conv.transcript.full_context_for_debug()
    # Pass the (possibly adaptively updated) plan so the Judge's assessment and consequences
    # are grounded in the actual wish-centered arc that incorporated the player's real choices.
    effective_plan = narrator.story_plan or plan
    assessment = narrator.judge_performance(desire, full_transcript, effective_plan)
    print(assessment)
    # Explicit labeled section in the *clean* (non-debug) --log-file so the raw Judge output
    # (ASSESSMENT + EPILOGUE_TONE + CONSEQUENCES) is first-class in the archived transcript
    # alongside the Player: actions and epilogue. This makes post-play analysis easy without
    # having to dig in the full debug view or game.log.
    conv._write_clean("\nJUDGE ASSESSMENT:\n" + assessment.strip() + "\n")

    # === Epilogue (conclusive Game Over, shaped by the Judge) ===
    epilogue_header = "\n--- Epilogue ---\n"
    print(epilogue_header)
    conv._write_clean(epilogue_header)
    if narrator.debug:
        print("[DEBUG CONVERSATION] Generating Epilogue (Judge assessment + full history passed; Proofreader will enforce conclusiveness and performance reflection).")
    epilogue = narrator.generate_epilogue(desire, assessment, full_transcript)

    # Special epilogue editing pass (Proofreader has epilogue-quality + judge checks)
    edited_epilogue = narrator._do_editing_phase(
        epilogue,
        desire=desire,
        recent=full_transcript,
        player_input=last_action,
        plan=effective_plan,
        phase="epilogue",
        judge_assessment=assessment,
    )

    cleaned_epilogue = _clean_continuation(edited_epilogue)
    print(cleaned_epilogue)
    print()
    conv._write_clean(cleaned_epilogue)

    conv.transcript.append_narrator(f"[Epilogue]\n{cleaned_epilogue}")

    game_over = "\n— Game Over —\n\n(In the TUI, use the BACKSTAGE pane or the end-of-game save prompt to review both columns. :log works in non-TUI modes.)\n"
    print(game_over)
    conv._write_clean(game_over)
