import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest import mock
from pathlib import Path

from jsonflow import analyze, arms, config, experiment, figure, pilot_check, reproduce, stats, tasks
from jsonflow.validate import errors, last_json, lenient_correct, strict_correct

REFUND = tasks.TASKS["refund"]


def oracle(item, task):
    """A model that always answers correctly, in whatever shape the request asks for."""
    def generate(prompt, schema):
        if "with the keys " + ", ".join(task.facts_schema["properties"]) in prompt:
            text = json.dumps(item["facts"])
        elif schema and "reasoning" in schema["properties"]:
            text = json.dumps({"reasoning": "r", **item["answer"]})
        else:
            text = json.dumps(item["answer"])
        return {"text": text, "finish_reason": "stop", "tokens": 1, "error": None}
    return generate


class Parsing(unittest.TestCase):
    def test_last_top_level_object_wins(self):
        text = 'First guess {"a": 1}. Final:\n```json\n{"a": {"b": 2}}\n```'
        self.assertEqual({"a": {"b": 2}}, last_json(text))
        self.assertIsNone(last_json("no json {here"))

    def test_validator_rejects_wrong_types_and_extras(self):
        bad = {"refund_total": True, "eligible": "yes", "note": 1}
        self.assertEqual(3, len(errors(bad, REFUND.answer_schema)))

    def test_strict_ignores_only_the_reasoning_key(self):
        gold = {"refund_total": 0, "eligible": False}
        reply = json.dumps({"reasoning": "late", **gold})
        self.assertTrue(strict_correct(reply, gold, REFUND.answer_schema))
        extra = json.dumps({"note": "x", **gold})
        self.assertFalse(strict_correct(extra, gold, REFUND.answer_schema))
        self.assertTrue(lenient_correct(extra, gold))

    def test_lenient_still_requires_the_gold_type(self):
        self.assertFalse(lenient_correct('{"eligible": 0}', {"eligible": False}))


class Tasks(unittest.TestCase):
    def test_items_are_deterministic_and_gold_answers_fit_their_schema(self):
        for task in tasks.TASKS.values():
            items = task.generate(50, seed=999)
            self.assertEqual(items, task.generate(50, seed=999), task.name)
            for item in items:
                self.assertEqual([], errors(item["answer"], task.answer_schema), task.name)
                self.assertEqual([], errors(item["facts"], task.facts_schema), task.name)

    def test_both_sides_of_every_rule_occur(self):
        for task in tasks.TASKS.values():
            items = task.generate(100, seed=2026)
            for key in task.answer_schema["properties"]:
                self.assertGreater(len({i["answer"][key] for i in items}), 1, (task.name, key))

    def test_credit_is_capped(self):
        self.assertEqual({"credit": 30, "eligible": True},
                         tasks.credit_answer(promised_days=2, actual_days=12, per_day=5, cap=30))
        self.assertEqual({"credit": 0, "eligible": False},
                         tasks.credit_answer(promised_days=5, actual_days=4, per_day=5, cap=30))


class Arms(unittest.TestCase):
    def test_every_arm_scores_an_oracle_as_correct(self):
        for task in tasks.TASKS.values():
            item = task.generate(1, seed=999)[0]
            row = experiment.run_item(oracle(item, task), task, item)
            self.assertEqual(set(arms.ARMS) | set(experiment.PIPELINE_ARMS), set(row["arms"]))
            for name, result in row["arms"].items():
                self.assertTrue(result["strict"], (task.name, name))

    def test_schema_arm_reuses_the_free_prompt(self):
        item = REFUND.generate(1, seed=999)[0]
        free = arms.request("free", REFUND, item["facts"])
        schema = arms.request("schema", REFUND, item["facts"])
        flipped = arms.request("schema_flipped", REFUND, item["facts"])
        self.assertEqual(free[0], schema[0])
        self.assertEqual(free[0], flipped[0])
        self.assertIsNone(free[1])
        self.assertEqual(list(schema[1]["properties"])[::-1], list(flipped[1]["properties"]))

    def test_reasoning_field_comes_first(self):
        prompt, schema = arms.request("schema_field", REFUND, {})
        self.assertEqual("reasoning", list(schema["properties"])[0])
        self.assertEqual("reasoning", schema["required"][0])

    def test_reason_then_format_sees_the_free_reasoning(self):
        seen = []
        def generate(prompt, schema):
            seen.append(prompt)
            return {"text": "WORKING-MARKER", "finish_reason": "stop", "tokens": 1, "error": None}
        experiment.run_item(generate, REFUND, REFUND.generate(1, seed=999)[0])
        self.assertEqual(1, sum("WORKING-MARKER" in p for p in seen))


class Stats(unittest.TestCase):
    def test_mcnemar_known_value(self):
        self.assertAlmostEqual(0.0009765625 * 2, stats.mcnemar_exact(10, 0))
        self.assertEqual(1.0, stats.mcnemar_exact(0, 0))

    def test_holm_is_monotone_and_capped(self):
        self.assertEqual([0.03, 0.08, 0.08], [round(p, 6) for p in stats.holm([0.01, 0.04, 0.05])])
        self.assertEqual([1.0, 1.0], stats.holm([0.9, 0.8]))

    def test_paired_difference_and_interval(self):
        a, b = [False] * 80 + [True] * 20, [True] * 100
        result = stats.compare(a, b)
        self.assertEqual((80, 0), (result["gained"], result["lost"]))
        self.assertAlmostEqual(0.8, result["difference"])
        self.assertLess(result["ci"][0], 0.8)
        self.assertGreater(result["ci"][1], 0.8)

    def test_decision_rule(self):
        self.assertEqual("supported", analyze.verdict(True, True))
        self.assertEqual("partly supported", analyze.verdict(False, True))
        self.assertEqual("not supported", analyze.verdict(False, False))


class Running(unittest.TestCase):
    def test_interrupted_run_resumes_without_repeating_items(self):
        calls = []
        def generate(prompt, schema):
            calls.append(1)
            return {"text": "", "finish_reason": "stop", "tokens": 0, "error": None}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "refund.jsonl"
            experiment.run_task(generate, REFUND, 2, 999, path)
            first = len(calls)
            path.write_text(path.read_text() + '{"id": 2, "ar')  # a write cut short
            experiment.run_task(generate, REFUND, 3, 999, path)
            self.assertEqual(first + first // 2, len(calls))
            self.assertEqual([0, 1, 2], [r["id"] for r in experiment.read_rows(path)])


class Config(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1]

    def test_committed_configs_are_valid_and_match_the_plan(self):
        for path in sorted((self.ROOT / "configs").glob("*.json")):
            if path.name != "key_order.json":  # read by jsonflow.keyorder, checked in its tests
                config.load(path)
        v2 = config.load(self.ROOT / "configs" / "v2.json")
        self.assertEqual((100, 2026, 768), (v2["n"], v2["seed"], v2["max_tokens"]))
        self.assertEqual(list(arms.ARMS), v2["arms"])
        self.assertEqual(list(tasks.TASKS), v2["tasks"])
        self.assertEqual(4, len(v2["models"]))

    def test_unknown_names_and_unmet_dependencies_are_rejected(self):
        good = json.loads((self.ROOT / "configs" / "v2.json").read_text())
        for change in ({"tasks": ["nope"]}, {"arms": ["reason_then_format"]}, {"typo": 1}):
            with self.assertRaises(ValueError, msg=change):
                config.check({**good, **change})

    def test_server_command_always_applies_schemas(self):
        v2 = config.load(self.ROOT / "configs" / "v2.json")
        with tempfile.TemporaryDirectory() as empty:
            for model in v2["models"]:
                command = reproduce.server_command("sglang", v2, model, 1234, Path(empty))
                self.assertIn("--mlx-enable-sampling", command)
                self.assertEqual(model["repo"], command[command.index("--model-path") + 1])
                self.assertEqual(model["revision"], command[command.index("--revision") + 1])

    def test_a_cached_revision_is_served_from_disk(self):
        # SGLang asks the Hub for the file list when given a repo id, which fails offline.
        v2 = config.load(self.ROOT / "configs" / "v2.json")
        model = {"name": "m", "repo": "org/m", "revision": "abc"}
        with tempfile.TemporaryDirectory() as cache:
            snapshot = Path(cache) / "models--org--m" / "snapshots" / "abc"
            snapshot.mkdir(parents=True)
            command = reproduce.server_command("sglang", v2, model, 1234, Path(cache))
            self.assertEqual(str(snapshot), command[command.index("--model-path") + 1])
            self.assertNotIn("--revision", command)

    def test_a_subset_of_arms_runs_without_the_others(self):
        item = REFUND.generate(1, seed=999)[0]
        row = experiment.run_item(oracle(item, REFUND), REFUND, item, ["free", "schema"], with_pipeline=False)
        self.assertEqual({"free", "schema"}, set(row["arms"]))


class PilotCheck(unittest.TestCase):
    def test_items_are_the_pilot_items(self):
        items = pilot_check.items()
        self.assertEqual(120, len(items))
        self.assertEqual(
            "Hi, I bought 5 of your camera units at $315 each. They were delivered 29 days ago and one "
            "arrived damaged. I want my money back for the whole order.", items[0]["ticket"])
        self.assertEqual({"refund_total": 0, "eligible": False}, items[119]["answer"])

    def test_the_two_wordings_differ_only_in_text(self):
        item = pilot_check.items()[0]
        requests = pilot_check.requests(item["facts"])
        self.assertEqual({"pilot_free", "pilot_schema", "pilot_flipped", "v2_free", "v2_schema"}, set(requests))
        self.assertIn("keys refund_total and eligible", requests["pilot_free"][0])
        self.assertEqual(requests["pilot_free"][0], requests["pilot_schema"][0])
        self.assertEqual(requests["v2_free"][0], requests["v2_schema"][0])
        self.assertIsNone(requests["pilot_free"][1])
        self.assertEqual(requests["pilot_schema"][1], requests["v2_schema"][1])

    def test_the_flipped_arm_only_changes_the_order_the_schema_forces(self):
        requests = pilot_check.requests(pilot_check.items()[0]["facts"])
        (prompt, flipped), (_, original) = requests["pilot_flipped"], requests["pilot_schema"]
        self.assertEqual(prompt, requests["pilot_schema"][0])
        self.assertEqual(["eligible", "refund_total"], list(flipped["properties"]))
        self.assertEqual(original["properties"], flipped["properties"])


class CommittedPilotCheck(unittest.TestCase):
    def test_summary_matches_the_raw_replies(self):
        out = Path(__file__).resolve().parents[1] / "results" / "v2" / "pilot_check"
        if not (out / "summary.json").exists():
            self.skipTest("no committed pilot check")
        rows = experiment.read_rows(out / "replies.jsonl")
        self.assertEqual(json.loads((out / "summary.json").read_text()),
                         json.loads(json.dumps(pilot_check.summarize(rows))))


class Figure(unittest.TestCase):
    def test_one_labelled_bar_per_model_and_arm(self):
        rates = {"free": {"strict": 0.25}, "schema": {"strict": 0.5}}
        svg = figure.svg({"models": {"m1": {"n": 4, "arms": rates}, "m2": {"n": 4, "arms": rates}}})
        ET.fromstring(svg)  # well-formed
        self.assertEqual(4, svg.count('class="bar"'))
        for text in ("m1 (n = 4)", "m2 (n = 4)", ">25<", ">50<", ">schema<"):
            self.assertIn(text, svg)


class FigureExtension(unittest.TestCase):
    def test_a_newly_registered_arm_is_drawn_in_its_own_colour(self):
        mine = arms.Arm(lambda task, head, reasoning: (head, None))
        with mock.patch.dict(arms.ARMS, {"mine": mine}):
            svg = figure.svg({"models": {"m": {"n": 1, "arms": {"mine": {"strict": 1.0}}}}})
        self.assertIn(">mine<", svg)
        self.assertIn(f'fill="{figure.FREE}"/>\n', svg.split('class="bar"')[1])


class Baseline(unittest.TestCase):
    def test_majority_is_the_share_of_the_most_common_gold_answer(self):
        answers = [{"a": 1}, {"a": 2}, {"a": 1}, {"a": 1}]
        self.assertEqual(analyze.majority_share(answers), 0.75)


class Results(unittest.TestCase):
    """The committed tables must be what the committed raw replies produce."""

    def test_committed_summary_matches_raw_results(self):
        root = Path(__file__).resolve().parents[1] / "results" / "v2"
        if not (root / "summary.json").exists():
            self.skipTest("no committed run")
        committed = json.loads((root / "summary.json").read_text())
        self.assertEqual(committed, json.loads(json.dumps(analyze.summarize(root))))
        self.assertEqual((root / "tables.md").read_text(), analyze.tables(committed))
        self.assertEqual((root / "figure.svg").read_text(), figure.svg(committed))


if __name__ == "__main__":
    unittest.main()
