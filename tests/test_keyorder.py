import json
import tempfile
import unittest
from pathlib import Path

from jsonflow import keyorder, tasks
from jsonflow.validate import errors

REFUND = tasks.TASKS["refund"]


def replies(strict_by_mode):
    """A row whose reply in every cell scores what `strict_by_mode` says for its output mode."""
    return {"id": 0, "replies": {cell: {"strict": strict_by_mode[cell.split("/")[2]],
                                        "lenient": strict_by_mode[cell.split("/")[2]],
                                        "text": '{"eligible": true, "refund_total": 1}', "error": None}
                                 for cell in keyorder.cells()}}


class Requests(unittest.TestCase):
    def test_twelve_cells(self):
        self.assertEqual(12, len(set(keyorder.cells())))

    def test_schema_modes_share_the_prompt_and_differ_only_in_key_order(self):
        for wording in keyorder.WORDINGS:
            for order in keyorder.ORDERS:
                got = {mode: keyorder.request(REFUND, {}, wording, order, mode) for mode in keyorder.MODES}
                self.assertEqual(1, len({prompt for prompt, _ in got.values()}))
                self.assertIsNone(got["free"][1])
                self.assertEqual(["eligible", "refund_total"], list(got["decision_first"][1]["properties"]))
                self.assertEqual(["eligible", "refund_total"], got["decision_first"][1]["required"])
                self.assertEqual(["refund_total", "eligible"], list(got["dependent_first"][1]["properties"]))

    def test_comma_wording_in_declared_order_is_the_second_runs_prompt(self):
        from jsonflow import arms
        facts = {"units": 1}
        self.assertEqual(arms.request("free", REFUND, facts)[0],
                         keyorder.request(REFUND, facts, "comma", "dependent_first", "free")[0])

    def test_and_wording_names_the_keys_in_the_asked_order(self):
        prompt = keyorder.request(REFUND, {}, "and", "decision_first", "free")[0]
        self.assertIn("Policy: an order", prompt)
        self.assertIn("with the keys eligible and refund_total.", prompt)

    def test_priority_declares_its_decision_key_first(self):
        task = tasks.TASKS["priority"]
        schema = keyorder.request(task, {}, "comma", "decision_first", "dependent_first")[1]
        self.assertEqual(["escalate", "priority"], list(schema["properties"]))

    def test_every_key_is_covered(self):
        for name, task in tasks.TASKS.items():
            self.assertIn(keyorder.DECISION[name], task.answer_schema["properties"])

    def test_an_oracle_scores_correct_in_every_cell(self):
        item = REFUND.generate(1, seed=4051)[0]
        self.assertEqual([], errors(item["answer"], REFUND.answer_schema))
        def generate(prompt, schema):
            return {"text": json.dumps(item["answer"]), "finish_reason": "stop", "tokens": 1, "error": None}
        row = keyorder.run_item(generate, REFUND, item)
        self.assertTrue(all(r["strict"] for r in row["replies"].values()))


class Settings(unittest.TestCase):
    def test_committed_config_matches_the_plan(self):
        path = Path(__file__).resolve().parents[1] / "configs" / "key_order.json"
        settings = json.loads(path.read_text())
        self.assertEqual((100, 4051, 128), (settings["n"], settings["seed"], settings["max_tokens"]))
        self.assertEqual(6, len(settings["models"]))
        self.assertIn(keyorder.DISCOVERY, [m["name"] for m in settings["models"]])
        self.assertTrue(all(len(m["revision"]) == 40 for m in settings["models"]))


class Analysis(unittest.TestCase):
    def test_item_effect_is_decision_first_minus_dependent_first(self):
        row = replies({"free": False, "decision_first": True, "dependent_first": False})
        self.assertEqual(1.0, keyorder.effect(row))

    def test_first_key_reads_the_reply(self):
        self.assertEqual("eligible", keyorder.first_key('{"eligible": true, "refund_total": 1}', "refund"))
        self.assertEqual("refund_total", keyorder.first_key('x {"refund_total": 1, "eligible": true}', "refund"))
        self.assertIsNone(keyorder.first_key("no json", "refund"))

    def test_sign_flip_known_values(self):
        self.assertEqual(1.0, keyorder.sign_flip([0, 0, 0]))
        # all ten positive: only the two all-same-sign draws of 1024 are as extreme
        self.assertAlmostEqual(2 / 1024, keyorder.sign_flip([1.0] * 10), delta=0.0006)
        self.assertGreater(keyorder.sign_flip([1.0, -1.0] * 20), 0.99)

    def test_verdicts_follow_the_fixed_rules(self):
        yes, no = {"difference": 0.1, "p_holm": 0.01}, {"difference": 0.1, "p_holm": 0.2}
        other = ["a", "b", "c", "d", "e"]
        k1 = {keyorder.DISCOVERY: yes, **{m: no for m in other}}
        self.assertEqual("does not replicate", keyorder.generalises(k1))
        k1.update(a=yes, b=yes)
        self.assertEqual("replicates in some models, short of the rule", keyorder.generalises(k1))
        k1.update(c=yes)
        self.assertEqual("generalises", keyorder.generalises(k1))

    def test_summary_from_saved_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            for model in (keyorder.DISCOVERY, "other"):
                directory = Path(tmp) / model
                directory.mkdir()
                (directory / "meta.json").write_text(json.dumps({"tasks": {t: {"repeat_check": {"identical": 2, "of": 2}}
                                                                          for t in tasks.TASKS}}))
                row = replies({"free": True, "decision_first": True, "dependent_first": False})
                for name in tasks.TASKS:
                    (directory / f"{name}.jsonl").write_text("".join(
                        json.dumps({**row, "id": i}) + "\n" for i in range(5)))
            summary = keyorder.summarize(tmp)
        self.assertEqual(1.0, summary["models"]["other"]["k1"]["difference"])
        self.assertEqual(20, summary["models"]["other"]["k1"]["n"])
        self.assertEqual(1.0, summary["tasks"]["priority"]["difference"])
        self.assertEqual(6, summary["tests_in_family"])
        vs_free = summary["models"]["other"]["vs_free"]
        self.assertEqual(0.0, vs_free["decision_first"]["difference"])
        self.assertEqual(-1.0, vs_free["dependent_first"]["difference"])
        self.assertIn("Schema against no schema", keyorder.tables(summary))
        self.assertEqual(1.0, summary["models"]["other"]["strict"]["decision_first"])
        self.assertIn("priority", keyorder.tables(summary))
        self.assertIn("<svg", keyorder.figure(summary))

    def test_unknown_model_name_is_an_error(self):
        config = {"models": [{"name": "a"}, {"name": "b"}]}
        self.assertEqual([{"name": "b"}], keyorder.select(config, ["b"]))
        self.assertEqual(config["models"], keyorder.select(config, None))
        with self.assertRaisesRegex(ValueError, "a b"):
            keyorder.select(config, ["a b"])


class CommittedResults(unittest.TestCase):
    """The committed tables must be what the committed raw replies produce."""

    def test_committed_summary_matches_raw_replies(self):
        root = Path(__file__).resolve().parents[1] / "results" / "key_order"
        committed = json.loads((root / "summary.json").read_text())
        self.assertEqual(committed, json.loads(json.dumps(keyorder.summarize(root))))
        self.assertEqual((root / "tables.md").read_text(), keyorder.tables(committed))
        self.assertEqual((root / "figure.svg").read_text(), keyorder.figure(committed))


if __name__ == "__main__":
    unittest.main()
