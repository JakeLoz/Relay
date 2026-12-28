"""Offline checks. No model weights or existing chats required."""

import csv
import json
from pathlib import Path
import tempfile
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

    def test_only_local_models_are_available_after_upgrade(self):
        db = self.history.db
        self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='api_models'").fetchone())
        db.execute("CREATE TABLE api_models(provider TEXT, model TEXT)")
        db.execute("INSERT INTO api_models VALUES('Old', 'remote')")
        db.execute("INSERT INTO preferences VALUES('default_model','Old · remote')")
        self.library.reload()
        self.assertEqual(self.library.default, relay.NO_MODEL.name)
        item = self.library.add(sample_model())
        self.assertEqual(list(self.library.models), [item.name])
        self.assertEqual(self.library.default, item.name)

    def test_resume_legacy_chat_locally_and_export(self):
        chat, turn = self.history.start(None, [], "Old · remote", "Question")
        turn["details"]["run"] = dict(model="Old · remote", provider="Old", model_id="remote")
        turn.update(answer="Old answer", state="complete",
                    usage=dict(prompt_tokens=5, output_tokens=2, total_tokens=7,
                               compute_ms=None, api_cost_usd=0.02, cost_basis="estimated"))
        self.history.save(turn)
        local = self.library.add(sample_model())
        chat, reply = self.history.start(chat, [turn], local.name, "Next", config=local)
        self.assertEqual(reply["details"]["run"], local.snapshot())
        saved = self.history.load(chat["id"])
        self.assertEqual(relay.conversation(saved)[0], [("Question", "Old answer")])
        self.assertEqual(relay.verify(saved[0]), "legacy")
        self.assertEqual(relay.totals(saved)["total_tokens"], 7)
        self.assertEqual(set(relay.usage_model(relay.history_calls(self.history.db))), {"Old · remote", local.name})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "audit.csv"
            relay.export_audit(path, chat, saved)
            with path.open(encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                self.assertEqual(reader.fieldnames[-1], "model_sha256")
                self.assertEqual([r["check"] for r in reader], ["legacy", "unmeasured"])
            path = Path(folder) / "audit.json"
            relay.export_audit(path, chat, saved, detailed=True)
            report = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(report["schema"], 5)
            self.assertNotIn("api_cost_usd", report["turns"][0])
            self.assertNotIn("provider", report["turns"][0])
            self.assertEqual(report["turns"][1]["model_sha256"], local.sha256)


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
