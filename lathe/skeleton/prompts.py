"""
Minimal prompting for the Narrator.

Core idea (per project requirements): avoid imperative checklists the model will
fight or ignore. Instead, give short literary preambles + a complete example
passage in exactly the target shape and register. Then present the player's
desire in context so the model naturally continues in that voice, with the
desire becoming concrete reality by the end of the second paragraph.

Gentle priming + style mimicry > commands. Hyperparameters (temp, repeat_penalty)
are the main "knobs" for controlling the abliterated model behavior.
"""

from __future__ import annotations


def build_opening_prompt(player_desire: str) -> tuple[str, str]:
    """Return (system, user) for the two-paragraph opening.

    The user text shows one full example of the contract (tone para, then
    concrete para where a wished-for thing becomes present), then invites the
    model to begin a new story "in this same register" after the reader has
    named the concrete thing they want. The desire itself is placed at the
    point where the model is expected to continue by manifesting it.
    """
    system = (
        "You are the narrator of an original story. You write in fresh, particular prose. "
        "You are concrete before you are atmospheric. Everything you write could only belong to this story."
    )

    # One complete illustrative passage that demonstrates the exact two-paragraph
    # contract the player is buying into. The second paragraph makes a desired
    # concrete event actually present inside a specific, living scene.
    example = (
        "The wind off the river carried the smell of creosote and cold iron. A single streetlamp "
        "flickered above the loading dock, turning the wet planks the color of a bruise and then "
        "black again. Somewhere a chain swung and struck a stanchion with a dull, patient note.\n\n"
        "He had said he would leave the package in the third locker from the end. When the man in "
        "the threadbare overcoat opened the door, the small cardboard box was already there, and "
        "from inside it came a faint, rhythmic ticking that had not been mentioned in the letter."
    )

    # The desire is quoted as what the reader has asked to occur.
    # Then a very short continuation fragment in the same register, followed by
    # the desire text again. This implies "the next text you write should feature
    # and honor this exact thing, in this voice, as the second paragraph."
    user = (
        "Here is how such a story opens:\n\n"
        f"{example}\n\n"
        "In this same register, a new story begins after the reader has said they want this concrete thing to occur:\n\n"
        f"\"{player_desire.strip()}\"\n\n"
        "The rain arrived slantwise out of a sky the color of wet slate, each drop tapping its own small code against the warped shutters. Inside the room the single candle made the edges of things breathe.\n\n"
        f"{player_desire.strip()}"
    )
    return system, user


def build_continuation_prompt(
    original_desire: str,
    recent_narration: str,
    player_input: str,
) -> tuple[str, str]:
    """Return (system, user) for a continuation turn.

    Mirrors the opening prompt exactly in spirit: show the register via the
    example passage (gentle priming), state the original desire as a fact of
    the tale, present the recent pages + what the reader just added, then
    a short style fragment followed by the desire text itself. The model
    is expected to continue the prose from there (implying the next lines
    advance the named desire inside the living scene, without any explicit
    orders about shape, labels, or "must").
    """
    system = (
        "You are the narrator of an original story. You write in fresh, particular prose. "
        "You are concrete before you are atmospheric. Everything you write could only belong to this story."
    )

    # Same example passage for register priming (no "continue in the voice of X" commands)
    example = (
        "The wind off the river carried the smell of creosote and cold iron. A single streetlamp "
        "flickered above the loading dock, turning the wet planks the color of a bruise and then "
        "black again. Somewhere a chain swung and struck a stanchion with a dull, patient note.\n\n"
        "He had said he would leave the package in the third locker from the end. When the man in "
        "the threadbare overcoat opened the door, the small cardboard box was already there, and "
        "from inside it came a faint, rhythmic ticking that had not been mentioned in the letter."
    )

    user = (
        "Here is how such a story is written:\n\n"
        f"{example}\n\n"
        f"After the reader said this concrete thing must occur in the tale:\n\n\"{original_desire.strip()}\"\n\n"
        "The story so far:\n\n"
        f"{recent_narration.strip()}\n\n"
        "The reader adds:\n\n"
        f"\"{player_input.strip()}\"\n\n"
        "The rain arrived slantwise out of a sky the color of wet slate, each drop tapping its own small code against the warped shutters. Inside the room the single candle made the edges of things breathe.\n\n"
        f"{original_desire.strip()}"
    )
    return system, user
