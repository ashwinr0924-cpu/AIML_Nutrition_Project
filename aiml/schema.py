"""Closed request vocabulary. Reject ambiguous inputs rather than guessing."""
from decimal import Decimal
import re

SLOTS = ("breakfast", "lunch", "dinner")
NUTRIENTS = ("kcal", "protein_g", "carbs_g", "fat_g")
DIETS = ("vegan", "vegetarian", "omnivore")
ALIASES = {
    "peanut": ("peanuts", "groundnut", "groundnuts", "ground nut", "ground nuts",
               "peanut butter", "groundnut butter", "ground nut butter", "groundnut paste", "arachis hypogaea"),
    "milk": ("dairy", "cow milk", "cow's milk", "casein", "whey", "paneer", "curd", "plain curd", "cottage cheese"),
    "soy": ("soya", "soybean", "soybeans", "tofu"),
    "egg": ("eggs", "egg white", "boiled egg"),
    "tree_nut": ("tree nuts", "tree nut", "almond", "cashew", "walnut"),
    "sesame": ("til", "tahini", "sesame sauce"), "wheat": ("atta", "wheat bread"),
    "fish": (), "shellfish": (), "mustard": ()
}


class Invalid(ValueError):
    """Expected validation failure. Do not echo profile data to logs."""


def require(ok, message):
    if not ok:
        raise Invalid(message)


def fields(obj, required, optional=(), label="object"):
    require(type(obj) is dict and set(required) <= obj.keys()
            and obj.keys() <= set(required) | set(optional),
            f"{label}: missing or unexpected field; expected {', '.join(required)}")


def number(value, label, *, positive=False):
    require(type(value) in (int, float) and 0 <= value <= 1_000_000,
            f"{label}: expected finite nonnegative number up to 1000000")
    result = Decimal(str(value))
    require(result.as_tuple().exponent >= -3, f"{label}: at most three decimals")
    require(not positive or result > 0, f"{label}: must be positive")
    return result


def word(x):
    require(type(x) is str and 0 < len(x) <= 80 and x.strip(), "Invalid label")
    label = " ".join(x.casefold().replace("-", " ").replace("_", " ").split())
    require(label, "Empty normalized label")
    return label


def identifier(x):
    return type(x) is str and re.fullmatch(r"[a-z][a-z0-9_]{0,63}", x) is not None


def known_name(name):
    normalized = word(name)
    for key, synonyms in ALIASES.items():
        if normalized == word(key) or normalized in synonyms:
            return key
    return None


def parse(request):
    fields(request, ("profile", "daily_bounds"), ("top_k", "replace"), "request")
    p = request["profile"]
    fields(p, ("adult", "synthetic", "diet", "allergies"),
           ("preferences", "recent"), "profile")
    require(p["adult"] is True and p["synthetic"] is True, "Only adult test profiles are supported")
    require(p["diet"] in DIETS, "Unsupported diet")
    for k in ("allergies", "preferences", "recent"):
        a = p.get(k, [])
        require(type(a) is list and len(a) <= 100, f"{k}: expected list of up to 100")
    allergies = {known_name(x) for x in p["allergies"]}
    require(None not in allergies, "Unsupported allergen; clarify before planning")
    preferences = {word(x) for x in p.get("preferences", [])}
    recent = p.get("recent", [])
    require(all(identifier(x) for x in recent), "Invalid recent meal ID")
    top = request.get("top_k", 3)
    require(type(top) is int and 1 <= top <= 10, "top_k must be an integer from 1 to 10")
    bounds = request["daily_bounds"]
    require(type(bounds) is dict and bounds, "Daily professional bounds required")
    parsed = {}
    for nutrient, pair in bounds.items():
        require(nutrient in NUTRIENTS, "Unsupported nutrient")
        fields(pair, (), ("min", "max"), "bound")
        require(pair, "A bound requires min or max")
        limits = {k: number(v, nutrient) for k, v in pair.items()}
        if len(limits) == 2:
            require(limits["min"] <= limits["max"], "Inverted bounds")
        parsed[nutrient] = limits
    if "replace" in request:
        change = request["replace"]
        fields(change, ("current", "slot", "feedback"), label="replace")
        fields(change["current"], SLOTS, label="current")
        require(all(identifier(v) for v in change["current"].values()), "Invalid current ID")
        require(change["slot"] in SLOTS, "Unknown replacement slot")
        require(change["feedback"] in ("disliked", "skipped", "repeat"),
                "Unsupported feedback reason")
    return dict(allergies=sorted(allergies), diet=p["diet"], preferences=preferences,
                recent=set(recent), bounds=parsed, top=top, change=request.get("replace"))
