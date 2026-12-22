"""Read local JSON without silently discarding duplicate declarations."""
import json


def _object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("Duplicate JSON field. Supply each field exactly once.")
        out[key] = value
    return out


def _invalid_constant(_):
    raise ValueError("Only finite JSON numbers are supported.")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_object,
                      parse_constant=_invalid_constant)
