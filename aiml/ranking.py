"""Preference and rotation are soft criteria. No clinical or predictive score."""
def points(match_count, recent):
    score = 4 * min(match_count, 2)
    if recent:
        score -= 3
    return score


def rank_meals(eligible, profile, meals):
    ranked = []
    for mid, item in eligible.items():
        matches = sorted(item["labels"] & profile["preferences"])
        repeated = mid in profile["recent"]
        score = points(len(matches), repeated)
        reason = ("Matches " + ", ".join(matches)) if matches else "No explicit preference match"
        reason += "; recent meal (-3)" if repeated else "; no recent repeat penalty"
        change = profile["change"]
        if change and item["display"]["slot"] == change["slot"]:
            old = meals[change["current"][change["slot"]]]
            if change["feedback"] == "repeat" and old.get("group") == item["display"]["group"]:
                score -= 3
                reason += "; same base as repeated meal (-3)"
            if change["feedback"] == "disliked" and type(old.get("grams")) is dict:
                overlap = (set(old["grams"]) & set(meals[mid]["grams"])) - {"oil", "veg"}
                if overlap:
                    score -= 2
                    reason += "; shares main ingredients with disliked meal (-2)"
        ranked.append(dict(**item["display"], matched=matches, points=score, reason=reason))
    return sorted(ranked, key=lambda row: (-row["points"], row["id"]))


def score_day(ids, lookup):
    base = sum(lookup[mid]["points"] for mid in ids)
    variety = 2 * (len({lookup[mid]["group"] for mid in ids}) - 1)
    return {"meal_points": base, "variety_bonus": variety, "total": base + variety}
