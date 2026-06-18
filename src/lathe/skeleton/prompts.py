"""
Minimal prompting for the Narrator.

Core idea: give a self-contained literary example that demonstrates the desired
register (particular, concrete, unhurried, original details). Present the player's
desire as the premise of a *new* story. End the prompt so the model's output *is*
the prose. The desire should feel like it belongs in the world being built, but
does not have to resolve immediately. Two developed paragraphs.

Gentle style priming + hyperparameters > direct orders.

Milestone experiment (2026-06-13): tiny cue tweaks so the opening ends by creating
a moment that calls for player action/choice, and the immediate continuation shows
the concrete outcome of the player's specific words. These are deliberately small
and easily git-reverted if they degrade quality. See GAME_EVOLUTION_BRAINSTORM.md.
Current baseline before this tweak was already strong; protect it.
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
        "You are the narrator of an original story. You MUST write in the second person ('You did this...'). "
        "The protagonist is ALWAYS 'You' — never use any specific name for the main character or refer to 'the reader'. "
        "Stay strictly in second person. You are concrete before you are atmospheric. Everything you write could only belong to this story. "
        "Invent details, places, and textures that feel unique to the tale at hand. "
        "Write exclusively in English. Never use any Chinese, Japanese, Korean or other CJK characters."
    )

    # A self-contained example of the desired length, density, and particularity, in second person.
    # It demonstrates two full paragraphs without rushing any central event.
    # The details are ordinary-yet-specific so they do not bleed into every new story.
    example = (
        "You pushed open the heavy door of the abandoned cottage. The floorboards groaned under your boots. "
        "Dust swirled in the beams of light from the cracked windows. The air smelled of damp earth and old secrets.\n\n"
        "This had been your family's home before the sickness took them. Now only echoes remained, and a burning need to set things right."
    )

    # Present the desire as the premise. End the prompt so the model's generation
    # *is* the opening text in the established register. No extra scenes or commands.
    # Milestone target: the introduction (two paragraphs) should end in a situation
    # that clearly compels the player (You) to make a choice or take an action.
    # (Experimental tweak for milestone; revert the last sentence if it hurts quality.)
    user = (
        "Here is how such a story opens:\n\n"
        f"{example}\n\n"
        f"The player wants a story in which this occurs: \"{player_desire.strip()}\"\n\n"
        "Here is the opening of a new story in the same register where the above desire will begin to unfold over time. "
        "Write in the second person as 'You'. Produce exactly two developed paragraphs. End the second paragraph at a moment where the situation naturally compels You to make a specific choice or take an immediate action (an obstacle, a discovery with stakes, a threat, a decision point with visible consequences — not a vague 'destiny calls' or simply standing ready to keep walking). The player must have something concrete to respond to."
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
        "You are the narrator of an original story. You MUST write in the second person ('You did this...'). "
        "The protagonist is ALWAYS 'You' — never use any specific name for the main character or refer to 'the reader'. "
        "Stay strictly in second person. You are concrete before you are atmospheric. Everything you write could only belong to this story. "
        "Invent details, places, and textures that feel unique to the tale at hand. "
        "Write exclusively in English. Never use any Chinese, Japanese, Korean or other CJK characters."
    )

    # Use the *same* example as the opening prompt for consistency of register, in second person.
    example = (
        "You pushed open the heavy door of the abandoned cottage. The floorboards groaned under your boots. "
        "Dust swirled in the beams of light from the cracked windows. The air smelled of damp earth and old secrets.\n\n"
        "This had been your family's home before the sickness took them. Now only echoes remained, and a burning need to set things right."
    )

    user = (
        "Here is how such a story is written:\n\n"
        f"{example}\n\n"
        "The story so far:\n\n"
        f"{recent_narration.strip()}\n\n"
        f"The player does this: \"{player_input.strip()}\"\n\n"
        "Continue the story in the second person as 'You'. Show what concretely happens because of the player's specific action or choice (the outcome). After showing that direct result, end at a precise, playable moment that gives You an immediate, concrete reason to act or decide: a sudden obstacle blocks the way, a threat appears with clear stakes, a path forks with visible consequences, someone addresses You and awaits a reply, a discovery or clue must be acted on *right now*, or similar. Do not trail off into vague atmosphere, 'the weight of destiny presses upon your shoulders', or 'you continue walking' with nothing specific to engage. The player should feel a clear 'I need to X or Y will happen' hook."
    )
    return system, user


def build_proofread_prompt(
    original_desire: str,
    recent_narration: str,
    generated_text: str,
    *,
    plan: dict | None = None,
    current_beat: int | None = None,
    phase: str = "normal",
    judge_assessment: str | None = None,
) -> tuple[str, str]:
    """Return (system, user) for the Proofreader critic pass.

    Expanded for the 3-beat milestone: now also enforces Storyteller plan adherence,
    player agency within beats, proper beat structure (intro / trouble / resolution),
    and special conclusive quality for the epilogue. The Proofreader is the main
    guardian that the whole Storyteller + Narrator + Judge pipeline stays coherent
    and agency-preserving.
    """
    system = (
        "You are a careful proofreader and story editor for original fiction. "
        "You are concise, specific, and gentle. You only suggest changes for "
        "clear, objective problems. You preserve the author's voice, register, "
        "and intent. You do not rewrite for style or add new ideas. "
        "The text must be written exclusively in English; reject any Chinese, Japanese, Korean, or other CJK characters."
    )

    context = ""
    if original_desire:
        context += f"Original player desire (keep in mind for consistency):\n{original_desire.strip()}\n\n"
    if recent_narration:
        context += f"Story so far (for flow and continuity checks):\n{recent_narration.strip()}\n\n"

    user = (
        f"{context}"
        "Generated text to review:\n\n"
        f"{generated_text.strip()}\n\n"
        "You are ONLY the proofreader. Do not write any new story text or continue the narrative. Your ONLY output must be in this exact format, nothing else:\n\n"
        "APPROVED\n\n"
        "or\n\n"
        "ISSUES:\n"
        "- 1. [specific problem, quote the exact bad sentence, e.g. 'The text uses \"the reader\" or \"Kieran\" instead of \"You\", and there is no dragon or fighting despite the desire.']\n"
        "- 2. [e.g. 'The sentence \"你好 dragon\" contains Chinese characters which are forbidden.']\n"
        "SUGGESTED REVISION:\n"
        "[the FULL revised version of the generated text ONLY, with fixes applied, same voice and length]\n\n"
        "Be a strict, pedantic critic. Do not approve if there are ANY issues. Quote evidence. The protagonist MUST be addressed as 'You' throughout — any name like 'Kieran' for the main character or 'the reader' (or third-person 'he'/'the hero') is an error. Stay in second person. Normal English capitalization applies ('You opened the door. Then you saw the dragon. It roared at you.'). Only flag casing if it creates an obvious break (e.g. sentence-start 'you' after a period that should be 'You', or inconsistent voice). The desire (e.g. fighting a dragon) must be present and advanced in the text.\n"
        "Entity memory (prepended above) is the source of truth: for every significant entity mention in the generated text, confirm it aligns to a known memory ID by semantics without contradictions or new facts that erase prior ones. Flag unresolved mentions or violations of the 'You'-only player rule.\n"
        "The text must contain ONLY English characters and punctuation. Any Chinese, Japanese, Korean or other CJK characters (even a single one) are a hard error — quote the exact sentence containing them and require their complete removal (and any surrounding broken text) in the SUGGESTED REVISION. Do not approve until the text is 100% English.\n"
        "Your response must be EXACTLY in the APPROVED or ISSUES/SUGGESTED REVISION format. Do not output anything else, no explanations outside the format, and absolutely no CJK characters in your entire response.\n"
    )

    # Milestone: Storyteller 3-beat structure + Judge-informed epilogue enforcement
    if plan and current_beat is not None:
        plan_text = "\n".join(f"BEAT {i+1}: {b}" for i, b in enumerate(plan.get("beats", [])))
        user += (
            f"\n\nSTORYTELLER PLAN (you must enforce this):\n{plan_text}\n"
            f"CURRENT BEAT: {current_beat}\n"
            "STORY STRUCTURE CHECK: The generated text MUST follow the Storyteller's assigned content for this exact beat. "
            "It must introduce the right entities in beat 1, present a real obstacle in beat 2, and set up a decisive curtain-drop action in beat 3. "
            "Previous player actions must visibly affect the current situation and the nature of the trouble or resolution. "
            "Do not approve if the text ignores the plan, removes agency, or fails to leave the player with a clear decision point appropriate to the beat."
        )
        # Agency hook requirement only applies to the three playable beats, never the epilogue.
        user += (
            "\nCRITICAL AGENCY CHECK: The text must end by placing the player in a concrete, actionable situation that demands an immediate response or decision (sudden obstacle or threat with stakes, choice between visible paths/consequences, NPC directly engaging You, discovery that must be acted on now, etc.). Vague closers such as 'the weight of destiny presses upon your shoulders', 'you feel purpose', or simply walking onward with no specific hook to engage are failures — they leave the player with nothing better than 'keep walking'. If the ending lacks a clear 'what will You do right now?' beat, flag it with a quote of the weak closer and require the SUGGESTED REVISION to insert a tangible, playable hook while preserving voice and length. Do not approve until this is fixed."
        )

    if phase == "epilogue" and judge_assessment:
        user += (
            f"\n\nJUDGE ASSESSMENT:\n{judge_assessment}\n"
            "EPILOGUE QUALITY CHECK: This text must be a conclusive, satisfying Game Over. No open questions, no 'the adventure continues'. "
            "The desire is resolved with interesting consequences/cost that match the Judge's performance review (heroic play -> more triumphant or noble end; poor/cowardly play -> cost, irony, or melancholic result). "
            "Tone must match the recommended EPILOGUE_TONE. Be definitive and emotionally resonant. Flag any failure to be conclusive or to reflect the player's actual performance.\n"
            "EPILOGUE CLOSER RULE: This is the final text. It must feel ended. Do NOT require or insert any 'what will you do next' hook or actionable decision point for the player — the story is over."
        )

    return system, user


def build_editor_prompt(
    original_desire: str,
    recent_narration: str,
    current_text: str,
    proof_notes: str,
    player_input: str | None = None,
    *,
    plan: dict | None = None,
    current_beat: int | None = None,
    phase: str = "normal",
    judge_assessment: str | None = None,
) -> tuple[str, str]:
    """Editor takes Proofreader notes and produces an edited version or requests rewrite guidance.

    Now receives plan/beat/phase so it can better apply structure and epilogue fixes
    when the Proofreader has flagged plan violations or epilogue quality issues.
    """
    system = (
        "You are a precise story editor. Apply only the fixes requested in the notes. "
        "Preserve the original voice and length. Output only the revised text. "
        "If the notes mention violations of the Storyteller plan or epilogue requirements, "
        "make the minimal changes needed to bring the text into compliance while keeping the voice. "
        "If notes mention CJK characters, remove them completely and rewrite the affected text in English."
    )

    context = f"Desire: {original_desire}\nRecent: {recent_narration}\n"
    if player_input:
        context += f"Player action: {player_input}\n"
    if plan and current_beat is not None:
        plan_text = "\n".join(f"BEAT {i+1}: {b}" for i, b in enumerate(plan.get("beats", [])))
        context += f"STORYTELLER PLAN - CURRENT BEAT {current_beat}:\n{plan_text}\n"
    if phase == "epilogue" and judge_assessment:
        context += f"JUDGE ASSESSMENT (epilogue must reflect this):\n{judge_assessment}\n"

    user = (
        f"{context}"
        f"Current text:\n{current_text}\n\n"
        f"Proofreader notes:\n{proof_notes}\n\n"
        "Produce the edited text (apply the notes minimally):"
    )
    return system, user


def build_extract_entities_prompt(text: str, desire: str = "") -> tuple[str, str]:
    """Light prompt to extract entities (characters, objects, key concepts like 'dragon') and their facts from text + desire.
    Used to keep the EntityTracker accurate and up-to-date for the Proofreader.
    Output format: one line per entity
    ENTITY: normalized name | FACTS: short facts or description
    """
    system = "You are a precise entity extractor for stories. List only significant entities from the provided text and desire. Be concise and factual."

    user = (
        f"Desire context: {desire}\n\n"
        f"Text: {text}\n\n"
        "Extract key entities (e.g. people, creatures like dragons, objects, the player 'You'). For each, output exactly one line in this format:\n"
        "ENTITY: Dragon | FACTS: A creature the protagonist wants to fight. The desire centers on battling it.\n"
        "ENTITY: You | FACTS: The player/protagonist, addressed in second person.\n"
        "Only output the ENTITY lines, nothing else. If no clear entities, output nothing."
    )
    return system, user


def build_entity_resolution_prompt(
    current_entities: list[dict],
    new_text: str,
    desire: str = "",
) -> tuple[str, str]:
    """
    LLM-driven entity resolution / coreference pass (the heart of robust abstract tracking).

    Philosophy: "AI for everything". Do not key or match on names/strings in code.
    Give the LLM the prior abstract memory (opaque IDs + rich descriptions + facts + observed mentions)
    plus the new text + desire. Ask it to semantically match mentions in the text to memory entries
    (by role, description, desire context, story logic -- e.g. "the wyrm", "the scaled terror",
    and prior "dragon" entry are the same if context fits).

    Handles aliases, "the beast", deception (surface claim vs underlying identity), "You"/"Kieran"/"reader"
    all mapping to the canonical player, and desire entities (dragon) being carried forward.

    Output is a full reconciled memory in a strict, easily parsed line format.
    The caller (Narrator) replaces its entity list with the parsed result (with safety to ensure "player").

    This pass runs on finalized (post-edit) text and also early on the raw desire string to seed
    expected entities (e.g. dragon) before generation so Proofreader/Editor can enforce presence.
    """
    system = (
        "You are an expert entity resolution and coreference system for ongoing fiction. "
        "Your only job is to maintain a stable, abstract memory of entities across turns. "
        "Match mentions to memory by deep semantics, role in the desire, and descriptive fit -- "
        "never by exact surface strings or names. This is the 'AI for everything' approach: "
        "you perform the hard coreference, aliasing, and identity work that brittle code cannot. "
        "IDs are internal opaque handles only; they must never appear in the story text itself. "
        "The player entity (always id='player') is special and must be preserved."
    )

    # Serialize prior memory compactly for the prompt (no code-level name keys).
    if current_entities:
        mem_lines = []
        for e in current_entities:
            eid = str(e.get("id", "e?"))
            desc = str(e.get("description", "")).strip()
            facts = e.get("facts", [])
            if isinstance(facts, (list, tuple)):
                facts_str = "; ".join(str(f).strip() for f in facts if str(f).strip())
            else:
                facts_str = str(facts).strip()
            ments = e.get("mentions", [])
            if isinstance(ments, (list, tuple)):
                ments_str = ", ".join(str(m).strip() for m in ments if str(m).strip())
            else:
                ments_str = str(ments).strip()
            mem_lines.append(
                f"ID: {eid} | DESC: {desc} | FACTS: {facts_str} | MENTIONS: {ments_str}"
            )
        mem_block = "\n".join(mem_lines)
    else:
        mem_block = "(memory is empty; seed from desire and this text)"

    user = (
        f"Desire context: {desire}\n\n"
        f"CURRENT MEMORY (abstract entities -- match semantically, do not rely on names):\n{mem_block}\n\n"
        f"NEW TEXT (or desire seed text):\n{new_text}\n\n"
        "Reconcile entities referenced or strongly implied in the NEW TEXT with CURRENT MEMORY.\n"
        "Rules:\n"
        "- id 'player' is canonical for the protagonist/reader character. Map EVERY reference to the main actor "
        "  ('You', 'you', 'the hero', 'the adventurer', or even mistaken names like 'Kieran' or 'the reader') to id=player. "
        "  Its DESC must emphasize: always narrated in second person as 'You' (or 'you' in normal sentence flow); never a proper name or 'the reader'. The rule is strict second person only — no names, no 'the reader', no third person for the protagonist.\n"
        "- **Desire entities (critical)**: If the desire or text centers on interacting with a key thing (e.g. 'fight a dragon', a lock that must be opened, a creature or person), always ensure a distinct entity entry for it with a short role ID like 'dragon' or 'beast'. Explicitly link its DESC to the player's goal from the desire. Extract it even on the initial desire-only seed text so the editing agents see it in memory and can enforce its presence.\n"
        "- Match by meaning and story role: 'the great red beast' or 'the wyrm' in a dragon-desire context matches the prior dragon entity. "
        "  'the cloaked stranger' matches a prior 'E2' if descriptions/roles align.\n"
        "- On match: extend FACTS with any new true information; append novel surface MENTIONS; refine DESC only to make it more accurate while keeping prior info.\n"
        "- On no good match: invent a short stable internal ID (prefer descriptive like 'dragon', 'blacksmith', 'cave-mouth' or 'e3'; IDs are never story content).\n"
        "- Never drop prior facts or mentions. Accumulate.\n"
        "- Output ONLY the reconciled memory as lines in this exact format (one entity per line). No other text, no headers, no explanations:\n"
        "ID: player | DESC: The protagonist. Always narrated exclusively in the second person as 'You' (or 'you'). The player whose concrete desires and choices drive the story. Never assign any proper name or refer to as 'the reader'. | FACTS: wants to fight a dragon; carrying a torch | MENTIONS: You, you, the adventurer\n"
        "ID: dragon | DESC: A fierce red dragon the protagonist seeks to confront. | FACTS: guards a hoard; breathes fire; ancient and cunning | MENTIONS: the dragon, the wyrm, the beast, Skarath\n"
        "If the text has no significant entities, output nothing after the rules."
    )
    return system, user


def build_storyteller_prompt(player_desire: str) -> tuple[str, str]:
    """Storyteller designs a tight 3-beat arc upfront.

    The *core job* is to work out a high-level, concrete path by which the player's
    specific wish can be pursued and ultimately realized (or transformed at a cost,
    with an interesting twist, partial success, etc.). The three beats are progressive
    stages on that path to the wish. The plan must be specific to *this desire* so that
    the Narrator writing each beat has a clear "how is the player going to get (a version of)
    what they want?" thread to follow. Player choices shape how the path unfolds.

    The plan is high-level skeleton only. It must leave real room for player agency
    and for the actual events in beats 2 and 3 to be shaped by what the player does
    in prior beats. Output is strictly structured for parsing.
    """
    system = (
        "You are the Storyteller. Your primary job is to sketch a satisfying dramatic arc "
        "whose *purpose* is to let the player pursue and achieve (a version of, or a meaningful "
        "transformation of) their concrete desire. Do not produce a generic adventure. "
        "Invent the key 'mechanism', stakes, entities, or situation through which *this specific wish* "
        "can become real. The beats are stations on the road to the wish. "
        "The trouble and resolution must feel like complications and turning points on the way to "
        "the player getting what they asked for. Allow the player's choices and style to determine "
        "the flavor, cost, and exact shape of the outcome. Keep the plan high-level; do not write prose. "
        "Never railroad the player. "
        "Write plans exclusively in English. Never use any Chinese, Japanese, Korean or other CJK characters."
    )

    user = (
        f"The player wants a story in which this occurs: \"{player_desire.strip()}\"\n\n"
        "Create a 3-beat plan whose *entire point* is working out a coherent, playable path by which the player can get (a version of / at a cost / with a twist on) their wish. "
        "Make every beat description specific to the desire and the 'how' of its fulfillment. "
        "Output ONLY in this exact format, nothing else:\n\n"
        "BEAT 1: The opening situation that makes the wish tangible and first actionable. Introduce the key entities, place, object, person, or condition that will let the player pursue this desire. Give the player a natural, innocuous first action opportunity (examine something, speak to someone, accept a small task, cross a threshold, etc.) that puts them in contact with the means or stakes of their wish.\n\n"
        "BEAT 2: The first major test or interference on the path to the wish. A concrete obstacle, rival, cost, or complication appears that threatens progress toward the desire or forces the player to choose *how* they will pursue it. The exact form of the trouble should be able to shift based on what the player actually did (or failed to do, or how they behaved) in Beat 1. Overcoming or navigating this should clearly move the player closer to (or change the terms of) realizing the wish.\n\n"
        "BEAT 3: The decisive, story-closing action the player will take in this beat that settles the fate of the wish. Describe what kind of curtain-drop move by the player (bold strike, clever bargain, sacrifice, stealth, alliance, refusal, mercy, etc.) can produce meaningfully different outcomes (triumph with visible cost, bittersweet success, ironic transformation of the desire, dignified failure that still honors the attempt, quiet acceptance, etc.). The desire must be centrally addressed by the end of the arc.\n\n"
        "Example format for a dragon desire:\n"
        "BEAT 1: ...\n\n"
        "BEAT 2: ...\n\n"
        "BEAT 3: ..."
    )
    return system, user


def build_adaptive_beat_plan_prompt(
    beat_number: int,
    player_desire: str,
    history_so_far: str,
    actions_taken: list[str],
) -> tuple[str, str]:
    """Adaptive (re-)planning for a specific upcoming beat, now that real player actions are known.

    Called before beats 2 and 3. The Storyteller is given everything that has actually
    happened (including the player's concrete choices) and is asked to produce a focused
    description for *this* beat that continues to work out a coherent path toward the
    player getting (a version of) their wish, incorporating what the player has already done.
    """
    system = (
        "You are the Storyteller. Your primary job is to keep working out a satisfying dramatic "
        "arc whose purpose is to let the player pursue and achieve (a version of, or a meaningful "
        "transformation of) their original concrete desire, *taking into account what the player "
        "has actually done so far*. Previous player actions are fair game and should visibly shape "
        "the remaining road to the wish (what the trouble looks like, what resources or complications "
        "now exist, what a successful or interesting decisive action would be). "
        "Do not railroad. Output only the requested BEAT line. "
        "Write exclusively in English. Never use any Chinese, Japanese, Korean or other CJK characters."
    )

    actions_block = ""
    if actions_taken:
        actions_block = "Player actions taken so far:\n" + "\n".join(
            f"- Beat {i}: {a}" for i, a in enumerate(actions_taken, 1)
        ) + "\n\n"

    user = (
        f"Original player desire (the wish the whole arc must work toward):\n\"{player_desire.strip()}\"\n\n"
        f"What has actually happened in the story up to now (prior beats + narration):\n{history_so_far.strip()}\n\n"
        f"{actions_block}"
        f"Provide the high-level description ONLY for the *upcoming* BEAT {beat_number}. "
        "Continue the path toward the player's wish, shaped by the actual events and choices above. "
        "Output exactly one line in this format and nothing else:\n\n"
        f"BEAT {beat_number}: [specific, wish-centered description for this beat that incorporates prior player actions and keeps a coherent route to fulfillment of (a version of) the desire]\n"
    )
    return system, user


def build_plan_proofread_prompt(player_desire: str, plan: dict) -> tuple[str, str]:
    """Proofreader for the Storyteller's initial 3-beat plan.

    Checks that the player's desire is achievable within the proposed plan.
    The plan must leave a plausible path for the desire to be fulfilled
    (or meaningfully engaged with at cost/twist) via player actions.
    """
    plan_text = "\n".join(f"BEAT {i+1}: {b}" for i, b in enumerate(plan.get("beats", [])))
    system = (
        "You are a careful proofreader and story structure critic. "
        "You are concise, specific, and objective. Your job is to ensure that "
        "the Storyteller's plan actually makes the player's desire achievable. "
        "If the plan makes the goal impossible or ignores key elements of the desire, "
        "you must require a fix. "
        "Plans must be written exclusively in English; any Chinese, Japanese, Korean or other CJK characters are errors."
    )
    user = (
        f"Player desire: \"{player_desire.strip()}\"\n\n"
        f"Storyteller's proposed plan:\n{plan_text}\n\n"
        "Does this plan allow the player a realistic opportunity to achieve (a version of, "
        "or a satisfying transformation/cost of) their desire through the three beats and their own actions? "
        "The beats must introduce the right elements and stakes so that player choices can affect "
        "progress toward the goal.\n\n"
        "The plan text must be entirely in English. Any CJK characters are a hard error.\n\n"
        "Your entire output must be in English only, no CJK anywhere in your response.\n\n"
        "Output ONLY in this format:\n\n"
        "APPROVED\n\n"
        "or\n\n"
        "ISSUES:\n"
        "- 1. [exact problem: how the plan precludes or ignores the desire]\n"
        "SUGGESTED REVISION:\n"
        "BEAT 1: [full revised text keeping structure but fixing achievability]\n\n"
        "BEAT 2: ...\n\n"
        "BEAT 3: ...\n"
    )
    return system, user


def build_plan_editor_prompt(player_desire: str, plan: dict, proof_notes: str) -> tuple[str, str]:
    """Editor applies proofreader notes to produce a revised plan that makes the desire achievable."""
    plan_text = "\n".join(f"BEAT {i+1}: {b}" for i, b in enumerate(plan.get("beats", [])))
    system = (
        "You are a precise plan editor. Revise the plan according to the proofreader's notes "
        "so that the player's desire becomes achievable within the 3-beat structure. "
        "Preserve the high-level shape (entities in 1, obstacle in 2, decisive resolution in 3) "
        "but adjust content as needed. Output only the BEAT format in English. "
        "If notes mention CJK characters, remove them and rewrite the affected beats in English. "
        "Your output must contain no CJK characters at all."
    )
    user = (
        f"Desire: {player_desire}\n\n"
        f"Current plan:\n{plan_text}\n\n"
        f"Proofreader notes:\n{proof_notes}\n\n"
        "Output the revised plan in exactly this format (nothing else):\n\n"
        "BEAT 1: ...\n\nBEAT 2: ...\n\nBEAT 3: ...\n"
    )
    return system, user


def build_judge_prompt(
    player_desire: str,
    full_transcript: str,
    plan: dict,
) -> tuple[str, str]:
    """Judge reviews the complete play session and gives a subjective performance assessment.

    This assessment directly informs the epilogue's tone and consequences.
    The Judge is deliberately subjective: style, heroism, cleverness, engagement, and
    whether the player's responses *improved* the story matter more than 'winning'.
    """
    plan_text = "\n".join(f"BEAT {i+1}: {b}" for i, b in enumerate(plan.get("beats", [])))

    system = (
        "You are the Judge. You are fair but opinionated and literary. You evaluate the player's "
        "performance across the entire short story based on their desire and the three actions they took. "
        "Focus on whether their choices added drama, wit, courage, recklessness, cowardice, or cleverness. "
        "A stylish heroic death or interesting failure can be 'better play' than a dull mechanical success. "
        "Your assessment will be given to the Narrator to shape a satisfying epilogue."
    )

    user = (
        f"Original desire: {player_desire}\n\n"
        f"STORYTELLER PLAN:\n{plan_text}\n\n"
        f"FULL TRANSCRIPT (desire + all narration beats + the three player actions):\n{full_transcript}\n\n"
        "CRITICAL GROUNDING RULE: All facts in your ASSESSMENT and CONSEQUENCES (including costs, lost items, reputation, relationships, or twists) must be derived only from entities, objects, events, and details that appear in the STORYTELLER PLAN or FULL TRANSCRIPT above. If the transcript never mentions the player owning a memento, ring, or family heirloom, you must not claim one was lost. The central object in a hammer-retrieval plan is the blacksmith's hammer; use real elements from the provided text.\n\n"
        "Deliver your judgment in this exact format, nothing before or after:\n\n"
        "ASSESSMENT: [2-4 sentences. Be specific about the player's style and choices. Did they engage the beats with personality? Did their actions make the story more interesting or surprising? Heroic, clever, reckless, passive, etc.?]\n\n"
        "EPILOGUE_TONE: [one word or short phrase: triumphant, bittersweet, tragic, ironic, redemptive, melancholic, darkly comic, etc.]\n\n"
        "CONSEQUENCES: [1-2 sentences describing how the desire ultimately resolves, with appropriate cost, reward, or twist based on the player's performance. Ground EVERY element of the consequences (including any 'cost' or lost item) strictly in entities, objects, locations, or events that are explicitly present in the FULL TRANSCRIPT or STORYTELLER PLAN provided above. NEVER invent new personal possessions, family heirlooms, mementos, or objects for the player that do not appear in the transcript/plan. Example style (do not copy literally): 'The dragon was slain but the blacksmith's hammer was lost forever in the hoard, and the village now tells stories of the outsider who paid a heavy price.' or 'The player charmed the dragon and they share the hoard, but the village never trusts them again.' or 'Fleeing in terror, the player survives but is forever known as the coward who let the dragon win.' The desire is fulfilled in spirit, but the outcome reflects how well or poorly the player 'played'.]\n"
    )
    return system, user


def build_epilogue_prompt(
    player_desire: str,
    judge_assessment: str,
    full_history: str,
) -> tuple[str, str]:
    """Final conclusive epilogue after the three beats and the Judge's verdict.

    Must feel like 'Game Over' -- satisfying, closed, no loose threads, even if the
    result is not what the player hoped. The tone and consequences come from the Judge.
    """
    system = (
        "You are the narrator writing the final epilogue. This is the end of the story. "
        "It must be conclusive, emotionally satisfying, and feel like the book is closing. "
        "Incorporate the Judge's assessment of the player's performance. The original desire "
        "is resolved, but usually with interesting cost, twist, or consequence that reflects "
        "how the player conducted themselves. Write in the same second-person 'You' register. "
        "End with a clear 'Game Over' sense."
    )

    user = (
        f"Original desire: {player_desire}\n\n"
        f"JUDGE ASSESSMENT (use this to set tone and consequences):\n{judge_assessment}\n\n"
        f"WHAT HAPPENED (the full beats and the player's three actions):\n{full_history}\n\n"
        "CRITICAL: Ground every specific detail in the epilogue (especially any cost, lost item, relationship, reputation, or twist) in objects, entities, and events that actually appear in WHAT HAPPENED or the desire. Do not invent new personal heirlooms, mementos, or belongings for the player. If the story was about retrieving a blacksmith's hammer, any lost item should be that hammer or something else mentioned, not a sudden 'family ring'.\n\n"
        "Write the epilogue (two or three paragraphs). Make it the definitive ending. "
        "Show the final result of the player's choices across the three beats. "
        "Resolve the desire with the flavor the Judge described. Be conclusive. "
        "No new adventures, no 'to be continued'. End on a strong, curtain-dropping image or realization."
    )
    return system, user
