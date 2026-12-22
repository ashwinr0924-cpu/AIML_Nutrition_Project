"""Exhaustive search over a finite, fixed-portion menu. No partial plans."""
from bisect import insort
from collections import Counter
from itertools import product
from math import prod
from .nutrition import add, public, violations
from .schema import SLOTS, require
from .ranking import score_day

MAX_COMBINATIONS = 50_000


def choices(eligible, profile, meals):
    pool = {slot: sorted(mid for mid, rec in eligible.items()
                         if rec["display"]["slot"] == slot) for slot in SLOTS}
    change = profile["change"]
    if change:
        for slot, old in change["current"].items():
            require(old in meals and type(meals[old]) is dict
                    and meals[old].get("slot") == slot, "Unknown or mismatched current meal")
            if slot == change["slot"]:
                pool[slot] = [key for key in pool[slot] if key != old]
            else:
                pool[slot] = [old] if old in pool[slot] else []
    return pool


def search(pool, eligible, ranked, profile):
    size = prod(len(pool[slot]) for slot in SLOTS)
    empty = [s for s in SLOTS if not pool[s]]
    audit = dict(combinations=size, examined=0, feasible=0, failed_bounds={},
                 unresolved_slots=empty)
    if empty:
        return "NO_ELIGIBLE_OPTION", "No eligible choice for " + ", ".join(empty), [], audit
    if size > MAX_COMBINATIONS:
        return "SEARCH_INCOMPLETE", "Search budget exceeded; narrow the catalogue.", [], audit
    lookup = {m["id"]: m for m in ranked}
    failures = Counter()
    best = []
    for ids in product(*(pool[s] for s in SLOTS)):
        audit["examined"] += 1
        totals = add(eligible[mid]["totals"] for mid in ids)
        failed = violations(totals, profile["bounds"])
        if failed:
            failures.update(failed)
            continue
        audit["feasible"] += 1
        score = score_day(ids, lookup)
        # Discard noncompetitive days without sorting the retained plans.
        candidate = (-score["total"], ids, score, totals)
        if len(best) == profile["top"]:
            if candidate[:2] >= best[-1][:2]:
                continue
            best.pop()
        insort(best, candidate, key=lambda row: row[:2])
    audit["failed_bounds"] = dict(sorted(failures.items()))
    if not best:
        details = ", ".join(sorted(failures))
        return "NO_ELIGIBLE_OPTION", "No combination meets daily bounds: " + details, [], audit
    plans = []
    for _, ids, score, totals in best:
        plans.append(dict(meals=dict(zip(SLOTS, ids)), daily_totals=public(totals),
                          score=score, explanation="All supplied daily bounds passed. "
                          + str(score["meal_points"]) + " meal points plus "
                          + str(score["variety_bonus"]) + " variety points."))
    return "CANDIDATE_GENERATED", "Draft candidates only. Qualified review required.", plans, audit
