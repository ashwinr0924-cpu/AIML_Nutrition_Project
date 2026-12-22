import csv
import unittest
from aiml import load_catalogue
from import_usda import BASE, IDS, KEYS, VERSION


class SourceChecks(unittest.TestCase):
    def test_all_mappings(self):
        with (BASE/'aiml/data/usda_sr_legacy.csv').open(encoding='utf8',newline='') as f:
            rows = {int(r['fdc_id']):r for r in csv.DictReader(f)}
        self.assertEqual(len(rows), 7793)
        cat = load_catalogue()
        self.assertFalse(cat['synthetic'])
        self.assertEqual(cat['version'], VERSION)
        self.assertEqual(set(cat['ingredients']),set(IDS))
        for key,ident in IDS.items():
            food = cat['ingredients'][key]
            self.assertEqual(food['source_id'],f'FDC:{ident}')
            self.assertEqual(food['per_100g'], {k:float(rows[ident][k]) for k in KEYS.values()})
            self.assertNotIn('absent', food['allergens'].values())

    def test_allergy_no_clearance(self):
        from aiml import recommend
        from aiml.json_io import read_json
        result = recommend(read_json(BASE/'examples/allergy.json'))
        self.assertEqual(result['plans'],[])
        self.assertEqual(len(result['exclusions']),17)
        self.assertIn('nuts:CONTAINS:peanut',result['exclusions']['toast'])
        self.assertIn('oats:UNKNOWN:milk',result['exclusions']['oat_apple'])
