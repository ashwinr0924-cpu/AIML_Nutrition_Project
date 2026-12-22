import json
from pathlib import Path
import unittest
from unittest.mock import patch

from aiml.service import recommend


class TopKTests(unittest.TestCase):
    def test_every_limit_matches_top_ten_prefix(self):
        request = json.loads((Path(__file__).parents[1] / "examples/baseline.json").read_text())
        full = recommend(dict(request, top_k=10))
        self.assertEqual(len(full["plans"]), 10)
        for k in range(1, 10):
            with self.subTest(k=k):
                out = recommend(dict(request, top_k=k))
                self.assertEqual(out["plans"], full["plans"][:k])
                self.assertEqual(out["audit"], full["audit"])

    def test_equal_scores_use_stable_ids(self):
        request = json.loads((Path(__file__).parents[1] / "examples/baseline.json").read_text())
        with patch("aiml.schedule.score_day", return_value=dict(total=0, meal_points=0, variety_bonus=0)):
            result = recommend(request)
        ids = [tuple(p["meals"].values()) for p in result["plans"]]
        self.assertEqual(len(ids), 3)
        self.assertEqual(ids, sorted(set(ids)))
