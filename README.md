# PS15 | Member 2 nutrition engine

The default catalogue uses USDA FoodData Central SR Legacy, April 2018. The offline CSV includes 7,793 foods with energy, protein, carbohydrate and fat. The engine uses 19 explicitly mapped ingredients and 17 fixed meal templates. Food values are real. Profiles, portions, reviewer limits and preferences are test examples. No personal records or training outcomes are included.

## Run locally with Python 3.10 or newer

    python demo.py baseline
    python demo.py allergy
    python demo.py replacement
    python demo.py all --json
    python verify.py
    python build_member2.py --out New_Release

Use an unused directory for each build. Open Preference_Lab.html in the release. In baseline, like Turmeric lentils and rice to promote draft 2. A Beta(1,1) estimate per meal reranks only the current shortlist. Reload clears feedback.

## Allergy screening

The baseline tests a profile declaring no allergies. The separate allergy scenario preserves the original peanut and milk restrictions. USDA nutrient data cannot verify allergen absence. This catalogue returns no drafts for any declared allergy until independent evidence is integrated. Never clear a declaration to obtain a draft. All drafts require professional review.

See docs/DATA.md for provenance, docs/EVALUATION.md for verification and docs/CONTRACT.md for the proposed interface. The original design PDF describes an earlier prototype.
