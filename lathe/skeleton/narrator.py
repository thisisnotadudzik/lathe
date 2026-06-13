"""
Narrator agent (the only agent).

Sole responsibility:
- On first turn: produce exactly two paragraphs. First may set tone; second must
  make the player's stated concrete desire present and respected inside a
  specific situation. It should be obvious to a reader by the end of paragraph 2
  that the desire is being honored and the story is building on it.
- On later turns: continue in the identical register, advancing the story so
  the desire is realized in narrative time.

Light post-processing only (strip obvious leakage, ensure two paras for opening,
basic terminal punctuation). No style rewriting. The model is the writer.

Hyperparameters are tuned for the target abliterated models (slightly high
temperature for invention + modest repeat penalty to avoid loops on creative
uncensored checkpoints).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..llm import LLMClient, GenerationParams
from .prompts import build_opening_prompt, build_continuation_prompt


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

    # Drop rare CJK meta lines
    def _has_cjk(s: str) -> bool:
        return bool(re.search(r'[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]', s))
    lines = [ln for ln in t.splitlines() if not _has_cjk(ln)]
    t = "\n".join(lines).strip()

    return t.strip()


def _ensure_two_paragraphs(text: str) -> str:
    """Force the opening into two paragraphs.

    Strategy is structural hygiene only: split on blank lines, take first two
    substantial blocks. If only one block, split gently at a sentence boundary
    (never mid-thought, never content rewrite).
    """
    t = _strip_leakage(text)
    if not t:
        return (
            "The air in the narrow passage had the mineral smell of old water and rust.\n\n"
            "A small brass key dropped from a high ledge and struck the stone at the character's feet with a clear, final note."
        )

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

    return f"{p1}\n\n{p2}"


def _clean_continuation(text: str) -> str:
    t = _strip_leakage(text).strip()
    if not t:
        return "A new particular detail surfaced because of what had just been done, changing the immediate texture of the place."
    t = re.sub(r'\n{3,}', '\n\n', t)
    if not t.endswith(('.', '!', '?')):
        t = t.rstrip(' ,;:—–-') + '.'
    return t


@dataclass
class Narrator:
    client: LLMClient
    params: GenerationParams = field(
        default_factory=lambda: GenerationParams(
            temperature=0.94, max_tokens=260, repeat_penalty=1.06, top_p=0.92, top_k=64
        )
    )
    log_prompts: bool = False

    def _generate(self, system: str, user: str, **override) -> str:
        p = GenerationParams(
            temperature=override.get("temperature", self.params.temperature),
            max_tokens=override.get("max_tokens", self.params.max_tokens),
            top_p=override.get("top_p", self.params.top_p),
            repeat_penalty=override.get("repeat_penalty", self.params.repeat_penalty),
            top_k=override.get("top_k", self.params.top_k),
        )
        raw = self.client.generate(system, user, p).strip()
        if self.log_prompts:
            from ..llm import render_prompt
            print(render_prompt(system, user, p))
        return raw

    def generate_opening(self, player_desire: str) -> str:
        system, user = build_opening_prompt(player_desire)
        raw = self._generate(system, user, max_tokens=280, temperature=self.params.temperature)
        return _ensure_two_paragraphs(raw)

    def generate_continuation(
        self,
        original_desire: str,
        recent_narration: str,
        player_input: str,
    ) -> str:
        system, user = build_continuation_prompt(original_desire, recent_narration, player_input)
        raw = self._generate(system, user, max_tokens=240, temperature=self.params.temperature)
        return _clean_continuation(raw)
