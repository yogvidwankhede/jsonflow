import json
import unittest

from jsonflow import pipeline, tasks
from jsonflow.experiment import summarize
from jsonflow.validate import errors, extract_json


class JsonflowTests(unittest.TestCase):
    def test_extracts_json_from_fenced_prose(self):
        self.assertEqual({"a": {"b": 1}}, extract_json('Sure!\n```json\n{"a": {"b": 1}}\n```'))
        self.assertIsNone(extract_json("no json {here"))

    def test_validator_rejects_wrong_types_and_extras(self):
        bad = {"refund_total": True, "eligible": "yes", "note": 1}
        self.assertEqual(3, len(errors(bad, tasks.DECIDE)))
        self.assertEqual([], errors({"refund_total": 0, "eligible": False}, tasks.DECIDE))

    def test_perfect_model_scores_perfectly(self):
        item = tasks.generate(1)[0]
        replies = iter([json.dumps(item["facts"]), json.dumps(item["decision"])])
        result = pipeline.run(lambda *_: next(replies), item, tasks.EXTRACT, tasks.DECIDE)
        self.assertTrue(result["extract_correct"] and result["decide_correct"])

    def test_invalid_extraction_stops_the_pipeline(self):
        result = pipeline.run(lambda *_: "sorry", tasks.generate(1)[0], tasks.EXTRACT, tasks.DECIDE)
        self.assertEqual((False, False), (result["extract_valid"], result["decide_valid"]))

    def test_summary_counts_discordant_pairs(self):
        row = {"extract_valid": True, "extract_correct": True, "decide_valid": True, "decide_correct": True}
        s = summarize([dict(row, decide_correct=False)], [row])
        self.assertEqual(1, s["decide_correct"]["only_constrained"])


if __name__ == "__main__":
    unittest.main()
