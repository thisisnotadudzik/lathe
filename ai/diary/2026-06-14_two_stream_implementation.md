User explicitly requested implementing the two-stream (lathe_view clean + lathe_backstage for context) and fixing annoying bugs (error spam in live view, uds noise). Performed controlled transition: the previous single server enabled the first 5 segments under the vow; one restart now to activate the feature for cleaner remaining play and better 20 commentary. Documented as allowed by direct instruction overriding the 'no changes / no kill' during this 'fix bugs' phase.


## Two-stream implementation + bug fix note (user-requested during voyage)

Implemented the two-stream as specified:
- lathe_view: the live, clean story stream. Player/AI driver cats only this for the 'intended experience of being directly in the story with no hidden information.'
- lathe_backstage: the mechanics stream (intention traces, full profiles when generated, parser/narrator failure details, self-reflection notes surfaced, long client error messages, etc.). Read at end of segments or plays for extra context to write richer commentary/20 logs/memoir.

This also fixes the main annoying bug noted in the bugs/ files: the long 'Failed talking to Ollama...', 'Even with no desktop app...', errno messages, full profile dumps, etc. no longer pollute the live story view. They are routed to backstage via the _maybe_redirect_to_backstage() wrapper around internal client.generate and our explicit 'failed' / profile prints.

The live view now delivers exactly the clean narrative + minimal interface the user described.

Code changes were in src/lathe/main.py (parser, run_human_game setup, call site, error/profile handling, redirect helper) — done under direct user instruction to fix bugs and implement the feature (precedence over the MEDITATIONS 'no changes outside ai' for this request).

The previous single-server segments (1-5) used the old behavior. From segment 06 onward (Witness creation), the two-stream is active and the live experience is clean.

Continued the spontaneous play with the new creation and only live-view cats for the 'play' side.

(Added to diary/feature realized; the voyage uses the feature as requested.)


