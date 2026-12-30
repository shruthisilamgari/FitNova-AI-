"""Build backend/app/seed/foods.json from the official USDA SR Legacy CSV release.

Usage: python scripts/build_foods.py <folder holding food.csv, food_nutrient.csv>
The dataset is public domain: https://fdc.nal.usda.gov/download-datasets
Every value keeps its FDC id, so it can be checked against the source record.
"""
import csv, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SEED = ROOT / "backend" / "app" / "seed"
NUTRIENTS = {"1008": "kcal", "1003": "protein", "1005": "carbs", "1004": "fat", "1079": "fibre",
             "2000": "sugars", "1093": "sodium", "1087": "calcium", "1089": "iron"}


def main(folder: str) -> int:
    src = pathlib.Path(folder)
    with open(src / "food.csv", encoding="utf-8", newline="") as f:
        by_name = {r["description"]: r["fdc_id"] for r in csv.DictReader(f)}
    # USDA appends this programme note to some names; the food itself is the same record.
    note = " (Includes foods for USDA's Food Distribution Program)"
    by_name.update({n[: -len(note)]: i for n, i in list(by_name.items()) if n.endswith(note)})
    rows, missing = [], []
    for line in (SEED / "foods_map.psv").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        key, name, desc, allergens, klass, aisle, proxy = line.split("|")
        row = {"key": key, "name": name, "allergens": [a for a in allergens.split(",") if a], "diet_class": klass,
               "aisle": aisle, "proxy": proxy or None, "fdc_id": None, "usda_name": None, "per_100g": None}
        if desc != "-":
            if desc not in by_name:
                missing.append((key, desc))
                continue
            row["fdc_id"], row["usda_name"] = int(by_name[desc]), desc
        rows.append(row)
    if missing:
        for key, desc in missing:
            head = desc.split(",")[0].lower()
            print(f"MISSING {key}: {desc}")
            words = [w for w in desc.lower().replace(",", " ").split() if len(w) > 3][:3]
            hits = [n for n in by_name if n.lower().startswith(head) and all(w in n.lower() for w in words[:2])][:14]
            print("   ", "\n    ".join(hits) or "no near matches")
        return 1
    wanted = {str(r["fdc_id"]): {} for r in rows if r["fdc_id"]}
    with open(src / "food_nutrient.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["fdc_id"] in wanted and r["nutrient_id"] in NUTRIENTS:
                wanted[r["fdc_id"]][NUTRIENTS[r["nutrient_id"]]] = round(float(r["amount"]), 2)
    for r in rows:
        if r["fdc_id"]:
            r["per_100g"] = wanted[str(r["fdc_id"])]
            if "kcal" not in r["per_100g"]:
                print("no energy value for", r["key"])
    out = {"source": "USDA FoodData Central, SR Legacy (April 2018 release)", "url": "https://fdc.nal.usda.gov/", "foods": rows}
    (SEED / "foods.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"wrote {len(rows)} foods, {sum(1 for r in rows if r['fdc_id'])} with USDA records")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
