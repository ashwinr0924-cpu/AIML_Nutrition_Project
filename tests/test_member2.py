"""Acceptance tests for Member 2's data preparation, exact-day checks and CLI."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from aiml import load_catalogue, recommend, recheck_day
from aiml.catalogue import prepare
from aiml.json_io import read_json
from aiml.schema import Invalid
from aiml.service import validate_output

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/catalogue_source.json"


def run(*args):
    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True,
                          text=True, timeout=30)


class ImportTests(TestCase):
    def setUp(self):
        self.source = read_json(SOURCE)
        self.rice = next(f for f in self.source["nutrients"] if f["ingredient"] == "rice")
        self.link = next(f for f in self.source["evidence"] if f["ingredient"] == "rice")

    def test_round_trip_and_quality(self):
        original = deepcopy(self.source)
        cat, report = prepare(self.source)
        self.assertEqual(original, self.source)
        self.assertEqual(cat, load_catalogue())
        self.assertEqual(self.rice["reference_g"], 100)
        self.assertEqual(cat["ingredients"]["rice"]["per_100g"]["protein_g"], 2.69)
        self.assertEqual(set(report["incomplete"]), set(cat["ingredients"]))
        self.assertEqual(report["rejected"], {})
        self.assertEqual(report["preparation"]["rice"], "cooked")

    def assert_rejected(self):
        cat, report = prepare(self.source)
        self.assertIn("rice", report["rejected"])
        self.assertNotIn("rice", cat["ingredients"])
        self.assertIn("dal_rice", report["excluded_meals"])
        self.assertNotIn("dal_rice", cat["meals"])
        self.assertIn("oat_bowl", cat["meals"])

    def test_mismatched_units(self):
        self.rice["units"]["protein_g"] = "mg"
        self.assert_rejected()

    def test_invalid_or_inexact_weights(self):
        for weight in (False, 0, -100, 7, "150g"):
            with self.subTest(weight=weight):
                self.rice["reference_g"] = weight
                self.assert_rejected()

    def test_preparation_mismatch(self):
        self.link["preparation"] = "raw"
        self.assert_rejected()

    def test_duplicate_evidence(self):
        self.source["evidence"].append(deepcopy(self.link))
        self.assert_rejected()

    def test_conflicting_source_ids(self):
        self.rice["source_id"] = next(f["source_id"] for f in self.source["nutrients"] if f["ingredient"] == "millet")
        self.assert_rejected()
        self.assertIn("millet", prepare(self.source)[1]["rejected"])

    def test_evidence_unavailable(self):
        self.source["evidence"].remove(self.link)
        self.assert_rejected()

    def test_unknown_allergen_name(self):
        self.link["allergens"]["peanutt"] = "absent"
        self.assert_rejected()

    def test_named_contradictions(self):
        for item, key in (("bread", "wheat"), ("curd", "milk"),
                          ("egg", "egg"), ("sauce", "sesame")):
            with self.subTest(item=item):
                cat = load_catalogue()
                cat["ingredients"][item]["allergens"][key] = "absent"
                req = read_json(ROOT / "examples/baseline.json")
                req["profile"].update(diet="omnivore", allergies=[key])
                result = recommend(req, catalogue=cat)
                touched = [mid for mid, meal in cat["meals"].items() if item in meal["grams"]]
                self.assertTrue(touched)
                for mid in touched:
                    self.assertIn(item + ":CONTAINS:" + key, result["exclusions"][mid])

    def test_reject_synthetic(self):
        self.source["synthetic"] = True
        with self.assertRaises(Invalid):
            prepare(self.source)

    def test_cli_and_existing_directory(self):
        with TemporaryDirectory(dir=ROOT) as tmp:
            dest = Path(tmp) / "prepared"
            args = ("-m", "aiml.catalogue", SOURCE, dest)
            result = run(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(read_json(dest / "catalogue.json"), load_catalogue())
            self.assertEqual(read_json(dest / "quality.json")["meals"], 17)
            self.assertNotEqual(run(*args).returncode, 0)


class DraftTests(TestCase):
    def setUp(self):
        self.req = read_json(ROOT / "examples/baseline.json")
        self.first = recommend(self.req)["plans"][0]
        self.day = self.first["meals"].copy()

    def test_fixed_day_with_current_limits(self):
        r = recheck_day(self.req, self.day)
        self.assertEqual(r["plans"], [self.first])
        self.assertEqual(r["audit"]["examined"], 1)
        self.assertTrue(r["review_required"])
        self.req["daily_bounds"]["protein_g"]["min"] = 70
        r = recheck_day(self.req, self.day)
        self.assertEqual(r["status"], "NO_ELIGIBLE_OPTION")
        self.assertFalse(r["plans"])
        self.assertEqual(r["audit"]["failed_bounds"], {"protein_g:below_min": 1})

    def test_changed_evidence_blocks_exact_day(self):
        cat = load_catalogue()
        self.req["profile"]["allergies"] = ["milk"]
        for item in cat["ingredients"].values():
            if item["allergens"]["milk"] == "unknown":
                item["allergens"]["milk"] = "absent"  # isolated test override
        cat["ingredients"]["apple"]["allergens"].pop("milk")
        r = recheck_day(self.req, self.day, catalogue=cat)
        self.assertEqual(r["status"], "NO_ELIGIBLE_OPTION")
        self.assertTrue(r["exclusions"]["oat_apple"])
        self.assertEqual(r["audit"]["unresolved_slots"], ["breakfast"])
        self.assertEqual(r["audit"]["examined"], 0)
        self.assertFalse(r["plans"])

    def test_never_replace_invalid_edits(self):
        for bad in (None, {}, dict(self.day, lunch=[]), dict(self.day, lunch="oat_bowl"),
                    dict(self.day, dinner="unknown"), dict(self.day, approved=True)):
            with self.subTest(day=bad):
                r = recheck_day(self.req, bad)
                self.assertEqual(r["status"], "INVALID_INPUT")
                self.assertFalse(r["plans"])
        req = read_json(ROOT / "examples/replacement.json")
        self.assertEqual(recheck_day(req, self.day)["status"], "INVALID_INPUT")

    def test_blocked_cli_edit(self):
        p = run("demo.py", "allergy", "--check-day", "examples/edited_day.json", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        r = json.loads(p.stdout)
        self.assertFalse(r["plans"])
        self.assertEqual(r["audit"]["checked_day"]["breakfast"], "toast")
        self.assertIn("nuts:CONTAINS:peanut", r["exclusions"]["toast"])

    def test_duplicate_fields_are_rejected_at_cli(self):
        with TemporaryDirectory(dir=ROOT) as tmp:
            path = Path(tmp) / "profile.json"
            text = json.dumps(self.req).replace('"allergies":', '"allergies": ["soy"], "allergies":')
            path.write_text(text, encoding="utf-8")
            result = run("demo.py", "--input", path, "--json")
            self.assertEqual(result.returncode, 2)
            self.assertIn("Duplicate JSON field", result.stderr)
            self.assertEqual(result.stdout, "")

    def test_output_rejects_approval_and_duplicates(self):
        for key in ("active", "approved", "activated"):
            r = recommend(self.req)
            r[key] = True
            with self.assertRaises(RuntimeError):
                validate_output(r)
        r = recommend(self.req)
        r["plans"].append(r["plans"][0])
        with self.assertRaises(RuntimeError):
            validate_output(r)
