"""
Narrator + multi-agent milestone system.

Core: the Storyteller (given the player's desire) designs a 3-beat arc upfront.
- Beat 1: Entities introduced + innocuous entry action.
- Beat 2: Trouble / obstacle requiring decisive action.
- Beat 3: Resolution with curtain-dropping final player action (victory, cost, calm, etc.).

The (main) Narrator writes the actual prose for each beat, incorporating the player's
previous actions so that agency matters. After the three player actions + beats,
a Judge reviews the full play session (highly subjective: did the player's choices
improve the story? heroism vs. style vs. cowardice, puzzle-solving, engagement).
The Judge's assessment (performance summary + recommended tone + consequences)
is fed to the Narrator for a conclusive epilogue that resolves the desire with
appropriate cost or reward and ends the game satisfyingly ("Game Over").

Proofreader (greatly expanded role) now enforces:
- Storyteller plan coherence and fidelity (at every beat).
- Real player agency within the skeleton.
- Each beat text follows its assigned structure.
- Epilogue is conclusive, reflects the Judge, and fulfills the desire interestingly.

All hard creative and judgment work is delegated to LLM agents ("AI for everything").
Editing loop (Proofreader notes -> Editor) is used for beat text and for the epilogue.
Entity memory continues to support consistency.

The old freeform two-paragraph opening + continuations are retained for tests and
backward compatibility but the primary path for the milestone is the 3-beat structure.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..llm import LLMClient, GenerationParams
from .prompts import (
    build_opening_prompt,
    build_continuation_prompt,
    build_proofread_prompt,
    build_editor_prompt,
    build_entity_resolution_prompt,
    build_storyteller_prompt,
    build_adaptive_beat_plan_prompt,
    build_plan_proofread_prompt,
    build_plan_editor_prompt,
    build_judge_prompt,
    build_epilogue_prompt,
)


def _strip_leakage(text: str) -> str:
    if not text:
        return ""
    t = text.strip()

    # Obvious chain-of-thought / tag leakage that survives even on abliterated
    t = re.sub(r'(?is)<think>.*?</think>', '', t)
    t = re.sub(r'<[^>]+>', '', t)
    t = re.sub(r'\\boxed\{[^}]*\}', '', t)
    t = re.sub(r'\\[a-zA-Z]+\{[^}]*\}', '', t)
    t = re.sub(r'\\[a-zA-Z]+', '', t)
    t = re.sub(r'\$\$.*?\$\$', '', t, flags=re.DOTALL)
    t = re.sub(r'\$.*?\$', '', t)

    for prefix in (
        "here are the two paragraphs:",
        "two paragraphs:",
        "opening:",
        "the story opens:",
        "paragraph 1:",
        "paragraph 2:",
        "first paragraph:",
        "second paragraph:",
        "output:",
        "response:",
    ):
        if t.lower().startswith(prefix):
            t = t[len(prefix):].strip().lstrip(": ").strip()

    # Drop rare CJK meta lines and aggressively strip any CJK characters (last-resort safety net;
    # the proofreader is the primary enforcer and must criticize them).
    def _has_cjk(s: str) -> bool:
        return bool(re.search(r'[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]', s))
    lines = [ln for ln in t.splitlines() if not _has_cjk(ln)]
    t = "\n".join(lines).strip()

    # Remove any remaining CJK chars (in case of inline leakage in English lines)
    t = re.sub(r'[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]', '', t)

    return t.strip()


def _ensure_two_paragraphs(text: str) -> str:
    """Force the opening into two paragraphs.

    Strategy is structural hygiene only: split on blank lines, take first two
    substantial blocks. If only one block, split gently at a sentence boundary
    (never mid-thought, never content rewrite).
    """
    t = _strip_leakage(text)
    if not t:
        # Last resort only. No game fiction content here. Return empty to avoid hardcoding.
        return ""

    t = re.sub(r'\r\n?', '\n', t)
    blocks = [b.strip() for b in re.split(r'\n\s*\n+', t) if b.strip()]

    if len(blocks) >= 2:
        p1, p2 = blocks[0], blocks[1]
    else:
        s = blocks[0] if blocks else t
        match = re.search(r'([.!?])\s+', s[60:180])
        if match:
            cut = 60 + match.end()
            p1 = s[:cut].strip()
            p2 = s[cut:].strip()
            if not p1.endswith(('.', '!', '?')):
                p1 += '.'
        else:
            mid = len(s) // 2
            space = s.rfind(' ', mid - 30, mid + 30)
            if space > 40:
                p1 = s[:space].strip()
                p2 = s[space:].strip()
            else:
                p1 = s[: len(s) // 2].strip()
                p2 = s[len(s) // 2 :].strip()
            if not p1.endswith(('.', '!', '?')):
                p1 = p1.rstrip(' ,;:—–-') + '.'
    p1 = p1.strip()
    p2 = p2.strip()
    if p1 and not p1.endswith(('.', '!', '?')):
        p1 = p1.rstrip(' ,;:—–-') + '.'
    if p2 and not p2.endswith(('.', '!', '?')):
        p2 = p2.rstrip(' ,;:—–-') + '.'

    result = f"{p1}\n\n{p2}"
    return _enforce_protagonist_you(result)


def _clean_continuation(text: str) -> str:
    t = _strip_leakage(text).strip()
    if not t:
        # Last resort only. No game fiction content here. Return empty to avoid hardcoding.
        return ""
    t = re.sub(r'\n{3,}', '\n\n', t)
    if not t.endswith(('.', '!', '?')):
        t = t.rstrip(' ,;:—–-') + '.'
    t = _enforce_protagonist_you(t)
    return t


def _enforce_protagonist_you(text: str) -> str:
    """Light second-person hygiene for the protagonist.
    - Ensures 'You' is capitalized at the start of the text or after sentence-ending punctuation.
      This catches common model slips like "The door opened. you stepped through."
      (which should be "... You stepped through.")
    - Does *not* force every mid-sentence 'you' or 'your' to title case.
      Natural flow uses lowercase "you" and "your" in the middle of sentences, exactly as in the priming example.
    - The core rule (enforced more strongly in prompts + Proofreader) is: stay in second person;
      never name the protagonist, never call it 'the reader', 'he', 'the hero', etc.
    Applied to finalized cleaned text.
    """
    if not text:
        return text
    t = text
    # Capitalize "you" that starts the whole string or follows . ! ? + whitespace.
    t = re.sub(r'^you\b', 'You', t)
    t = re.sub(r'([.!?]\s+)you\b', r'\1You', t)
    # Do not touch "your", and do not globally upper "you" — that would produce unnatural "at You." mid-sentence.
    return t


@dataclass
class Narrator:
    client: LLMClient
    proof_client: LLMClient | None = None  # small/fast for Proofreader (e.g. Q2_K/IQ)
    edit_client: LLMClient | None = None   # for Editor
    params: GenerationParams = field(
        default_factory=lambda: GenerationParams(
            temperature=0.93, max_tokens=380, repeat_penalty=1.05, top_p=0.92, top_k=64
        )
    )
    log_prompts: bool = False
    debug: bool = True  # when True, logs *all* agent interactions (Storyteller, Judge, Narrator beats, every Proofreader/Editor round, entity resolution, epilogue, etc.) with full prompts + response previews. Use --log-prompts for even more (full raw prompt rendering via render_prompt). On by default.
    max_edit_rounds: int = 3  # prevent infinite Proofreader-Editor loops
    # Abstract entity memory (per "AI for everything" + user redesign request).
    # List of dicts, no name keys. Each: {"id": "player"|"dragon"|..., "description": str,
    # "facts": list[str], "mentions": list[str]}. IDs are internal opaque handles only.
    # The LLM resolution pass does all coreference/alias/deception matching semantically.
    # Player entity (id="player") is always present and enforces second-person "You".
    # Seeded from desire early (so editing phase knows e.g. "dragon" must appear); reconciled
    # post-edit on finalized text. Provided to Proofreader/Editor for contradiction/POV checks.
    entities: list[dict] = field(default_factory=list)

    # New agents for the 3-beat milestone (use small/fast models via --storyteller-model / --judge-model).
    storyteller_client: LLMClient | None = None
    judge_client: LLMClient | None = None

    # Populated by plan_story().
    story_plan: dict | None = None
    # Populated by judge_performance() before epilogue.
    judge_assessment: str | None = None

    def _generate(self, system: str, user: str, **override) -> str:
        p = GenerationParams(
            temperature=override.get("temperature", self.params.temperature),
            max_tokens=override.get("max_tokens", self.params.max_tokens),
            top_p=override.get("top_p", self.params.top_p),
            repeat_penalty=override.get("repeat_penalty", self.params.repeat_penalty),
            top_k=override.get("top_k", self.params.top_k),
        )
        if self.log_prompts or self.debug:
            from ..llm import render_prompt
            print(f"[DEBUG NARRATOR PROMPT] {render_prompt(system, user, p)}")
        raw = self.client.generate(system, user, p).strip()
        if self.debug:
            print(f"[DEBUG NARRATOR] Response (len={len(raw)}): {raw[:400]}{'...' if len(raw) > 400 else ''}")
        return raw

    def _call_client(self, client: LLMClient, system: str, user: str, params: GenerationParams, label: str) -> str:
        """Call any client (Proofreader, Editor, Storyteller, Judge, etc.).
        Prompts are printed only on debug/log_prompts.
        Responses for model "conversations" (sub-agents) are always printed with a label
        so the TUI _TuiSplitWriter routes them exclusively to BACKSTAGE (even with debug=False).
        This keeps LIVE clean (just player inputs + final narrator/epilogue text) while
        still surfacing the agent dialogue in the right pane without overloading it.
        """
        if self.log_prompts or self.debug:
            from ..llm import render_prompt
            print(f"[DEBUG {label} PROMPT]\n{render_prompt(system, user, params)}")
        raw = client.generate(system, user, params).strip()
        # Always emit responses for the inter-model conversations (sub-agents) so they reliably
        # go to BACKSTAGE via the TUI split (keywords + [DEBUG] tag). This happens debug or no.
        # Main narrator raw responses (pre-edit) only on debug.
        if self.debug or label in ("STORYTELLER", "JUDGE", "PROOFREADER", "EDITOR", "PLAN_PROOFREADER", "PLAN_EDITOR", "STORYTELLER_ADAPTIVE", "ENTITY_RESOLUTION"):
            print(f"[DEBUG {label}] Response (len={len(raw)}): {raw[:400]}{'...' if len(raw) > 400 else ''}")
        return raw

    def _log_debug(self, label: str, msg: str):
        """Convenience for additional high-level debug statements under the debug flag."""
        if self.debug:
            print(f"[DEBUG {label}] {msg}")

    def _proofread(
        self,
        original_desire: str,
        recent_narration: str,
        generated_text: str,
    ) -> str:
        """Light post-generation critic pass (Narrator + Proofreader experiment).

        Gives the proofreader desire + recent context + the just-generated text.
        Asks it to catch the kinds of issues the user reported (e.g. "man"
        later called "sister") plus flow, engagement, etc.

        Returns the (lightly) revised text if the proofreader suggested fixes,
        otherwise returns the original. This is deliberately conservative so
        it doesn't over-edit or change voice.

        Fully reversible: comment out the calls in generate_* to disable.
        """
        system, user = build_proofread_prompt(
            original_desire, recent_narration, generated_text
        )
        review = self._generate(system, user, max_tokens=300, temperature=0.6).strip()

        if not review or review.lower().startswith("no changes"):
            return generated_text

        # Proofreader returned something; assume it's the revised text (or a
        # note + revised). For this lightweight pass we take the whole response
        # as the candidate revised block and let the normal post-process clean it.
        return review

    def _do_editing_phase(
        self,
        raw_text: str,
        desire: str,
        recent: str,
        player_input: str | None = None,
        *,
        plan: dict | None = None,
        current_beat: int | None = None,
        phase: str = "normal",
        judge_assessment: str | None = None,
    ) -> str:
        """Full Proofreader -> Editor loop.

        Expanded for the 3-beat + Judge + epilogue milestone. The Proofreader now also
        receives the Storyteller plan + current beat (or epilogue phase + judge assessment)
        so it can enforce structural fidelity, agency within the beats, and conclusive
        quality for the final epilogue.
        """
        text = raw_text

        # For the final epilogue we want the highest-quality model (the main narrator client)
        # doing the proofing/editing rather than the small/fast proof/editor models. The epilogue
        # is the most important output for consistency, tone matching the Judge, and satisfying close.
        if phase == "epilogue":
            pr_client = self.client
            ed_client = self.client
        else:
            pr_client = self.proof_client or self.client
            ed_client = self.edit_client or self.proof_client or self.client

        entity_context = ""
        if self.entities:
            lines = []
            for e in self.entities:
                eid = e.get("id", "?")
                desc = e.get("description", "")
                facts = e.get("facts", [])
                if isinstance(facts, (list, tuple)):
                    facts_str = "; ".join(str(f) for f in facts if str(f).strip())
                else:
                    facts_str = str(facts)
                ments = e.get("mentions", [])
                if isinstance(ments, (list, tuple)):
                    ments_str = ", ".join(str(m) for m in ments if str(m).strip())
                else:
                    ments_str = str(ments)
                line = f"- {eid}: {desc}"
                if facts_str:
                    line += f" | FACTS: {facts_str}"
                if ments_str:
                    line += f" | SEEN AS: {ments_str}"
                lines.append(line)
            entity_context = (
                "Known entities (abstract memory; IDs internal only; do not contradict; "
                "player must ONLY be referred to as 'You' in narration):\n"
                + "\n".join(lines)
                + "\n\n"
            )

        for rnd in range(self.max_edit_rounds):
            if self.debug:
                print(f"[DEBUG EDIT] Round {rnd+1}: Starting proofreading on current text (len={len(text)} chars)")

            # Proofreader notes
            proof_sys, proof_usr = build_proofread_prompt(
                desire, recent, text,
                plan=plan, current_beat=current_beat, phase=phase, judge_assessment=judge_assessment
            )
            proof_usr = entity_context + proof_usr
            p_proof = GenerationParams(max_tokens=280, temperature=0.35)
            notes = self._call_client(pr_client, proof_sys, proof_usr, p_proof, "PROOFREADER")

            if notes.strip().upper().startswith("APPROVED"):
                if self.debug:
                    print(f"[DEBUG EDIT] Proofreader satisfied after {rnd+1} round(s).")
                # Happy or trivial
                return text

            # Editor
            ed_sys, ed_usr = build_editor_prompt(
                desire, recent, text, notes, player_input,
                plan=plan, current_beat=current_beat, phase=phase, judge_assessment=judge_assessment
            )
            ed_usr = entity_context + ed_usr
            p_ed = GenerationParams(max_tokens=480, temperature=0.65)
            edited = self._call_client(ed_client, ed_sys, ed_usr, p_ed, "EDITOR")

            if self.debug:
                print(f"[DEBUG EDIT] Editor produced edited text (len={len(edited)} chars)")

            if edited and edited != text:
                text = edited
            else:
                if self.debug:
                    print(f"[DEBUG EDIT] No progress from Editor; stopping to prevent loop.")
                # No progress from editor; stop to avoid loop
                break

        if self.debug:
            print(f"[DEBUG EDIT] Editing phase complete after max rounds or no change. Final len={len(text)}")
        return text

    def _ensure_player_entity(self) -> None:
        """Guarantee the canonical player entity exists (id='player').
        Its description is the source of truth for second-person rule.
        Insert at front for visibility in context dumps.
        """
        for e in self.entities:
            if str(e.get("id", "")).lower() == "player":
                # Strengthen description if weak
                desc = e.get("description", "")
                if "You" not in desc and "you" not in desc:
                    e["description"] = (
                        "The protagonist. Always narrated exclusively in the second person as 'You' (or 'you' in normal flow). "
                        "The player whose concrete desires and choices drive the story. "
                        "Never assign any proper name or refer to as 'the reader'."
                    )
                if not e.get("mentions"):
                    e["mentions"] = ["You", "you"]
                return
        # Not found: seed it
        player = {
            "id": "player",
            "description": (
                "The protagonist. Always narrated exclusively in the second person as 'You' (or 'you' in normal sentence flow). "
                "The player whose concrete desires and choices drive the story. "
                "Never assign any proper name or refer to as 'the reader'."
            ),
            "facts": [],
            "mentions": ["You", "you"],
        }
        self.entities.insert(0, player)

    def _parse_resolution(self, resolution_text: str) -> list[dict]:
        """Parse the strict line-based output from build_entity_resolution_prompt.
        Tolerates minor LLM formatting variance while staying simple.
        Returns list of well-formed entity dicts. Post-processes to force 'player' id
        for the protagonist and deduplicate.
        """
        entities: list[dict] = []
        for raw in resolution_text.splitlines():
            line = raw.strip()
            if not line:
                continue
            up = line.upper()
            if "ID:" not in up:
                continue
            # Grab content after the first ID:
            idx = up.find("ID:")
            rest = line[idx + 3 :].strip()
            # Split on top-level |  (fields may contain commas/semicolons)
            fields: dict[str, str] = {}
            for chunk in rest.split("|"):
                chunk = chunk.strip()
                if ":" not in chunk:
                    continue
                k, v = chunk.split(":", 1)
                fields[k.strip().lower()] = v.strip()

            eid = fields.get("id") or fields.get("ID") or ""
            if not eid:
                continue
            eid = eid.strip().lower().replace(" ", "-")

            desc = fields.get("desc") or fields.get("description") or ""
            facts_raw = fields.get("facts") or fields.get("fact") or ""
            ments_raw = fields.get("mentions") or fields.get("mention") or ""

            facts: list[str] = [f.strip() for f in facts_raw.split(";") if f.strip()]
            ments: list[str] = [m.strip() for m in ments_raw.split(",") if m.strip()]

            ent = {
                "id": eid,
                "description": desc,
                "facts": facts,
                "mentions": ments,
            }
            entities.append(ent)

        # Post-process: force protagonist refs -> id 'player'; strengthen its desc
        for e in entities:
            iid = str(e.get("id", "")).lower()
            desc_l = (e.get("description") or "").lower()
            if iid in {"you", "player", "protagonist", "hero", "adventurer"} or "always narrated" in desc_l or ("protagonist" in desc_l and "you" in desc_l):
                e["id"] = "player"
                if "You" not in (e.get("description") or ""):
                    e["description"] = (
                        "The protagonist. Always narrated exclusively in the second person as 'You' (or 'you' in normal flow). "
                        "The player whose concrete desires and choices drive the story. "
                        "Never assign any proper name or refer to as 'the reader'."
                    )
                if not e.get("mentions"):
                    e["mentions"] = ["You", "you"]

        # Dedup by id (keep first occurrence)
        seen = set()
        unique: list[dict] = []
        for e in entities:
            iid = e["id"]
            if iid in seen:
                continue
            seen.add(iid)
            unique.append(e)

        return unique

    def _resolve_entities(self, text: str, desire: str = "") -> None:
        """Core 'AI for everything' pass: LLM performs entity extraction + semantic matching
        against prior abstract memory. Replaces brittle name-keyed dict + regex.

        This is exactly the design requested: keep abstract list (ids + descriptions, no name keys);
        have a dedicated pass that tries to match up entities in the text with entities in memory.
        The LLM does the hard work of alias resolution, coreference, and desire threading.
        """
        if not text:
            return
        self._ensure_player_entity()
        sys, usr = build_entity_resolution_prompt(self.entities, text, desire)
        # Prefer a small/fast client (proof or edit) for the cheap resolution call.
        resolver = self.proof_client or self.edit_client or self.client
        p = GenerationParams(max_tokens=320, temperature=0.18)
        resolution = self._call_client(resolver, sys, usr, p, "ENTITY_RESOLUTION")

        if self.debug:
            preview = resolution[:220].replace("\n", " ")
            print(f"[DEBUG ENTITY] Resolution raw preview: {preview}{'...' if len(resolution) > 220 else ''}")

        parsed = self._parse_resolution(resolution)
        if parsed:
            # Safe merge (mechanical only): LLM resolution was given full prior memory and instructed
            # to output reconciled state with all prior facts preserved + extensions. But LLMs can
            # still emit only the entities touched by *this* text. Carry forward any untouched prior
            # entities so long-term memory (dragon from opening, a village from turn 3, etc.) survives
            # turns where they are not re-mentioned. New or updated ones from the resolution win.
            prior_by_id = {str(e.get("id", "")).lower(): dict(e) for e in self.entities}
            new_by_id = {str(e.get("id", "")).lower(): dict(e) for e in parsed}
            merged: list[dict] = []
            for iid, e in prior_by_id.items():
                if iid in new_by_id:
                    merged.append(new_by_id[iid])
                else:
                    merged.append(e)  # carry forward untouched
            for iid, e in new_by_id.items():
                if iid not in prior_by_id:
                    merged.append(e)  # brand new
            self.entities = merged
        # Safety net: player must exist and be canonical
        self._ensure_player_entity()

        if self.debug:
            ids = [e.get("id") for e in self.entities]
            print(f"[DEBUG ENTITY] Resolved entities: {ids}")

    def _update_entities(self, text: str, desire: str = ""):
        """Public update hook used by generate_opening / generate_continuation.

        Seeds early from raw desire (so editing agents know what must be honored, e.g. dragon).
        Reconciles after finalized (post-edit) narration so memory reflects what actually made it
        through the Proofreader/Editor loop.

        Now fully delegates to the LLM resolution pass for matching (no name keys, semantic only).
        """
        if not text:
            return
        self._ensure_player_entity()
        self._resolve_entities(text, desire)

    # --- New milestone methods: Storyteller, 3-beat generation, Judge, Epilogue ---

    def _parse_story_plan(self, raw: str) -> dict:
        """Parse the strict BEAT 1 / BEAT 2 / BEAT 3 output from the Storyteller."""
        beats = ["", "", ""]
        current = None
        for line in raw.splitlines():
            up = line.strip().upper()
            if up.startswith("BEAT 1:"):
                current = 0
                beats[0] = line.split(":", 1)[1].strip() if ":" in line else ""
            elif up.startswith("BEAT 2:"):
                current = 1
                beats[1] = line.split(":", 1)[1].strip() if ":" in line else ""
            elif up.startswith("BEAT 3:"):
                current = 2
                beats[2] = line.split(":", 1)[1].strip() if ":" in line else ""
            elif current is not None and line.strip():
                beats[current] += " " + line.strip()
        return {"beats": [b.strip() for b in beats]}

    def plan_story(self, desire: str) -> dict:
        """Call the Storyteller (prefer dedicated small client) to produce the 3-beat plan.

        The plan is immediately proofread (new job for the Proofreader) to ensure
        the player's desire is achievable within the proposed beats and player agency.
        If not, an Editor pass revises the plan while preserving the 3-beat skeleton.
        """
        client = self.storyteller_client or self.proof_client or self.client
        sys, usr = build_storyteller_prompt(desire)
        p = GenerationParams(max_tokens=280, temperature=0.55)
        raw = self._call_client(client, sys, usr, p, "STORYTELLER")
        plan = self._parse_story_plan(raw)
        plan = self._do_plan_proofreading(desire, plan)
        self.story_plan = plan
        if self.debug:
            for i, b in enumerate(plan.get("beats", []), 1):
                print(f"[DEBUG STORYTELLER] Beat {i}: {b[:120]}{'...' if len(b)>120 else ''}")
        return plan

    def _do_plan_proofreading(self, desire: str, initial_plan: dict) -> dict:
        """One or more Proofreader -> Editor rounds on the Storyteller plan itself.

        Ensures the desire is not precluded by the outline (e.g. no path to the goal,
        key entities or stakes removed, etc.). Easy-to-catch structural mistakes
        are fixed before any beats are written.
        """
        plan = initial_plan
        pr_client = self.proof_client or self.client
        ed_client = self.edit_client or pr_client
        for rnd in range(self.max_edit_rounds):
            p_sys, p_usr = build_plan_proofread_prompt(desire, plan)
            p = GenerationParams(max_tokens=320, temperature=0.35)
            notes = self._call_client(pr_client, p_sys, p_usr, p, "PLAN_PROOFREADER")

            if notes.strip().upper().startswith("APPROVED"):
                if self.debug:
                    print(f"[DEBUG PLAN_PROOF] Plan approved after {rnd+1} round(s).")
                return plan

            e_sys, e_usr = build_plan_editor_prompt(desire, plan, notes)
            p = GenerationParams(max_tokens=320, temperature=0.55)
            revised = self._call_client(ed_client, e_sys, e_usr, p, "PLAN_EDITOR")

            new_plan = self._parse_story_plan(revised)
            if new_plan and new_plan.get("beats") and any(b.strip() for b in new_plan.get("beats", [])):
                plan = new_plan
                if self.debug:
                    print(f"[DEBUG PLAN_PROOF] Plan revised in round {rnd+1}")
            else:
                if self.debug:
                    print("[DEBUG PLAN_PROOF] Editor produced no usable revision; keeping prior plan.")
                break
        return plan

    def plan_beat(
        self,
        beat_number: int,
        desire: str,
        recent: str,
        actions_so_far: list[str] | None = None,
    ) -> str:
        """Re-invoke the Storyteller (adaptively) for a specific upcoming beat.

        Given the original desire + everything that has actually happened (recent narration
        and the concrete player actions taken so far), produce a focused, updated description
        for *this* beat. The goal remains working out a coherent path toward the player
        achieving (a version of) their wish, now informed by the player's real choices.
        This makes later beats respect prior inputs instead of following a static upfront plan.
        """
        client = self.storyteller_client or self.proof_client or self.client
        actions = actions_so_far or []
        sys, usr = build_adaptive_beat_plan_prompt(beat_number, desire, recent, actions)
        p = GenerationParams(max_tokens=220, temperature=0.55)
        raw = self._call_client(client, sys, usr, p, "STORYTELLER_ADAPTIVE")

        # Extract the BEAT N: ... portion (the prompt asks for exactly that one line)
        desc = ""
        prefix = f"BEAT {beat_number}:"
        for line in raw.splitlines():
            if line.strip().upper().startswith(prefix.upper()):
                desc = line.split(":", 1)[1].strip() if ":" in line else line.strip()
                break
        if not desc:
            # Fallback: take the whole response, stripped of any label
            desc = raw.strip()
            for pfx in (f"BEAT {beat_number}:", "BEAT:", "Description:", "Plan:"):
                if desc.upper().startswith(pfx.upper()):
                    desc = desc.split(":", 1)[1].strip()
                    break

        if self.debug:
            preview = desc[:140] + ("..." if len(desc) > 140 else "")
            print(f"[DEBUG STORYTELLER_ADAPTIVE] Beat {beat_number} (shaped by prior actions): {preview}")

        return desc or "Advance the story toward the player's desire, shaped by what has already happened."

    def generate_beat(
        self,
        beat_number: int,
        beat_desc: str,
        recent: str,
        player_action: str | None = None,
        desire: str = "",
    ) -> str:
        """Generate the narration for one specific beat, following the Storyteller plan.

        The prompt cues the model to respect the beat's role (intro / trouble / resolution)
        while incorporating the concrete outcome of the previous player action (if any)
        and leaving the player at a decision point appropriate to the beat.
        Editing phase (with plan context) will police adherence.
        """
        # We reuse the spirit of the continuation prompt but inject the beat instruction.
        # For simplicity we build a custom user message here (or could add a dedicated builder).
        system = (
            "You are the narrator of an original story. You MUST write in the second person ('You did this...'). "
            "The protagonist is ALWAYS 'You' — never use any specific name for the main character or refer to 'the reader'. "
            "You are concrete before you are atmospheric. Everything you write could only belong to this story."
        )

        beat_label = {1: "Introduction / innocuous entry", 2: "Trouble / decisive obstacle", 3: "Resolution / curtain drop"}.get(beat_number, "")
        user = (
            f"STORYTELLER PLAN - BEAT {beat_number} ({beat_label}):\n{beat_desc}\n\n"
            f"Story so far (previous beats and player actions):\n{recent}\n\n"
        )
        if player_action:
            user += f"The player just did this in the previous beat: \"{player_action}\"\n\n"
            user += "Acknowledge the concrete outcome of that action as you open the current beat. "
        user += (
            f"Write the narration for Beat {beat_number}. Follow the Storyteller's description for this beat exactly. "
            "Advance the situation using the player's previous action where relevant. "
            "End the beat's text at a clear moment where the player must now take their action for *this* beat "
            "(innocuous first action in beat 1; decisive response to trouble in beat 2; the final curtain-dropping act in beat 3). "
            "Do not resolve the player's current choice yourself."
        )

        raw = self._generate(system, user, max_tokens=380, temperature=self.params.temperature)
        return raw

    def judge_performance(self, desire: str, full_transcript: str, plan: dict) -> str:
        """Call the Judge to produce the performance assessment that will shape the epilogue."""
        client = self.judge_client or self.proof_client or self.client
        sys, usr = build_judge_prompt(desire, full_transcript, plan)
        p = GenerationParams(max_tokens=320, temperature=0.4)
        assessment = self._call_client(client, sys, usr, p, "JUDGE")
        self.judge_assessment = assessment
        return assessment

    def generate_epilogue(self, desire: str, judge_assessment: str, full_history: str) -> str:
        """Special final generation for the conclusive epilogue."""
        system, user = build_epilogue_prompt(desire, judge_assessment, full_history)
        raw = self._generate(system, user, max_tokens=320, temperature=0.65)
        return raw

    def generate_opening(self, player_desire: str) -> str:
        system, user = build_opening_prompt(player_desire)
        self._update_entities(player_desire, player_desire)  # seed with desire context for better facts like "dragon"
        raw = self._generate(system, user, max_tokens=420, temperature=self.params.temperature)
        # Full Editing phase (Proofreader notes -> Editor -> loop). Replaces simple _proofread.
        # Uses separate clients if provided (fast models for critic roles).
        raw = self._do_editing_phase(raw, player_desire, "", None)
        cleaned = _ensure_two_paragraphs(raw)
        self._update_entities(cleaned, player_desire)  # update with context
        # NOTE on paragraph quality control (TODO / needed improvement, version 0.4.0 -> 0.4.1):
        # Regression cause (analyzed carefully): The "I want X.. I want X.." (mock) and fragment/meta
        # (real model) regressions occurred because we were too aggressive in response to "no hardcoding
        # content" feedback. We stripped MockClient to pure echo f"{desire}.\n\n{desire}." (to avoid any
        # fixed phrases), and the prompt ended by priming the desire as the final "text" ("...where the
        # above desire will begin to unfold over time:"). The generator (mock always; real model sometimes,
        # due to abliterated models being sensitive to example bleed or interpreting as "continue the
        # example + insert desire") produced literal or meta output. _ensure then added periods or split
        # poorly, and no guard existed. Previous version had leading "," from prompt-continuation bleed;
        # "new" version regressed to worse because changes weren't cross-tested with multiple desires
        # on both mock and real (qwen/gemma abliterated) before committing.
        # We need to be more careful: any prompt, mock, or post-process change must be validated by
        # running 3+ varied desires (e.g. "blueberries", "weaponry", "lost brother") with both
        # MockClient and real ollama client, inspecting raw + cleaned for the exact problems.
        # We need a dedicated way to control/ensure paragraph quality (not rushed yet):
        # - Post-gen validator in _generate / after _ensure: reject if <40 words/para, starts with
        #   punctuation/non-letter, contains meta ("user", "Okay, let's see", "the previous opening",
        #   "First, I need", "the reader wants", "</think>"), desire appears verbatim as isolated
        #   sentence at para start, or exact sentence repeat.
        # - On low quality: retry (up to 2x) with adjusted sampling (e.g. temp 0.85 for less echo)
        #   or minimal prompt variant (e.g. append "Write fresh original prose." to user only on retry).
        # - Configurable (env/arg --paragraph-quality=strict), always dump raw when --log-prompts.
        # - Future: length enforcement, small critic pass. Do not hardcode story content in the validator.
        # This note is the central record for future iterations. Versioned as 0.4.0 -> 0.4.1.
        return cleaned

    def generate_continuation(
        self,
        original_desire: str,
        recent_narration: str,
        player_input: str,
    ) -> str:
        system, user = build_continuation_prompt(original_desire, recent_narration, player_input)
        raw = self._generate(system, user, max_tokens=340, temperature=self.params.temperature)
        # Full Editing phase. Context includes player_input for the Editor.
        raw = self._do_editing_phase(raw, original_desire, recent_narration, player_input)
        self._update_entities(_clean_continuation(raw), original_desire)  # update with context
        return _clean_continuation(raw)
