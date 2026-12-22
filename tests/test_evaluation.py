"""Guard the independent comparison and offline report against misleading results."""
from html.parser import HTMLParser
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from aiml import load_catalogue, recommend, recheck_day
from aiml.catalogue import prepare
from aiml.json_io import read_json
from qa.report import render
from qa.safety_matrix import BLOCKED, evaluate
from aiml.schema import ALIASES

EX = Path(__file__).resolve().parents[1] / "examples"


class EvaluationTests(TestCase):
    def test_oracle_covers_supported_vocabulary(self):
        self.assertEqual(set(BLOCKED), set(ALIASES))

    def test_oracle_rejects_screen_failure(self):
        result = recommend(read_json(EX / "baseline.json"))
        result["screened_meals"].clear()
        with patch("qa.safety_matrix.recommend", return_value=result):
            with self.assertRaisesRegex(AssertionError, "Eligibility mismatch"):
                evaluate(load_catalogue())

    def test_oracle_detects_incorrect_totals(self):
        def corrupted(request, catalogue):
            r = recommend(request, catalogue=catalogue)
            r["plans"][0]["daily_totals"]["kcal"] += 1
            return r
        with patch("qa.safety_matrix.recommend", side_effect=corrupted):
            with self.assertRaisesRegex(AssertionError, "Nutrient mismatch"):
                evaluate(load_catalogue())

    def test_report_is_local_and_escapes_labels(self):
        cases = ("baseline", "returning", "replacement", "impossible", "invalid")
        results = {case: recommend(read_json(EX / (case + ".json"))) for case in cases}
        _, quality = prepare(read_json(EX / "catalogue_source.json"))
        edit = recheck_day(read_json(EX / "allergy.json"), read_json(EX / "edited_day.json"))
        for meal in results["baseline"]["screened_meals"]:
            meal["name"] = "<script>alert(1)</script>"
        stats = dict(catalogue="USDA-SR-Legacy-2018-04", profiles=1, meal_decisions=17,
                     drafts=1, known_violations=0, by_diet={})
        html = render(results, stats, quality, edit, "Test run")
        HTMLParser().feed(html)
        self.assertNotIn("<script", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("https://", html)
        self.assertIn("1740.7", html)
        self.assertIn("nuts:CONTAINS:peanut", html)
        self.assertIn("Blocked selection for breakfast", html)
