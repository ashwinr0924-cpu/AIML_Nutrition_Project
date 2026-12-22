"""Pure request/response boundary for the CLI or a future backend."""
from decimal import localcontext
import json
from pathlib import Path
from .schema import Invalid, SLOTS, fields, identifier, parse, require
from .screen import screen
from .json_io import read_json
from .ranking import rank_meals
from .schedule import choices, search


def load_catalogue():
    path = Path(__file__).with_name("data") / "catalogue.json"
    return read_json(path)


def validate_catalogue(cat):
    fields(cat, ("synthetic", "version", "ingredients", "meals"), label="catalogue")
    require(cat["synthetic"] is False and cat["version"] == "USDA-SR-Legacy-2018-04", "Expected USDA SR Legacy catalogue")
    require(type(cat["version"]) is str and cat["version"].strip(), "Missing catalogue version")
    for key in ("meals", "ingredients"):
        require(type(cat[key]) is dict and all(identifier(k) for k in cat[key]),
                "Invalid catalogue IDs")


def validate_output(result):
    """Internal consistency checks on the emitted JSON contract."""
    def ensure(ok):
        if not ok:
            raise RuntimeError("Internal recommendation invariant failed")

    ensure(result.get("synthetic") is True)
    ensure(not {"active", "approved", "activated"}.intersection(result))
    status = result["status"]
    ensure(status in ("CANDIDATE_GENERATED", "INVALID_INPUT",
                      "SEARCH_INCOMPLETE", "NO_ELIGIBLE_OPTION"))
    ensure(result["review_required"] is True and type(result["message"]) is str)
    ensure(type(result["plans"]) is list and type(result["screened_meals"]) is list)
    ensure(type(result["exclusions"]) is dict and type(result["audit"]) is dict)
    ensure(bool(result["plans"]) == (status == "CANDIDATE_GENERATED"))
    allowed = {item["id"]: item["slot"] for item in result["screened_meals"]}
    ensure(len(allowed) == len(result["screened_meals"]))
    ensure(not (allowed.keys() & result["exclusions"].keys()))
    seen = set()
    for plan in result["plans"]:
        ensure(set(plan["meals"]) == set(SLOTS))
        ensure(all(allowed.get(mid) == slot for slot, mid in plan["meals"].items()))
        ids = tuple(plan["meals"][slot] for slot in SLOTS)
        ensure(ids not in seen)
        seen.add(ids)
        if result.get("replacement"):
            change = result["replacement"]
            ensure(plan["meals"][change["slot"]] != change["removed"])
    json.dumps(result, allow_nan=False)
    return result


def recommend(request, *, catalogue=None):
    """Accept plain JSON objects. Catalogue is an application dependency, never client input."""
    return _evaluate(request, catalogue, fixed=False, day=None)


def recheck_day(request, day, *, catalogue=None):
    """Check only the given fixed-portion meal IDs. No substitution or approval."""
    return _evaluate(request, catalogue, fixed=True, day=day)


def _evaluate(request, catalogue, *, fixed, day):
    out = dict(schema_version="1.0", synthetic=True, review_required=True,
               plans=[], screened_meals=[], exclusions={}, audit={})
    try:
        profile = parse(request)
        cat = load_catalogue() if catalogue is None else catalogue
        validate_catalogue(cat)
        out["catalogue_synthetic"] = False
        with localcontext() as ctx:
            ctx.prec = 40
            eligible, excluded = screen(cat, profile)
            if fixed:
                require(profile["change"] is None, "Cannot combine replacement and exact day check")
                fields(day, SLOTS, label="day")
                pool = {}
                for slot in SLOTS:
                    mid = day[slot]
                    require(identifier(mid) and type(cat["meals"].get(mid)) is dict
                            and cat["meals"][mid].get("slot") == slot,
                            "Unknown or mismatched meal for " + slot)
                    pool[slot] = [mid] if mid in eligible else []
            else:
                pool = choices(eligible, profile, cat["meals"])
            ranked = rank_meals(eligible, profile, cat["meals"])
            status, message, plans, audit = search(pool, eligible, ranked, profile)
        if fixed:
            audit["checked_day"] = dict(day)
            if audit["unresolved_slots"]:
                message = "Blocked selection for " + ", ".join(audit["unresolved_slots"])
            elif status == "NO_ELIGIBLE_OPTION":
                message = "Selected day violates bounds: " + ", ".join(audit["failed_bounds"])
        change = profile["change"]
        out.update(status=status, message=message, plans=plans, screened_meals=ranked,
                   exclusions=excluded, audit=audit, catalogue_version=cat["version"],
                   normalized_allergies=profile["allergies"],
                   cold_start=not profile["recent"], daily_bounds=request["daily_bounds"],
                   replacement=None if not change else {
                       "slot": change["slot"], "feedback": change["feedback"],
                       "removed": change["current"][change["slot"]],
                       "policy": "Change only this slot; repeat full-day checks."})
    except Invalid as exc:
        out.update(status="INVALID_INPUT", message=str(exc))
    return validate_output(out)
