#!/usr/bin/env python3
"""
Tests for the Lathe system, now including proper CLI integration coverage.

The original tests exercise the core engine (Narrator, Conversation, 3-beat
Storyteller/Judge/Epilogue logic, editing loop, entity resolution, prompts)
using MockClient for speed + one test that forces a real backend load.

The new tests at the bottom (test_cli_main_*) go through the *top-level*
`lathe.main.main(argv)` dispatcher. This is the real integration layer:
- subcommand parsing ("new", "server", "arena", ...)
- flag collection and forwarding (including the new --*-model flags)
- the "server" prefix logic for networked play
- everything that was recently broken by an UnboundLocalError in the
  new-vs-server branch.

These would have caught the dispatcher regression immediately and will
prevent similar bypass-style issues in the future.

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

from lathe.llm import MockClient, GenerationParams, detect_available_backend, get_client
from lathe.skeleton.narrator import Narrator
from lathe.skeleton.conversation import Conversation, run_conversation
from lathe.skeleton.prompts import build_opening_prompt, build_continuation_prompt
from lathe.main import main as lathe_main  # for true CLI integration tests (dispatcher, subcommands, flag forwarding)


class TestIntegration(unittest.TestCase):
    def setUp(self):
        self.client = MockClient("test-mock")
        # debug=False keeps [DEBUG EDIT/ENTITY] noise out of test output while still
        # exercising the full resolution + Proofreader/Editor loop (the mock now returns
        # quick "APPROVED" and sample resolution lines for those calls).
        self.narrator = Narrator(
            self.client,
            params=GenerationParams(temperature=0.9, repeat_penalty=1.05, top_p=0.9, max_tokens=200),
            debug=False,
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

        # Abstract entity resolution (player always + desire elements via LLM pass).
        # With the updated MockClient this exercises _resolve_entities, parsing, merge,
        # _ensure_player_entity, and context passed to the (mock) editing phase.
        ids = [e.get("id") for e in getattr(self.narrator, "entities", [])]
        self.assertIn("player", ids, f"Player entity must always be present after resolution. Got: {ids}")

        # Explicit dragon desire (user's reported case) should surface the desire entity
        # in the abstract memory so Proofreader/Editor context can enforce it.
        dragon_opening = self.narrator.generate_opening("I want to fight a dragon")
        dragon_ids = [e.get("id") for e in getattr(self.narrator, "entities", [])]
        self.assertIn("player", dragon_ids)
        # MockClient is tuned to emit a 'dragon' entry when the desire text contains it.
        self.assertTrue(any("dragon" in str(i).lower() for i in dragon_ids),
                        f"Core desire entity (dragon) should be resolved from desire seed. Got ids: {dragon_ids}")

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

    def test_real_model_loads_and_generates_when_backend_available(self):
        """This test FORCES load of the *actual* model backend (ollama / mlx / llama-cpp .gguf).

        It does NOT skip. In an environment with no real backend (no ollama binary,
        no server running, no model pulled), this test will FAIL (with the exact
        "No local LLM backend detected" or loading error from get_client/ensure).

        This demonstrates the "no model loading" problem in the test suite itself
        (the test fails red, showing the symptom the user sees at `lathe new`).

        Once a model is available (e.g. pull the default as in the error message),
        re-run the test: it should now succeed by loading real client + generating
        (green). This is basic TDD: write failing test that demos the problem,
        then make it pass by having model (or fixing auto-start logic).

        The other tests stay mock-only for speed.
        """
        backend, model = detect_available_backend()
        # Force real attempt (no if-none-skip). If detect says 'none', still try
        # the ollama path so get_client's internal ensure_ollama_server (start_if_needed)
        # can auto-start the controlled UDS server. This demonstrates the loading
        # problem (test fails red if can't load). After user pulls model, it succeeds.
        effective_backend = "ollama" if (not backend or backend == "none") else backend
        client = get_client(
            effective_backend,
            model or "richardyoung/qwen3-14b-abliterated:latest",
            auto_start_ollama=True,
            ollama_cmd="ollama",
        )

        self.assertFalse(
            isinstance(client, MockClient),
            "Expected real client (not Mock) after forcing get_client with auto-start."
        )

        # Minimal real generation to prove load worked.
        narrator = Narrator(
            client,
            params=GenerationParams(max_tokens=64, temperature=0.8),
            debug=False,
        )
        opening = narrator.generate_opening(
            "a small red ball rolls across the floor and stops at your feet"
        )

        self.assertIsInstance(opening, str)
        self.assertGreater(len(opening), 20)
        self.assertIn("\n", opening)

    # --- CLI integration tests (exercise the top-level dispatcher in lathe.main) ---
    # These go through lathe.main.main(argv) so they would have caught the
    # recent UnboundLocalError in the "new" vs "server" branch, flag handling,
    # and subcommand dispatch. They are the "real" integration layer on top
    # of the engine tests above.

    def test_cli_main_treats_no_subcommand_as_new(self):
        with patch("lathe.main.skeleton_main") as mock_skel:
            lathe_main(["--debug", "--model", "/tmp/fake.gguf"])
            mock_skel.assert_called_once()
            called_argv = mock_skel.call_args[0][0]
            # For "new" path we do *not* prefix; we just forward the flags
            self.assertNotIn("new", called_argv)
            self.assertIn("--debug", called_argv)
            self.assertIn("--model", called_argv)

    def test_cli_main_new_subcommand_works(self):
        with patch("lathe.main.skeleton_main") as mock_skel:
            lathe_main(["new", "--log-prompts"])
            mock_skel.assert_called_once()
            called_argv = mock_skel.call_args[0][0]
            self.assertIn("--log-prompts", called_argv)

    def test_cli_main_accepts_new_model_flags_and_forwards_them(self):
        """Covers the recent addition of --proofreader-model etc. at the top level."""
        with patch("lathe.main.skeleton_main") as mock_skel:
            lathe_main([
                "new",
                "--model", "/tmp/main.gguf",
                "--proofreader-model", "/tmp/pr.gguf",
                "--editor-model", "/tmp/ed.gguf",
                "--storyteller-model", "/tmp/st.gguf",
                "--judge-model", "/tmp/ju.gguf",
            ])
            mock_skel.assert_called_once()
            called_argv = mock_skel.call_args[0][0]
            self.assertIn("--proofreader-model", called_argv)
            self.assertIn("/tmp/pr.gguf", called_argv)
            self.assertIn("--judge-model", called_argv)

    def test_cli_main_server_subcommand_dispatches_with_prefix(self):
        """This is the one that exercises the 'server' prefix logic we added for the
        networked play feature. It must prefix 'server' so that skeleton_main
        detects it and calls run_server instead of the interactive loop."""
        with patch("lathe.main.skeleton_main") as mock_skel:
            lathe_main([
                "server",
                "--port", "12345",
                "--model", "/tmp/server.gguf",
                "--debug",
            ])
            mock_skel.assert_called_once()
            called_argv = mock_skel.call_args[0][0]
            self.assertEqual(called_argv[0], "server")
            self.assertIn("--port", called_argv)
            self.assertIn("12345", called_argv)
            self.assertIn("--debug", called_argv)

    def test_cli_main_server_mode_forwards_all_critic_models(self):
        with patch("lathe.main.skeleton_main") as mock_skel:
            lathe_main([
                "server",
                "--storyteller-model", "/tmp/st.gguf",
                "--judge-model", "/tmp/judge.gguf",
            ])
            called_argv = mock_skel.call_args[0][0]
            self.assertIn("--storyteller-model", called_argv)
            self.assertIn("--judge-model", called_argv)

    def test_full_end_to_end_mocked_game_through_lathe_main(self):
        """True integration test: drives a short mocked game all the way through
        lathe_main(["new", ...]) using patched input + captured stdout.

        This exercises the full CLI dispatcher (arg parsing, flag forwarding for
        the 3-beat models, call to skeleton_main), the sandbox bypass via env,
        client loading (mocked), narrator creation, and the entire run_conversation
        loop (desire -> Storyteller plan -> 3 beats with full Proofreader/Editor
        + plan/entity context -> Judge -> Epilogue).

        Uses the enhanced MockClient (which returns APPROVED for proof, structured
        plans for storyteller, assessments for judge, etc.) so the milestone logic
        runs to completion without any real model or network.

        This is the kind of test that would have caught the recent UnboundLocalError
        in the main dispatcher and verifies the whole integrated thing actually runs.
        """
        desire = "I want to fight a dragon."
        inputs = [
            desire,
            "I examine the locket and ask the villagers for info.",
            "I try to bargain with the dragon using wit instead of force.",
            "I seal the deal by performing the first comedy set in the lair.",
        ]
        buf = StringIO()
        with patch("builtins.input", side_effect=inputs):
            with patch("sys.stdout", buf):
                with patch.dict(os.environ, {"LATHE_SANDBOXED": "1"}):
                    with patch("lathe.llm.get_client", return_value=MockClient("full-cli-mock")):
                        with patch("lathe.skeleton.__main__.get_client", return_value=MockClient("full-cli-mock")):
                            with patch("lathe.skeleton.__main__.ensure_ollama_server"):
                                with patch(
                                    "lathe.skeleton.__main__.detect_available_backend",
                                    return_value=("ollama", None),
                                ):
                                    lathe_main(
                                        [
                                            "new",
                                            "--debug",
                                            "--log-prompts",
                                            "--no-auto-ollama",
                                            "--model",
                                            "mock-model",
                                        ]
                                    )

        output = buf.getvalue()
        self.assertIn("lathe new", output)
        self.assertIn(desire, output)
        # With the tuned MockClient the storyteller/judge/editing paths produce output
        self.assertIn("Beat 1", output)
        self.assertIn("Beat 2", output)
        self.assertIn("Beat 3", output)
        self.assertIn("Game Over", output)
        # No crash, full flow completed
        self.assertNotIn("Traceback", output)
        self.assertNotIn("UnboundLocalError", output)


if __name__ == "__main__":
    unittest.main()
