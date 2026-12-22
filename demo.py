"""Run from the package root. USDA nutrients and hypothetical profiles, not dietary advice."""
import argparse
import json
from pathlib import Path
from aiml import recommend, recheck_day
from aiml.json_io import read_json

ROOT = Path(__file__).resolve().parent
CASES = ("baseline", "returning", "replacement", "allergy", "impossible", "invalid")


def report(request, response):
    print(json.dumps(request, indent=2))
    print("\n" + response["status"] + " | " + response["message"])
    if response["status"] == "INVALID_INPUT":
        return
    print("Normalised allergies:", response["normalized_allergies"])
    print("Ranking:", "cold start" if response["cold_start"] else "recent history")
    print("\nEXCLUSIONS")
    for key, reasons in response["exclusions"].items():
        print(f"  {key:16} {', '.join(reasons)}")
    print("\nELIGIBLE MEALS  |  ingredient screen only, not standalone daily plans")
    for m in response["screened_meals"]:
        print(f"  {m['points']:>3}  {m['id']:16} {m['nutrients']['kcal']:7.2f} kcal  {m['reason']}")
    print("\nSEARCH", json.dumps(response["audit"]))
    if response["replacement"]:
        print("REPLACEMENT", response["replacement"])
    index = {m["id"]: m for m in response["screened_meals"]}
    for i, plan in enumerate(response["plans"], 1):
        print(f"\nDRAFT {i} | {plan['score']['total']} pts | {plan['explanation']}")
        for slot, key in plan["meals"].items():
            meal = index[key]
            print(f"  {slot:10} {meal['name']}  {meal['nutrients']}")
            if i == 1:
                print(" " * 13 + ", ".join(
                    f"{p['grams']}g {p['ingredient']} [{p['source_id']} / {p['evidence_id']}]"
                    for p in meal["portions"]))
        print("  DAY TOTAL", plan["daily_totals"])
    print("\nUSDA nutrients, test profile only. No plan is active.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", default="baseline", choices=CASES + ("all",))
    parser.add_argument("--input", type=Path, help="Use a custom synthetic JSON request")
    parser.add_argument("--check-day", type=Path, help="Recheck a fixed map of three meal IDs")
    parser.add_argument("--json", action="store_true", help="Machine-readable response")
    args = parser.parse_args()
    if args.check_day and args.case == "all":
        parser.error("Check a day against one profile at a time.")
    results = {}
    for name in (CASES if args.case == "all" and not args.input else (args.case,)):
        path = args.input or ROOT / "examples" / (name + ".json")
        try:
            request = read_json(path)
            if args.check_day:
                day = read_json(args.check_day)
        except (ValueError, OSError) as error:
            parser.error(str(error))
        result = recheck_day(request, day) if args.check_day else recommend(request)
        results[name] = result
        if not args.json:
            print("\n=== PS15  /  USDA SR LEGACY / TEST PROFILE  / ", path.stem, "===")
            report(request, result)
    if args.json:
        print(json.dumps(results if len(results) > 1 else result, indent=2, allow_nan=False))
    if len(results) == 1 and result["status"] == "INVALID_INPUT":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
