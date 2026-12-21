# Mechanical material price database

A small SQLite catalog for mechanical-engineering materials, supplier price
observations, and index-adjusted planning estimates. The starter catalog targets
Brazil and BRL. It contains material definitions, not invented market prices:
add supplier or published-price observations before asking for adjusted prices.

## Search prices by alloy and weight

Once GitHub Pages is enabled, open the [Material Price Finder](https://leowlacerda.github.io/Mechanical_manufacturing-/)
to search by keyword (for example `aluminum`, `6061`, or `scrap`), compare
ready-stock and scrap listings, and calculate a material subtotal for a weight
in kilograms. Aluminum entries include common wrought and casting alloys as
well as sorted scrap conditions.

To publish it the first time, set the repository's [Pages source to GitHub
Actions](https://github.com/leowlacerda/Mechanical_manufacturing-/settings/pages),
then run **Publish material price finder** from the Actions tab. Later catalog
and page updates deploy automatically when pushed to `main`.

The finder links to public web searches when it has no saved quote. Record
prices only after checking a supplier or listing, and save its direct URL,
observation date, condition, and BRL/kg price. Saved observations stay in that
browser; export/import the JSON backup to move them between browsers. No live
supplier prices are prefilled, and the finder does not scrape listings or claim
that search results are verified quotes.

For prices you want to share with everyone, add their source-backed observations
to the repository database or publish a catalog update. The finder deliberately
keeps browser notes separate from the shared catalog.

## What the index adjustment means

The starter public series is IBGE's national Producer Price Index (IPP), fetched
through the public SIDRA API (table 6903, variable 116). It is a broad industrial
index, not a quoted price for a particular grade or form. The tool calculates:

`adjusted price = observed price × latest index ÷ index for the observation month`

Treat the result as an indexed planning estimate, not a current supplier quote.
For better material-specific estimates, add appropriate public series to the
`price_indexes` table and map materials to them in `material_index_links`.
Keep the original observation and its source; index adjustments never overwrite
supplier prices.

## Quick start

Requires Python 3.10+ and SQLite (Python's standard `sqlite3` module).

```sh
python3 price_db.py init
```

Copy `data/price_import_template.csv` and add supplier quotes with these columns:

```csv
material_code,unit_price,currency,observed_on,source_type,source_reference
steel-a36-plate,12.50,BRL,2026-06-15,supplier,Quote Q-123 from Example Metal
```

```sh
python3 price_db.py import-prices quotes.csv
python3 price_db.py sync-indexes
python3 price_db.py report
```

Prices are stored per the material's catalog unit (for example, kg or m²).
Imports reject non-BRL prices, unknown materials, non-positive values, and
missing provenance. The default database path is `data/material_prices.sqlite`;
use `--db PATH` to select another file.

## Updating indexes

`sync-indexes` downloads available monthly observations from the public SIDRA
API and stores them locally. It needs network access to `apisidra.ibge.gov.br`.
If the API is unavailable, the command fails without deleting existing data.
Run it whenever you want a refreshed index; no API key or paid service is
required.

The included IBGE series is a broad fallback for all catalog entries. Review
the index selection before using results for procurement, and prefer
material-specific producer or commodity indexes where a suitable public series
exists. Store the series' source, units, and SIDRA query in `price_indexes`.

## Database contents

- `materials`: common engineering materials, grades, forms, and units.
- `price_observations`: immutable, provenance-bearing supplier or published
  price observations in BRL.
- `price_indexes` and `index_observations`: public series metadata and monthly
  values.
- `material_index_links`: the index to use for each material.

The schema is in `schema.sql`; starter catalog records are in
`data/materials.csv`. Run `python3 build_site.py` to prepare the static catalog,
then `python3 -m http.server 8000 --directory site` to preview the finder
locally. `python3 -m unittest discover -s tests` runs the focused tests.
