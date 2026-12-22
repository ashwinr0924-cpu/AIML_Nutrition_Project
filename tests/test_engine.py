"""Independent acceptance tests for the proposed PS15 engine contract."""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import json

from aiml import recommend, load_catalogue
from aiml.schema import Invalid
from aiml.nutrition import portion, violations
from aiml.ranking import points
from aiml.service import validate_output

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / "examples" / (name + ".json")).read_text(encoding="utf-8"))


class EngineTests(TestCase):
    def setUp(self):
        self.req = read("baseline")
        self.cat = load_catalogue()

    def call(self):
        return recommend(self.req, catalogue=self.cat)

    def reject(self):
        result = self.call()
        self.assertEqual(result["status"], "INVALID_INPUT")
        self.assertFalse(result["plans"])
        self.assertTrue(result["message"])

    def test_peanut_alias_and_high_preference(self):
        for alias in (" peanut ", "GROUNDNUT", "Ground-nuts", "peanut butter"):
            with self.subTest(alias=alias):
                self.req["profile"].update(allergies=[alias], preferences=["toast", "nuts"])
                r = self.call()
                self.assertIn("nuts:CONTAINS:peanut", r["exclusions"]["toast"])
                self.assertNotIn("toast", [m["id"] for m in r["screened_meals"]])

    def test_named_ingredient_vetoes_inconsistent_record(self):
        self.req["profile"]["allergies"] = ["peanut"]
        self.cat["ingredients"]["nuts"]["allergens"]["peanut"] = "absent"
        self.assertIn("toast", self.call()["exclusions"])

    def test_unknown_missing_may_contain(self):
        self.req = read("allergy")
        self.cat["ingredients"]["sauce"]["allergens"]["milk"]="may_contain"
        e = self.call()["exclusions"]
        self.assertIn("spice:UNKNOWN:peanut", e["spiced_dal"])
        self.assertIn("apricot:UNKNOWN:milk", e["snack"])
        self.assertIn("sauce:MAY_CONTAIN:milk", e["sesame"])

    def test_missing_evidence_or_ingredient(self):
        del self.cat["ingredients"]["oats"]["evidence_id"]
        del self.cat["ingredients"]["rice"]
        r = self.call()
        self.assertIn("oat_bowl", r["exclusions"])
        self.assertIn("dal_rice", r["exclusions"])

    def test_untrusted_catalogue(self):
        self.cat["synthetic"] = True
        self.reject()

    def test_unverified(self):
        self.cat["ingredients"]["oats"]["checked"] = False
        self.cat["meals"]["chana_rice"]["composition_checked"] = False
        e = self.call()["exclusions"]
        self.assertIn("oat_apple", e)
        self.assertIn("chana_rice", e)

    def test_missing_composition(self):
        self.cat["meals"]["chana_rice"]["grams"] = {}
        self.assertIn("chana_rice", self.call()["exclusions"])

    def test_diet(self):
        self.req["profile"].update(diet="vegan", allergies=[])
        e = self.call()["exclusions"]
        for key in ("egg_rice", "chicken_bowl", "yoghurt", "cottage_bowl"):
            self.assertIn(key, e)

    def test_all_declared_allergens(self):
        self.req["profile"]["allergies"] += ["soya", "eggs", "wheat"]
        r = self.call()
        self.assertFalse(r["plans"])
        excluded = set(r["exclusions"])
        self.assertTrue({"toast", "yoghurt", "egg_rice", "tofu_rice", "tofu_toast"} <= excluded)
        for day in r["plans"]:
            self.assertFalse(excluded.intersection(day["meals"].values()))

    def test_every_catalogue_allergen_state(self):
        for allergy in self.cat["ingredients"]["rice"]["allergens"]:
            for state in ("contains", "may_contain", "unknown", None, "invalid"):
                with self.subTest(allergy=allergy, state=state):
                    self.req["profile"]["allergies"] = [allergy]
                    self.cat["ingredients"]["rice"]["allergens"][allergy] = state
                    r = self.call()
                    for m in r["screened_meals"]:
                        self.assertNotIn("rice", [p["ingredient"] for p in m["portions"]])

    def test_portion(self):
        p = portion(self.cat["ingredients"]["rice"]["per_100g"], 150)
        self.assertEqual(p["kcal"], Decimal(195))
        self.assertEqual(p["protein_g"], Decimal("4.035"))

    def test_bad_portion(self):
        for value in (0, -1, 0.00001, True, "100", None, float("inf"), float("nan")):
            with self.assertRaises(Invalid):
                portion(self.cat["ingredients"]["rice"]["per_100g"], value)
        self.cat["meals"]["dal_rice"]["grams"]["rice"] = -1
        self.assertIn("dal_rice", self.call()["exclusions"])

    def test_bad_nutrients(self):
        for bad in (None, "10", -4, float("nan"), True):
            self.cat["ingredients"]["rice"]["per_100g"]["protein_g"] = bad
            self.assertIn("dal_rice", self.call()["exclusions"])
        del self.cat["ingredients"]["rice"]["per_100g"]["protein_g"]
        self.assertIn("dal_rice", self.call()["exclusions"])

    def test_no_early_rounding(self):
        bounds = {"kcal": {"max": Decimal("10.000")}}
        self.assertEqual(violations({"kcal": Decimal("10.0001")}, bounds), ["kcal:above_max"])
        self.assertFalse(violations({"kcal": Decimal("10")}, bounds))

    def test_reference_totals(self):
        p = self.call()["plans"][0]
        self.assertEqual(p["daily_totals"], {"kcal": 1740.7, "protein_g": 66.933,
                                              "carbs_g": 314.215, "fat_g": 26.825})
        self.assertEqual(p["score"]["variety_bonus"], 4)

    def test_all_plans_within_bounds(self):
        self.req["top_k"] = 10
        r = self.call()
        self.assertEqual(len(r["plans"]), 10)
        for day in r["plans"]:
            for key, pair in self.req["daily_bounds"].items():
                self.assertGreaterEqual(day["daily_totals"][key], pair.get("min", 0))
                self.assertLessEqual(day["daily_totals"][key], pair.get("max", float("inf")))

    def test_rank_is_stable_and_no_mutation(self):
        before = deepcopy((self.cat, self.req))
        first = self.call()
        self.assertEqual(first, self.call())
        self.assertEqual(before, (self.cat, self.req))
        scores = [p["score"]["total"] for p in first["plans"]]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_preferences(self):
        self.req["profile"]["preferences"] = ["tofu"]
        m = self.call()["screened_meals"][0]
        self.assertIn("tofu", m["matched"])
        self.assertEqual(points(2, False), points(20, False))
        self.assertGreater(points(1, False), points(1, True))

    def test_cold_start(self):
        self.assertTrue(self.call()["cold_start"])
        self.req["profile"]["recent"] = ["oat_apple"]
        self.assertFalse(self.call()["cold_start"])
        self.assertNotEqual(self.call()["plans"][0]["meals"]["breakfast"], "oat_apple")

    def test_review_and_provenance(self):
        r = self.call()
        self.assertTrue(r["review_required"])
        self.assertNotIn("approved", r)
        for m in r["screened_meals"]:
            self.assertTrue(m["reason"])
            self.assertTrue(all(p["source_id"] and p["evidence_id"] for p in m["portions"]))
        self.req["approved"] = True
        self.reject()

    def test_impossible(self):
        r = recommend(read("impossible"))
        self.assertEqual(r["status"], "NO_ELIGIBLE_OPTION")
        self.assertIn("kcal:above_max", r["message"])
        self.assertFalse(r["plans"])

    def test_empty_catalogue(self):
        self.cat["meals"] = {}
        self.assertEqual(len(self.call()["audit"]["unresolved_slots"]), 3)
        self.assertEqual(self.call()["status"], "NO_ELIGIBLE_OPTION")

    def test_search_limit(self):
        with patch("aiml.schedule.MAX_COMBINATIONS", 1):
            r = self.call()
            self.assertEqual(r["status"], "SEARCH_INCOMPLETE")
            self.assertFalse(r["plans"])

    def test_replacement_locks_other_slots(self):
        req = read("replacement")
        r = recommend(req)
        self.assertTrue(r["plans"])
        for plan in r["plans"]:
            for slot, mid in req["replace"]["current"].items():
                self.assertEqual(plan["meals"][slot] == mid, slot != "lunch")

    def test_replacement_not_possible(self):
        self.req = read("replacement")
        self.req["daily_bounds"] = {"kcal": {"max": 1}}
        self.assertEqual(self.call()["status"], "NO_ELIGIBLE_OPTION")

    def test_stale_locked_meal(self):
        self.req = read("replacement")
        self.req["profile"]["allergies"] = ["milk"]
        self.cat["ingredients"]["banana"]["allergens"]["milk"] = "unknown"
        r = self.call()
        self.assertEqual(r["status"], "NO_ELIGIBLE_OPTION")
        self.assertIn("breakfast", r["audit"]["unresolved_slots"])

    def test_skipped_is_not_disliked(self):
        self.req = read("replacement")
        def score():
            return next(m["points"] for m in self.call()["screened_meals"] if m["id"] == "tofu_rice")
        dislike = score()
        self.req["replace"]["feedback"] = "skipped"
        self.assertEqual(score(), dislike + 2)
        self.req["replace"]["feedback"] = "repeat"
        self.assertEqual(score(), dislike - 1)

    def test_wrong_replacement_id(self):
        self.req = read("replacement")
        self.req["replace"]["current"]["lunch"] = "oat_bowl"
        self.reject()

    def test_missing_or_wrong_profile(self):
        for bad in ({}, [], None, "adult", 5):
            self.req["profile"] = bad
            self.reject()

    def test_profile_fields(self):
        for key, bad in [("allergies", None), ("allergies", ["unknown"]),
                         ("allergies", "milk"), ("diet", "arbitrary"), ("adult", 1),
                         ("synthetic", False), ("preferences", [3]), ("recent", [{}])]:
            self.req = read("baseline")
            self.req["profile"][key] = bad
            self.reject()
        self.req = read("baseline")
        del self.req["profile"]["allergies"]
        self.reject()

    def test_bounds_and_k(self):
        for bad in ({}, {"kcal": {}}, {"kcal": {"min": 2, "max": 1}},
                    {"cal": {"max": 3}}, {"kcal": {"max": True}}):
            self.req["daily_bounds"] = bad
            self.reject()
        self.req = read("baseline")
        for k in (False, -1, 0, 11, 2.5):
            self.req["top_k"] = k
            self.reject()

    def test_output_guard(self):
        r = self.call()
        r["plans"][0]["meals"]["lunch"] = "chicken_bowl"
        with self.assertRaises(RuntimeError):
            validate_output(r)

    def test_reference_fixtures(self):
        for name in ("baseline", "returning", "replacement", "allergy", "impossible", "invalid"):
            with self.subTest(case=name):
                r = recommend(read(name))
                expected = read(name + ".expected")
                for key, value in expected.items():
                    self.assertEqual(r[key], value)
