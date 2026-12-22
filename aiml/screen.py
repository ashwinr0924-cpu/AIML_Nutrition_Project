"""Screen every declared component. Missing evidence is never negative evidence."""
from .schema import (DIETS, SLOTS, Invalid, identifier, known_name, require, word)
from .nutrition import add, portion, public


def check_food(food, profile):
    if type(food) is not dict:
        return ["MISSING_INGREDIENT"]
    if food.get("checked") is not True:
        return ["UNCHECKED_RECORD"]
    for k in ("source_id", "evidence_id", "name"):
        if not isinstance(food.get(k), str) or not food[k].strip():
            return ["MISSING_" + k.upper()]
    reasons = []
    diet = food.get("diet")
    if diet not in DIETS or DIETS.index(diet) > DIETS.index(profile["diet"]):
        reasons.append("DIET_CONFLICT_OR_UNKNOWN")
    metadata = food.get("allergens")
    # A known ingredient name vetoes contradictory metadata, never clears a food.
    named = known_name(food["name"])
    for key in profile["allergies"]:
        state = metadata.get(key) if type(metadata) is dict else None
        if key == named or state == "contains":
            reasons.append("CONTAINS:" + key)
        elif state == "may_contain":
            reasons.append("MAY_CONTAIN:" + key)
        elif state != "absent":
            reasons.append("UNKNOWN:" + key)
    return reasons


def screen_one(mid, meal, ingredients, profile):
    require(type(meal) is dict and meal.get("slot") in SLOTS, "INVALID_SLOT")
    require(meal.get("composition_checked") is True, "UNVERIFIED_COMPOSITION")
    parts = meal.get("grams")
    require(type(parts) is dict and 0 < len(parts) <= 50, "MISSING_COMPOSITION")
    tags = meal.get("tags")
    require(type(tags) is list and len(tags) <= 30, "INVALID_TAGS")
    labels = {word(x) for x in tags} | {word(mid)}
    group = word(meal.get("group"))
    word(meal.get("name"))
    issues, values, sources = [], [], []
    for iid, grams in parts.items():
        require(identifier(iid), "INVALID_INGREDIENT_ID")
        food = ingredients.get(iid)
        reasons = check_food(food, profile)
        if reasons:
            issues.extend(iid + ":" + r for r in reasons)
            continue
        try:
            values.append(portion(food.get("per_100g"), grams))
        except Invalid as exc:
            issues.append(iid + ":INVALID_NUTRITION_OR_PORTION:" + str(exc))
            continue
        labels.add(word(iid))
        sources.append({"ingredient": iid, "grams": grams,
                        "source_id": food["source_id"], "evidence_id": food["evidence_id"]})
    if issues:
        return None, issues
    totals = add(values)
    display = dict(id=mid, name=meal["name"], slot=meal["slot"],
                   portions=sources, nutrients=public(totals), group=group)
    return dict(display=display, totals=totals, labels=labels), []


def screen(catalogue, profile):
    eligible, excluded = {}, {}
    for mid, meal in sorted(catalogue["meals"].items()):
        try:
            record, issues = screen_one(mid, meal, catalogue["ingredients"], profile)
        except Invalid as exc:
            record, issues = None, [str(exc)]
        if issues:
            excluded[mid] = issues
        else:
            eligible[mid] = record
    return eligible, excluded
