import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "skills" / "antigravity-local-usage" / "scripts" / "gemini_usage.py"
spec = importlib.util.spec_from_file_location("gemini_usage", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class UsageTests(unittest.TestCase):
    def test_normalize_model(self):
        self.assertEqual(module.normalize_model("gemini-4-hydrogen-high"), "gemini-4-hydrogen")
        self.assertEqual(module.normalize_model("gemini-4-hydrogen-d"), "gemini-4-hydrogen")

    def test_parse_file_deduplicates_step(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "transcript_full.jsonl"
            entries = [
        {"step_index": 1, "source": "MODEL", "created_at": "2026-12-20T00:00:00Z", "model": "gemini-4-neon-high", "input_tokens": 100, "cache_read_tokens": 900, "output_tokens": 20},
        {"step_index": 1, "source": "MODEL", "created_at": "2026-12-20T00:00:01Z", "model": "gemini-4-neon-high", "input_tokens": 120, "cache_read_tokens": 880, "output_tokens": 22},
            ]
            file.write_text("\n".join(json.dumps(item) for item in entries), encoding="utf-8")
            records = module.parse_file(file, "conversation", "Antigravity", "app")
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["input"], 120)
            self.assertEqual(records[0]["model"], "gemini-4-neon")

    def test_side_question_duplicate_is_removed_but_unique_call_stays(self):
        from datetime import datetime, timezone

        base = {
            "time": datetime(2026, 12, 20, tzinfo=timezone.utc),
            "model": "gemini-4-neon",
            "input": 100,
            "output": 20,
            "cache_read": 900,
            "cache_write": 0,
            "response": "same-response",
            "conversation": "main",
        }
        duplicate = {**base, "conversation": "side"}
        unique = {**base, "conversation": "side", "time": datetime(2026, 12, 20, 0, 1, tzinfo=timezone.utc), "response": "unique-response", "output": 21}
        records, removed = module.deduplicate_side_questions([base, duplicate, unique], {"main": {"side"}})
        self.assertEqual(removed, 1)
        self.assertEqual([record["conversation"] for record in records], ["main", "side"])
