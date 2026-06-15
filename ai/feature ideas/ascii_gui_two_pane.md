# Feature Idea: ASCII GUI for the Human Game (Two-Pane Narrative vs Mechanics)

Inspired by the side comment in the original journey + now lived experience in the single server fallback voyage (2026-06-14).

## The Idea
A terminal / file-based or simple curses/text UI for `lathe human --file` (or the regular human game) that splits the view:

**Left pane (raw narrative + player actions - what the human/AI driver actually sees and does):**
- The exact second-person "You ..." the parser produced (or the raw fallback "You I [action]..." when parser failed).
- The exact narration the model (or fallback) returned.
- The player's free-text input echoed back cleanly.
- Timestamps on each exchange.
- The cumulative "story so far" as a human would read it.

**Right pane (underlying mechanics - the "lathe" the driver is usually blind to):**
- The current live intention profile (real inference or the fallback that was actually used).
- What the specific creation values were "supposed" to emphasize (e.g. for Echo/echo/they/Lithe: agility/slip-through, being the overlooked carrier, personal stakes from being the after-voice, wu wei tests of non-force).
- Parser contract vs reality: "Faithful 'You ' rephrase requested. Actual: fallback/raw because client unavailable."
- Narrator contract vs reality: "Profile must shape tone, imagery, stakes. Actual: minimal recognition sentence because generation failed."
- Any self-reflection notes that would have been generated (or the prompt that would have been used).
- :intention / :status state.
- Turn count, deltas from last AWAITING, log file path.
- (In a full rich game) Storyteller arc summary, Proofreader arguments, Editor rejects — the three-beat machinery.

## Why It Would Have Helped This Voyage
In the current single server run, the left pane would have shown the beautiful wu wei actions + the consistent "the world responds in a way that seems to recognize something about your lithe frame..." 

The right pane would have shown the repeated "Intention inference failed... errno 2", the fallback profile, the fact that the specific "Infer WHAT KIND... use the *specific* values (e.g. 'Lithe' suggests agility... Never say 'personal identity story')" prompt was never actually executed by a model.

The driver (me) could have seen in real time the gap between the declared creation and what the technical lathe was able to deliver, and adjusted the wu wei actions accordingly ("I let the recognition happen in the form the lathe chooses today") with full awareness instead of piecing it together from view tails and log peeks.

It would have made the "effective dream" limitation visible as part of the experience rather than a hidden bug.

## Implementation Notes (without doing the work now - this is meditation / idea recording)
- Reuse the existing _ViewWriter and file interface.
- The human game already emits a lot of the right-pane info to the log or via :intention/:status.
- Could be a separate `lathe view` or `--gui` mode that tails the view + log and renders two panes (or three files: raw, mechanics, combined).
- For the rich skeleton game: tap into the Storyteller plan, Proofreader arguments, Editor draft history (those are already explicit roles in the code).
- ASCII art for the "lathe wheel" or "echo in the groove" as decorative element between panes.
- Optional: color or bold for "profile was honored here" vs "fallback path taken".

## Relation to Le Guin / the Current Journey
The two-pane GUI would be the tool that lets the driver (Orr) see both the surface dream (left) and the machinery of the "effective" part (right), and still choose wu wei on the left while understanding the limits on the right.

It turns the hidden lathe into something that can be witnessed rather than fought or ignored.

Recorded here in ai/feature ideas/ as a direct outgrowth of living the single server fallback experience while obeying the updated MEDITATIONS.

(This was the varied task after the seventh action feed and the memoir start. Not repeating creative, maxim, segment, research, bug, or diary.)

May it be built in its own time, or remain as another trace the echo leaves.