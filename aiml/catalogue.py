"""Prepare USDA nutrient records and ingredient identity checks for the PS15 engine."""
import argparse
from collections import Counter
from decimal import Decimal, localcontext
import json
from pathlib import Path

from .json_io import read_json
from .schema import ALIASES, DIETS, NUTRIENTS, Invalid, fields, identifier, known_name, number, require, word
from .screen import screen
from .service import validate_catalogue

STATES = ("absent", "contains", "unknown", "may_contain")
UNITS = {"kcal": "kcal", "protein_g": "g", "carbs_g": "g", "fat_g": "g"}


def _unique(rows, key):
    values = [row.get(key) for row in rows]
    require(all(type(x) is str and x and x.strip() == x for x in values),
            "Missing or invalid " + key)
    counts = Counter(values)
    return {v for v, n in counts.items() if n > 1}


def _normalize(row):
    fields(row, ("ingredient", "name", "diet", "source_id", "preparation", "reference_g",
                 "units", "values", "checked"), label="nutrient row")
    word(row["name"])
    word(row["preparation"])
    require(row["checked"] is True, "Unverified nutrient record")
    require(row["diet"] in DIETS, "Unsupported diet")
    require(row["units"] == UNITS, "Missing or ambiguous nutrient units")
    fields(row["values"], NUTRIENTS, label="values")
    weight = number(row["reference_g"], "reference_g", positive=True)
    normalized = {}
    with localcontext() as ctx:
        ctx.prec = 40
        for key in NUTRIENTS:
            val = number(row["values"][key], key) * 100 / weight
            require(val <= 1_000_000 and val == val.quantize(Decimal("0.001")),
                    "Cannot represent per-100g value exactly at supported precision")
            normalized[key] = float(val)
    return normalized


def prepare(data):
    """Return a new catalogue plus an audit. Never modify the input or live catalogue."""
    fields(data, ("synthetic", "version", "nutrients", "evidence", "meals"), label="source")
    cat = dict(synthetic=data["synthetic"], version=data["version"],
               ingredients={}, meals=data["meals"])
    validate_catalogue(cat)
    foods, evidence = data["nutrients"], data["evidence"]
    for rows in (foods, evidence):
        require(type(rows) is list and all(type(row) is dict and
                identifier(row.get("ingredient")) for row in rows), "Invalid source rows")
    duplicates = _unique(foods, "ingredient") | _unique(evidence, "ingredient")
    duplicate_sources = _unique(foods, "source_id")
    duplicate_evidence = _unique(evidence, "evidence_id")
    by_id = {r["ingredient"]: r for r in evidence}
    report = dict(rejected={}, incomplete={}, excluded_meals={}, preparation={},
                  orphan_evidence=sorted(by_id.keys() - {f["ingredient"] for f in foods}))
    for row in foods:
        iid = row["ingredient"]
        try:
            require(iid not in duplicates, "Duplicate ingredient or evidence mapping")
            require(row["source_id"] not in duplicate_sources, "Duplicate nutrient source")
            values = _normalize(row)
            link = by_id.get(iid)
            require(link is not None, "Missing allergen evidence")
            fields(link, ("ingredient", "evidence_id", "preparation", "checked", "allergens"),
                   label="allergen evidence")
            require(link["evidence_id"] not in duplicate_evidence, "Duplicate evidence reference")
            require(link["checked"] is True and link["preparation"] == row["preparation"],
                    "Unverified evidence or preparation mismatch")
            states = link["allergens"]
            require(type(states) is dict and states.keys() <= ALIASES.keys()
                    and all(v in STATES for v in states.values()), "Invalid allergen mapping")
            named = known_name(row["name"])
            require(not named or states.get(named) == "contains", "Conflicting ingredient name")
            gaps = sorted(key for key in ALIASES if states.get(key, "unknown") == "unknown")
            if gaps:
                report["incomplete"][iid] = gaps
            report["preparation"][iid] = row["preparation"]
            cat["ingredients"][iid] = dict(name=row["name"], checked=True, diet=row["diet"],
                                          per_100g=values, source_id=row["source_id"],
                                          evidence_id=link["evidence_id"], allergens=dict(states))
        except Invalid as exc:
            report["rejected"][iid] = str(exc)
    # This pass tests recipe structure only. Every request runs its own full screen.
    _, blocked = screen(cat, {"diet": "omnivore", "allergies": []})
    report["excluded_meals"] = blocked
    cat["meals"] = {k: v for k, v in data["meals"].items() if k not in blocked}
    report.update(version=cat["version"], ingredients=len(cat["ingredients"]), meals=len(cat["meals"]))
    return cat, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="New directory for catalogue and quality report")
    args = parser.parse_args()
    try:
        cat, report = prepare(read_json(args.source))
        args.output.mkdir()
        for name, obj in (("catalogue.json", cat), ("quality.json", report)):
            with (args.output / name).open("x", encoding="utf-8") as dest:
                json.dump(obj, dest, indent=2, allow_nan=False)
        print(json.dumps(report, indent=2))
        return int(bool(report["rejected"] or report["excluded_meals"] or report["orphan_evidence"]))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
