"""Offline checks. No model files, Windows credentials or existing chats required."""

import unittest

import relay


def sample_model():
    return relay.ModelSpec("Sample", "sample.gguf", "a" * 64, "sample", 8192, 4096)


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.history = relay.History(":memory:")
        self.addCleanup(self.history.db.close)
        self.library = relay.ModelLibrary(self.history.db)

    def test_first_run_and_last_model_hidden(self):
        self.assertFalse(self.library.models)
        self.assertEqual(self.library.default, relay.NO_MODEL.name)
        item = self.library.add(sample_model())
        self.assertEqual(self.library.default, item.name)
        self.library.hide(item.name)
        self.assertEqual(self.library.default, relay.NO_MODEL.name)
        self.assertFalse(self.library.models)

    def test_reimport_by_hash_restores_limits_and_updates_path(self):
        item = self.library.add(sample_model())
        self.library.save(item.limits(2048, 512), default=True)
        self.library.hide(item.name)
        restored = self.library.add(sample_model()._replace(path="new.gguf"))
        self.assertEqual(restored.name, item.name)
        self.assertEqual(restored.path, "new.gguf")
        self.assertEqual(restored.inputs, 1536)
        self.assertEqual(len(self.library.models), 1)

    def test_model_limits_reserve_space_for_input(self):
        model = sample_model()
        self.assertEqual(model.limits(1024, 256).inputs, 768)
        for limits in [(1024, 257), (1024, 0), (8193, 256)]:
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                model.limits(*limits)

    def test_history_and_journal_survive_hiding_model(self):
        model = self.library.add(sample_model())
        chat, turn = self.history.start(None, [], model.name, "Which color?", config=model)
        self.assertFalse(relay.journal_rows(self.history.db))
        turn.update(answer="Pale blue", state="complete")
        self.history.save(turn)
        self.library.hide(model.name)
        saved = self.history.load(chat["id"])
        self.assertEqual(relay.conversation(saved)[0], [("Which color?", "Pale blue")])
        self.assertEqual(saved[0]["details"]["run"], model.snapshot())
        rows = relay.journal_rows(self.history.db, query='"PALE blue" color')
        self.assertEqual([row["id"] for row in rows], [turn["id"]])
        self.assertFalse(relay.journal_rows(self.history.db, query="orange"))
        self.assertFalse(relay.journal_rows(self.history.db, ids=[]))

    def test_invalid_journal_dates(self):
        for start, end in [("2025-02-29", ""), ("2025-04-15", "2025-04-14")]:
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                relay.journal_dates(start, end)


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.model = relay.cloud_config("OpenAI", "example-model", 4096, 512, [None] * 3)

    def test_excluding_history_omits_summary_and_recent_turns(self):
        prior = [("first", "one"), ("second", "two")]
        memory = {"covered": 1, "text": "old summary"}
        _, messages, _, info, _ = relay.cloud_input(
            self.model, prior, "current", memory, include=False
        )
        self.assertEqual(messages, [{"role": "user", "content": "current"}])
        self.assertEqual(info, dict(prior_used=0, prior_omitted=2, summarized_turns=0))

    def test_missing_price_does_not_report_free_usage(self):
        usage = relay.cloud_usage(self.model, {"input_tokens": 20, "output_tokens": 5})
        self.assertIsNone(usage["api_cost_usd"])
        self.assertEqual(usage["total_tokens"], 25)

    def test_rejects_key_like_model_id(self):
        with self.assertRaises(ValueError):
            relay.cloud_config("OpenAI", "sk-example", 4096, 512, [None] * 3)


class AuditTests(unittest.TestCase):
    def test_mismatched_output_count_is_flagged(self):
        turn = dict(
            usage=dict(prompt_tokens=2, fresh_prompt=1, cached_prompt=1,
                       output_tokens=1, total_tokens=3, eog_tokens=0,
                       prompt_eval_ms=1.25, decode_eval_ms=0.5, compute_ms=1.75),
            ids=dict(prompt=[1, 2], output=[3], eog=[]),
            run=sample_model().snapshot(),
        )
        self.assertEqual(relay.verify(turn), "pass")
        turn["ids"]["output"].append(4)
        self.assertEqual(relay.verify(turn), "review")


if __name__ == "__main__":
    unittest.main()
