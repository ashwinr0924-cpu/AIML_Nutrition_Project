"""Generate a standalone, printable evaluation record using only local test outputs."""
from html import escape
from pathlib import Path
from string import Template


def esc(value):
    return escape(str(value))


def table(headers, rows):
    headings = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{esc(cell)}</td>" for cell in row) + "</tr>"
                   for row in rows)
    return f'<div class="scroll"><table><thead><tr>{headings}</tr></thead><tbody>{body}</tbody></table></div>'


def render(results, matrix, quality, edit, summary):
    base = results["baseline"]
    best = base["plans"][0]
    index = {m["id"]: m for m in base["screened_meals"]}
    rows = []
    sources = []
    for slot, key in best["meals"].items():
        meal = index[key]
        n = meal["nutrients"]
        rows.append((slot.title(), meal["name"], n["kcal"], n["protein_g"],
                     n["carbs_g"], n["fat_g"], meal["points"]))
        for p in meal["portions"]:
            sources.append((meal["name"], p["ingredient"], p["grams"], p["source_id"], p["evidence_id"]))
    total = best["daily_totals"]
    points = best["score"]
    rows.append(("Day", "Including variety", total["kcal"], total["protein_g"],
                 total["carbs_g"], total["fat_g"], points["total"]))
    def fmt_count(audit):
        return f'{audit["feasible"]} / {audit["examined"]}' if audit else "No search"
    def describe(name, result):
        if name == "replacement":
            swap = result["replacement"]
            slot = swap["slot"]
            new = result["plans"][0]["meals"][slot]
            return f'{slot.title()} changed from {swap["removed"]} to {new}. Other slots held fixed.'
        if name == "returning":
            return "Vegan profile with recent meals. A repeat costs three points."
        if name == "baseline":
            return "Cold start. No declared allergies. USDA SR Legacy nutrients."
        return result["message"]
    cases = [(name.title(), r["status"].replace("_", " ").title(), fmt_count(r["audit"]),
              len(r["plans"]), describe(name, r)) for name, r in results.items()]
    cases.append(("Edited day", "Selection blocked", "No search", len(edit["plans"]), edit["message"]))
    exclusions = [(mid, ", ".join(items)) for mid, items in edit["exclusions"].items()]
    excluded = table(["Excluded meal ID", "Ingredient, reason and relevant allergen"], exclusions)
    bounds = base["daily_bounds"]
    checked = table(["Nutrient", "Minimum", "Day total", "Maximum"],
                    [(key, limit.get("min", "-"), total[key], limit.get("max", "-"))
                     for key, limit in bounds.items()])
    evidence = table(["Meal", "Ingredient", "Grams", "Nutrient record", "Identity reference only"], sources)
    counts = table(["Diet", "Profiles", "Returned drafts"],
                   [(key.title(), f'{v["profiles"]:,}', f'{v["drafts"]:,}')
                    for key, v in matrix["by_diet"].items()])
    decisions = table(["Scenario", "Result", "Feasible / checked", "Drafts", "What happened"], cases)
    plan = table(["Slot", "Meal", "kcal", "Protein (g)", "Carbs (g)", "Fat (g)", "Points"], rows)
    gaps = ", ".join(f"{food} ({', '.join(keys)})" for food, keys in quality["incomplete"].items())
    template = Path(__file__).with_name("report.html").read_text(encoding="utf8")
    return Template(template).substitute(
        summary=esc(summary), version=esc(matrix["catalogue"]), profiles=f'{matrix["profiles"]:,}',
        comparisons=f'{matrix["meal_decisions"]:,}', plans=f'{matrix["drafts"]:,}',
        violations=matrix["known_violations"], decisions=decisions, plan=plan, excluded=excluded,
        counts=counts, evidence=evidence, bounds=checked, gaps=esc(gaps),
        score=points["total"], meal_score=points["meal_points"], variety=points["variety_bonus"],
        explanation=esc(index[best["meals"]["breakfast"]]["reason"]),
        foods=quality["ingredients"], recipes=quality["meals"])
