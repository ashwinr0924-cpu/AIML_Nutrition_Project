# Food data provenance

USDA Agricultural Research Service, FoodData Central, SR Legacy, April 2018.
[Download original CSV archive](https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip)

Run python import_usda.py PATH_TO_ZIP from the project root to refresh the local files. The script verifies the archive SHA-256 before parsing food.csv and food_nutrient.csv. Nutrient IDs 1008, 1003, 1005 and 1004 correspond to energy in kcal and protein, carbohydrate and fat in grams per 100 g. Records missing any of the four values are omitted without imputation. This snapshot has no automatic refresh.

aiml/data/usda_sr_legacy.csv contains the searchable records. Match fdc_id to source_id in examples/catalogue_source.json and aiml/data/catalogue.json. The latter contains only the mapped ingredients. The source descriptions identify preparation states. For example veg is boiled carrots, sauce is tahini and spice is ground turmeric. Cottage cheese and fresh apricots have their own recipes in place of the former paneer and cereal bar examples.

Diet labels and portions are project choices. Identity-only annotations flag obvious ingredient conflicts. All other allergen states remain unknown. checked means the mapping was processed, never product or cross-contact certification. Ingredient names cannot establish negative evidence. No product-level allergy database or real user history is bundled.
