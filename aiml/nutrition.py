"""Base units are kcal and grams. Never round before checking constraints."""
from decimal import Decimal, localcontext
from .schema import NUTRIENTS, fields, number


def portion(per_100g, grams):
    fields(per_100g, NUTRIENTS, label="per_100g")
    with localcontext() as ctx:
        ctx.prec = 40
        factor = number(grams, "portion_g", positive=True) / 100
        return {k: number(per_100g[k], k) * factor for k in NUTRIENTS}


def add(rows):
    totals = dict.fromkeys(NUTRIENTS, Decimal(0))
    for row in rows:
        for name in NUTRIENTS:
            totals[name] += row[name]
    return totals


def violations(totals, bounds):
    failed = []
    for key, limits in bounds.items():
        if "min" in limits and totals[key] < limits["min"]:
            failed.append(key + ":below_min")
        if "max" in limits and totals[key] > limits["max"]:
            failed.append(key + ":above_max")
    return failed


def public(values):
    return {key: float(value) for key, value in values.items()}
