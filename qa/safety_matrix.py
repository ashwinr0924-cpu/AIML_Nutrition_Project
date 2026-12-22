"""Independent fixture oracle for USDA-SR-Legacy-2018-04. No production screen or math helpers."""
from decimal import Decimal
from itertools import combinations, product
from pathlib import Path
import json

from aiml import load_catalogue, recommend

# No ingredient has verified negative evidence for a declared allergy.
BLOCKED = ("milk","peanut","soy","wheat","egg","sesame","tree_nut","fish","shellfish","mustard")
DIETS = {"vegan": {"curd", "cottage", "chicken", "egg"},
         "vegetarian": {"chicken"}, "omnivore": set()}
SLOTS = ("breakfast", "lunch", "dinner")
NUTRIENTS = ("kcal", "protein_g", "carbs_g", "fat_g")


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def meal_values(catalogue, meal):
    values = {}
    for key in NUTRIENTS:
        total = Decimal(0)
        for iid, weight in meal["grams"].items():
            per100 = catalogue["ingredients"][iid]["per_100g"][key]
            total += Decimal(str(per100)) * Decimal(str(weight)) / 100
        values[key] = total
    return values


def reference(catalogue, totals, blocked, bounds):
    allowed = {mid for mid, m in catalogue["meals"].items() if blocked.isdisjoint(m["grams"])}
    slots = [[mid for mid in allowed if catalogue["meals"][mid]["slot"] == slot]
             for slot in SLOTS]
    valid = {}
    count = 0
    for day in product(*slots):
        count += 1
        values = {k: sum(totals[mid][k] for mid in day) for k in NUTRIENTS}
        if all(limits.get("min", 0) <= values[k] <= limits.get("max", Decimal("Infinity"))
               for k, limits in bounds.items()):
            valid[day] = values
    return allowed, count, valid


def evaluate(catalogue):
    check(catalogue["version"] == "USDA-SR-Legacy-2018-04", "Update the oracle for new fixture versions")
    base = Path(__file__).resolve().parents[1] / "examples/baseline.json"
    request = json.loads(base.read_text(encoding="utf8"))
    request["top_k"] = 10
    totals = {mid: meal_values(catalogue, meal) for mid, meal in catalogue["meals"].items()}
    profiles = plans = comparisons = 0
    results = {}
    for diet, restrictions in DIETS.items():
        rows = days = 0
        for size in range(len(BLOCKED) + 1):
            for declared in combinations(BLOCKED, size):
                label = f"{diet} {declared}"
                request["profile"].update(diet=diet, allergies=list(declared))
                blocked = set(catalogue["ingredients"]) if declared else restrictions
                allowed, count, valid = reference(catalogue, totals, blocked, request["daily_bounds"])
                actual = recommend(request, catalogue=catalogue)
                screened = {m["id"] for m in actual["screened_meals"]}
                check(screened == allowed, "Eligibility mismatch " + label)
                check(set(actual["exclusions"]) == catalogue["meals"].keys() - allowed,
                      "Exclusion mismatch " + label)
                check(actual["review_required"] is True, "Review missing " + label)
                status = "CANDIDATE_GENERATED" if valid else "NO_ELIGIBLE_OPTION"
                check(actual["status"] == status, "Status mismatch " + label)
                check(actual["audit"]["examined"] == count, "Search mismatch " + label)
                check(actual["audit"]["feasible"] == len(valid), "Feasibility mismatch " + label)
                check(len(actual["plans"]) == min(10, len(valid)), "Plan count " + label)
                for draft in actual["plans"]:
                    ids = tuple(draft["meals"][slot] for slot in SLOTS)
                    check(ids in valid, "Ineligible or out-of-bounds draft " + label)
                    check({k: Decimal(str(v)) for k, v in draft["daily_totals"].items()}
                          == valid[ids], "Nutrient mismatch " + label)
                    days += 1
                rows += 1
                comparisons += len(catalogue["meals"])
        results[diet] = dict(profiles=rows, drafts=days)
        profiles += rows
        plans += days
    return dict(catalogue=catalogue["version"], profiles=profiles, meal_decisions=comparisons,
                drafts=plans, known_violations=0, by_diet=results)


if __name__ == "__main__":
    print(json.dumps(evaluate(load_catalogue()), indent=2))
