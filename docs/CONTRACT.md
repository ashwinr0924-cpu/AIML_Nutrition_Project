# Data revision

The engine loads USDA-SR-Legacy-2018-04. On valid requests catalogue_synthetic is false. The synthetic flag still refers to the test profile. Any declared allergy blocks all current templates. Feedback is a separate local experiment.

# Proposed contract v1.0 | No live FSG integration claimed

The engine is synchronous. The FSG service authenticates the caller, enforces record permissions and loads the relevant reviewer limits, current meal IDs, profile and catalogue revision from trusted storage. Never delegate these checks to request flags. Pass decoded JSON data to the Python callable.

```python
from aiml import recommend, load_catalogue
import json
from pathlib import Path

request = json.loads(Path("examples/baseline.json").read_text())
result = recommend(request, catalogue=load_catalogue())
print(result["status"], result["plans"])
```

If catalogue is omitted the offline fixture is loaded. Use an explicit catalogue in the host. The host owns version tracking for profiles and limits. Call the engine again on any changes. Store only a draft, recheck the exact quantities before review, invalidate stale results, and keep final approval and audit records in the backend.

## Request

- profile (required object): adult and synthetic must both be true, diet must be vegan, vegetarian or omnivore, allergies must be an explicit list of supported names. [] means a completed declaration of none. Unknown names cause INVALID_INPUT. The vocabulary includes milk, peanut, egg, tree_nut, soy, wheat, sesame, fish, shellfish and mustard. See schema.ALIASES for the closed mapping. Tree nut aliases expand conservatively to the entire group.
- profile.preferences (optional list of strings): recipe tags, ingredient IDs or meal IDs. Case, underscores, hyphens and whitespace are normalised. Unknown preferences simply do not match. profile.recent (optional list of exact meal IDs) represents recently served meals. Lists have a maximum of 100 entries. A missing or empty recent list selects cold start. Goals and activity inform a professional's bounds upstream. No automatic nutrition prescription is attempted.
- daily_bounds (required object): at least one of kcal, protein_g, carbs_g or fat_g. Each maps to an object with inclusive min, max or both. Finite JSON numbers only, nonnegative, up to three decimals. A technical upper limit of 1,000,000 protects numeric processing. These are daily limits, not per-meal goals. Never fill missing bounds with clinical defaults.
- top_k (optional integer 1-10, default 3).
- replace (optional object): current is a complete map of the three slot names to known meal IDs for that slot. slot is the one to change, feedback is disliked, skipped or repeat. A replacement is an explicit request. Locked meals are re-screened. See examples/replacement.json.
- Additional fields are rejected, including approval flags. Inputs must be ordinary decoded JSON. Use unique keys. Enforce payload size, authorisation and duplicate-key rejection at the host boundary.

## Response

Every response is a JSON-compatible dictionary containing schema_version (string), synthetic=true, review_required=true, status and message (strings), plans and screened_meals (arrays), exclusions and audit (objects). No activation capability exists.

| Status | Meaning | Proposed HTTP |
| --- | --- | --- |
| CANDIDATE_GENERATED | One or more complete draft options | 200 |
| INVALID_INPUT | Missing, ambiguous or unsupported request or catalogue header | 422 |
| NO_ELIGIBLE_OPTION | Empty slot or exhaustive failure within the fixed menu | 200 |
| SEARCH_INCOMPLETE | Over 50,000 combinations. No search and no partial recommendation | 200 |

Storage failures, malformed catalogue files and internal invariant failures are operational errors. Stop processing, map to a sanitised 5xx in the host and never fall back to an unchecked plan. The optional router returns 503 when its catalogue dependency supplies None.

Valid requests also return catalogue_version (string), normalized_allergies (array), cold_start (boolean), daily_bounds (object), and replacement (null or slot, removed ID, feedback and policy). Exclusions maps meal IDs to reason strings, usually ingredient:code:allergen. Screened meals include id, name, slot, group, matched preference labels, reason, points, nutrients and portions with ingredient ID, grams, source_id and evidence_id. These rows are explanations for the reviewer; do not display them as approved meals.

Each plan has meals (slot to ID), daily_totals (four numbers), score (meal_points, variety_bonus, total) and explanation. Join to screened_meals by ID. audit contains combinations, examined, feasible, failed_bounds counts and unresolved_slots. A combination can violate several bounds. When status is SEARCH_INCOMPLETE, feasible=0 means zero observed; feasibility is unknown. The invalid-input response uses empty arrays and maps.

examples/*.expected.json are independently calculated **partial** expected responses for tests. Run python demo.py baseline --json for the full response. verify.py captures all full responses.

## Optional FastAPI adapter

```python
from aiml.adapter import make_router
# The host defines the two dependencies. They receive authenticated context,
# not an unauthorised client's claims about limits or catalogue trust.
app.include_router(make_router(get_authorized_request, get_catalogue))
```

The host provides FastAPI. The proposed POST /recommendations route accepts whatever the trusted dependencies define, not a predetermined public raw request schema. Use a consistent snapshot and avoid logging profiles. The host must handle stale versions, edits, reviewer authorisation and concurrent activation. No backend files were available to confirm compatibility.

## Member 2 | exact draft check

Call recheck_day(request, day, catalogue=current_catalogue) from aiml. Use a fresh trusted snapshot of the same request fields as recommend, without replace. The day is an object with exactly breakfast, lunch and dinner mapped to existing recipe IDs in the corresponding slots. See examples/edited_day.json. Recipe quantities remain fixed.

A valid selection returns at most one draft. The audit includes checked_day. A failed ingredient check lists unresolved_slots and exclusions, while a failed daily check lists failed_bounds. Unknown IDs and incorrect slots yield INVALID_INPUT. The function never chooses a substitute, accepts arbitrary portions, grants approval or changes stored data. The optional web adapter is unchanged. Authentication, stale-version checks and approval belong to the host.
