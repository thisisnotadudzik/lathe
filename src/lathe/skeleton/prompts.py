"""
Minimal prompting for the Narrator.

Core idea: give a self-contained literary example that demonstrates the desired
register (particular, concrete, unhurried, original details). Present the player's
desire as the premise of a *new* story. End the prompt so the model's output *is*
the prose. The desire should feel like it belongs in the world being built, but
does not have to resolve immediately. Two developed paragraphs.

Gentle style priming + hyperparameters > direct orders.
"""

from __future__ import annotations


def build_opening_prompt(player_desire: str) -> tuple[str, str]:
    """Return (system, user) for the two-paragraph opening.

    The prompt uses a self-contained literary example to establish the target
    register (particular, concrete, original details, unhurried development).
    The desire is presented as the premise of a *new* story. The model is
    expected to generate two developed paragraphs that set a vivid, specific
    world in which the named desire has a natural place to begin unfolding
    (not necessarily resolve on the spot).
    """
    system = (
        "You are the narrator of an original story. You write in fresh, particular prose. "
        "You are concrete before you are atmospheric. Everything you write could only belong to this story. "
        "Invent details, places, and textures that feel unique to the tale at hand."
    )

    # A self-contained example of the desired length, density, and particularity.
    # It demonstrates two full paragraphs without rushing any central event.
    # The details are ordinary-yet-specific so they do not bleed into every new story.
    example = (
        "The orchard had not been pruned in a decade. Apple trees grew wild, their branches tangled "
        "with ropes of old ivy. Fallen fruit lay soft and buzzing with flies underfoot. At the center "
        "stood a stone well whose rope had rotted through years ago.\n\n"
        "Water rose cold from the depths when the bucket was lowered on a new cord. It tasted of leaves "
        "and iron. On the rim, something small and bright had lodged, half-hidden by moss."
    )

    # Present the desire as the premise. End the prompt so the model's generation
    # *is* the opening text in the established register. No extra scenes or commands.
    user = (
        "Here is how such a story opens:\n\n"
        f"{example}\n\n"
        f"The reader wants a story in which this occurs: \"{player_desire.strip()}\"\n\n"
        "Here is the opening of a new story in the same register where the above desire will begin to unfold over time:"
    )
    return system, user


def build_continuation_prompt(
    original_desire: str,
    recent_narration: str,
    player_input: str,
) -> tuple[str, str]:
    """Return (system, user) for a continuation turn.

    The example at the top re-establishes the register. The recent narration
    and the player's new contribution are then pasted directly as the living
    text of the story so far. The model continues in the same voice.
    The original desire remains a quiet fact of the world; it does not need
    to resolve immediately. Development can be unhurried.
    """
    system = (
        "You are the narrator of an original story. You write in fresh, particular prose. "
        "You are concrete before you are atmospheric. Everything you write could only belong to this story. "
        "Invent details, places, and textures that feel unique to the tale at hand."
    )

    # Use the *same* example as the opening prompt for consistency of register.
    example = (
        "The orchard had not been pruned in a decade. Apple trees grew wild, their branches tangled "
        "with ropes of old ivy. Fallen fruit lay soft and buzzing with flies underfoot. At the center "
        "stood a stone well whose rope had rotted through.\n\n"
        "A girl in a faded yellow dress lowered a bucket on a new cord. The water that came up was cold "
        "and tasted of leaves and iron. She drank, then set the bucket on the stones. Something small and "
        "bright had lodged in the bucket's rim, half-hidden by moss."
    )

    user = (
        "Here is how such a story is written:\n\n"
        f"{example}\n\n"
        "The story so far:\n\n"
        f"{recent_narration.strip()}\n\n"
        f"The reader adds this to the story: \"{player_input.strip()}\"\n\n"
        "Continue in the same register:"
    )
    return system, user
