#!/usr/bin/env python3
"""
Integration test for the core Lathe loop (player desire -> Narrator opening
-> one player turn).

This test must always pass with no external model or network.
It exercises:
- The static desire prompt path (via direct API, not real stdin)
- Prompt construction (minimal preamble style)
- Narrator.generate_opening returns two paragraphs
- The desire string is passed through the prompt builder and appears in
  the generated opening (mock echoes it; real abliterated model will honor
  it via the style preamble)
- generate_continuation also runs and returns text
- Transcript bookkeeping

Run:
    python -m unittest tests.test_integration -v
    # or from root: python -m pytest tests/ -q (if pytest installed)
"""

import sys
import os
import unittest
from unittest.mock import patch
from io import StringIO

# Make the package importable when running the test file directly
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from lathe.llm import MockClient, GenerationParams
from lathe.skeleton.narrator import Narrator
from lathe.skeleton.conversation import Conversation, run_conversation
from lathe.skeleton.prompts import build_opening_prompt, build_continuation_prompt


class TestIntegration(unittest.TestCase):
    def setUp(self):
        self.client = MockClient("test-mock")
        self.narrator = Narrator(
            self.client,
            params=GenerationParams(temperature=0.9, repeat_penalty=1.05, top_p=0.9, max_tokens=200),
        )

    def test_build_opening_prompt_is_minimal_and_ends_with_desire(self):
        desire = "a silver key drops from the ceiling and fits the lock of the heavy wooden door"
        sys_msg, user_msg = build_opening_prompt(desire)
        self.assertIn("You are the narrator of an original story", sys_msg)
        self.assertIn(desire, user_msg)
        # The preamble style is present (the example two-para block)
        self.assertIn("stone well", user_msg)
        # It uses the "in the same register" gentle invitation rather than "you must"
        self.assertIn("in the same register", user_msg.lower())

    def test_generate_opening_produces_two_paragraphs_and_respects_desire(self):
        desire = "a silver key drops from the ceiling and fits the lock of the heavy wooden door"
        opening = self.narrator.generate_opening(desire)

        # Must be two paragraphs separated by blank line
        parts = [p for p in opening.split("\n\n") if p.strip()]
        self.assertGreaterEqual(len(parts), 2, f"Expected at least two paragraphs, got: {opening!r}")

        lower = opening.lower()
        # The mock surfaces the desire we passed (via extraction from the prompt we built).
        # Real abliterated model with the preamble will put the event into paragraph 2.
        key_bits = ["silver", "key", "ceiling", "lock", "door"]
        found = sum(1 for k in key_bits if k in lower)
        self.assertGreater(found, 1, f"Desire elements not visible in opening. Got:\n{opening}")

        # No obvious leakage
        self.assertNotIn("<think>", opening.lower())
        self.assertNotIn("paragraph 1:", opening.lower())

    def test_full_conversation_flow_one_turn_with_mock(self):
        conv = Conversation(self.narrator, log_prompts=False)

        # Simulate the desire input without real stdin
        with patch("builtins.input", side_effect=[
            "a silver key drops from the ceiling and fits the lock of the heavy wooden door",
        ]):
            desire = conv.ask_for_desire()
        self.assertEqual(desire, "a silver key drops from the ceiling and fits the lock of the heavy wooden door")

        opening = conv.opening()
        self.assertIn("\n\n", opening)
        self.assertTrue(conv.transcript.desire)
        self.assertEqual(conv.turn, 1)

        # One player continuation turn
        reply = conv.player_turn("I reach for the key with shaking hands.")
        self.assertIsNotNone(reply)
        self.assertTrue(len(reply) > 20)
        self.assertGreater(conv.turn, 1)
        self.assertTrue(any("Narrator:" in l for l in conv.transcript.lines))

    def test_continuation_prompt_minimal(self):
        desire = "a silver key drops from the ceiling and fits the lock of the heavy wooden door"
        recent = "The place was still for a moment."
        player = "I do it now."
        sys_msg, user_msg = build_continuation_prompt(desire, recent, player)
        self.assertIn("You are the narrator of an original story", sys_msg)
        self.assertIn(recent, user_msg)
        self.assertIn(player, user_msg)
        # Gentle priming only (example + structure + player addition); original desire kept
        # as a quiet fact of the world rather than re-stated in every continuation prompt.
        self.assertIn("Continue in the same register", user_msg)
        self.assertIn("how such a story is written", user_msg.lower())

    def test_run_conversation_exits_cleanly_on_quit(self):
        # Provide desire then immediate :quit
        inputs = [
            "a silver key drops from the ceiling and fits the lock of the heavy wooden door",
            ":quit",
        ]
        with patch("builtins.input", side_effect=inputs):
            buf = StringIO()
            with patch("sys.stdout", buf):
                # We expect it to print the opening then see :quit and exit without error
                run_conversation(self.narrator, log_prompts=False)
        output = buf.getvalue()
        self.assertIn("lathe new", output)
        self.assertIn("Goodbye", output)


if __name__ == "__main__":
    unittest.main()
