"""Rebuild USDA nutrient records from the pinned USDA SR Legacy CSV archive."""
import csv, hashlib, io, json, sys, zipfile
from pathlib import Path

URL = 'https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip'
SHA = 'b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0'
IDS = dict(oats=173904, banana=173944, apple=171688, rice=168878, dal=172421,
           chana=173757, veg=170394, oil=171413, millet=168871, curd=171284,
           cottage=172179, nuts=172430, tofu=172475, bread=172689, egg=173424,
           chicken=171477, spice=172231, sauce=170189, apricot=171697)
KEYS = {'1008':'kcal','1003':'protein_g','1005':'carbs_g','1004':'fat_g'}
VERSION = 'USDA-SR-Legacy-2018-04'
BASE = Path(__file__).resolve().parent

def extract(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError("Expected the April 2018 USDA SR Legacy archive")
    with zipfile.ZipFile(path) as z:
        def rows(name):
            key, = [n for n in z.namelist() if n.split('/')[-1] == name+'.csv']
            with io.TextIOWrapper(z.open(key), encoding='utf-8-sig') as stream:
                yield from csv.DictReader(stream)
        foods = {int(r['fdc_id']):dict(fdc_id=int(r['fdc_id']),description=r['description'])
                 for r in rows('food')}
        for r in rows('food_nutrient'):
            if r['nutrient_id'] in KEYS:
                f = foods[int(r['fdc_id'])]
                key = KEYS[r['nutrient_id']]
                if key in f:
                    raise ValueError('Duplicate nutrient')
                f[key] = float(r['amount'])
    return {i:r for i,r in foods.items() if set(KEYS.values()) <= r.keys()}

def rebuild(path):
    foods = extract(path)
    source_path = BASE/'examples/catalogue_source.json'
    source = json.loads(source_path.read_text(encoding='utf8'))
    if source['version'] != VERSION or source['synthetic'] is not False:
        raise ValueError('Unexpected mapping version')
    for row in source['nutrients']:
        ident = IDS[row['ingredient']]
        if row['source_id'] != f'FDC:{ident}' or row['reference_g'] != 100:
            raise ValueError('Source mapping mismatch')
        row['values'] = {k:foods[ident][k] for k in KEYS.values()}
    from aiml.catalogue import prepare
    catalogue, report = prepare(source)
    if report['rejected'] or report['excluded_meals'] or set(catalogue['ingredients']) != set(IDS):
        raise ValueError(report)
    with (BASE/'aiml/data/usda_sr_legacy.csv').open('w',encoding='utf8',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=['fdc_id','description',*KEYS.values()])
        writer.writeheader()
        writer.writerows(foods[i] for i in sorted(foods))
    for file, data in [(source_path,source),(BASE/'aiml/data/catalogue.json',catalogue)]:
        file.write_text(json.dumps(data,indent=2)+'\n',encoding='utf8')
    print(len(foods),'complete USDA records;',len(IDS),'mapped foods')

if __name__ == '__main__':
    rebuild(Path(sys.argv[1]))
