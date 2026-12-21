#!/usr/bin/env python3
"""Prepare the static material catalog for the GitHub Pages price finder."""

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SITE_DATA = ROOT / "site" / "data"


def main():
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    with (ROOT / "data" / "materials.csv").open(
        newline="", encoding="utf-8"
    ) as source:
        materials = list(csv.DictReader(source))
    (SITE_DATA / "materials.json").write_text(
        json.dumps(materials, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Prepared {len(materials)} materials in {SITE_DATA / 'materials.json'}")


if __name__ == "__main__":
    main()
