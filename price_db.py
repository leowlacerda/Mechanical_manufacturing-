#!/usr/bin/env python3
"""Maintain a source-linked SQLite database of engineering material prices."""

import argparse
import csv
import json
import math
import re
import sqlite3
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "data" / "material_prices.sqlite"
MATERIALS_CSV = ROOT / "data" / "materials.csv"
SCHEMA = ROOT / "schema.sql"
SIDRA_BASE_URL = "https://apisidra.ibge.gov.br/values"
SIDRA_INDEX = {
    "code": "ibge_ipp_industria_geral",
    "name": "IBGE Producer Price Index - industry total",
    "source_name": "IBGE SIDRA, Producer Price Index (IPP)",
    "source_url": (
        "https://apisidra.ibge.gov.br/values/t/6903/n1/1/v/116/p/last%20240"
    ),
    "frequency": "monthly",
    "unit": "index (2014=100)",
    "query": {"table": "6903", "territory": "n1/1", "variable": "116"},
}
PRICE_COLUMNS = (
    "material_code",
    "unit_price",
    "currency",
    "observed_on",
    "source_type",
    "source_reference",
)


def connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db(path):
    with connect(path) as db:
        db.executescript(SCHEMA.read_text(encoding="utf-8"))
        db.execute(
            """INSERT OR IGNORE INTO price_indexes
               (code, name, source_name, source_url, frequency, unit, query_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                SIDRA_INDEX["code"],
                SIDRA_INDEX["name"],
                SIDRA_INDEX["source_name"],
                SIDRA_INDEX["source_url"],
                SIDRA_INDEX["frequency"],
                SIDRA_INDEX["unit"],
                json.dumps(SIDRA_INDEX["query"], sort_keys=True),
            ),
        )
        with MATERIALS_CSV.open(newline="", encoding="utf-8") as file:
            for material in csv.DictReader(file):
                db.execute(
                    """INSERT OR IGNORE INTO materials
                       (code, name, category, grade, form, unit)
                       VALUES (:code, :name, :category, :grade, :form, :unit)""",
                    material,
                )
                db.execute(
                    """INSERT OR IGNORE INTO material_index_links
                       (material_code, index_code) VALUES (?, ?)""",
                    (material["code"], SIDRA_INDEX["code"]),
                )
    print(f"Initialized {path}")


def import_prices(path, csv_path):
    with connect(path) as db, Path(csv_path).open(
        newline="", encoding="utf-8-sig"
    ) as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None or not set(PRICE_COLUMNS).issubset(
            reader.fieldnames
        ):
            raise ValueError(
                "CSV must include: " + ", ".join(PRICE_COLUMNS)
            )
        inserted = 0
        for line, row in enumerate(reader, start=2):
            try:
                code = row["material_code"].strip()
                amount = float(row["unit_price"])
                currency = row["currency"].strip().upper()
                observed_on = date.fromisoformat(row["observed_on"].strip())
                source_type = row["source_type"].strip()
                reference = row["source_reference"].strip()
                if (
                    not math.isfinite(amount)
                    or amount <= 0
                    or currency != "BRL"
                    or not source_type
                    or not reference
                ):
                    raise ValueError("price, BRL currency, and provenance are required")
                db.execute(
                    """INSERT INTO price_observations
                       (material_code, unit_price, currency, observed_on,
                        source_type, source_reference, imported_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        code,
                        amount,
                        currency,
                        observed_on.isoformat(),
                        source_type,
                        reference,
                        datetime.now(timezone.utc).isoformat(),
                    ),
                )
                inserted += 1
            except (ValueError, sqlite3.IntegrityError) as error:
                raise ValueError(f"{csv_path}:{line}: {error}") from error
    print(f"Imported {inserted} price observation(s)")


def parse_sidra_response(payload):
    rows = json.loads(payload)
    if not isinstance(rows, list) or len(rows) < 2:
        raise ValueError("SIDRA returned no index observations")

    observations = {}
    for row in rows[1:]:
        period = next(
            (
                str(value)
                for key, value in row.items()
                if re.fullmatch(r"\d{6}", str(value))
                and key.startswith("D")
                and key.endswith("C")
            ),
            None,
        )
        value = row.get("V")
        if period is None or value in (None, "-", "...", ""):
            continue
        index_value = float(str(value).replace(",", "."))
        if index_value > 0:
            observations[period] = index_value
    if not observations:
        raise ValueError("SIDRA response contained no usable monthly index values")
    return observations


def fetch_index():
    query = SIDRA_INDEX["query"]
    url = (
        f"{SIDRA_BASE_URL}/t/{query['table']}/{query['territory']}"
        f"/v/{query['variable']}/p/{quote('last 240')}"
    )
    with urlopen(url, timeout=30) as response:
        if response.status != 200:
            raise RuntimeError(f"SIDRA returned HTTP {response.status}")
        return parse_sidra_response(response.read().decode("utf-8"))


def adjust_price(unit_price, base_index, current_index):
    if unit_price <= 0 or base_index <= 0 or current_index <= 0:
        raise ValueError("price and index values must be positive")
    return unit_price * current_index / base_index


def sync_indexes(path):
    with connect(path) as db:
        if not db.execute(
            "SELECT 1 FROM price_indexes WHERE code = ?", (SIDRA_INDEX["code"],)
        ).fetchone():
            raise RuntimeError("Database is not initialized; run `init` first")
    try:
        observations = fetch_index()
    except (URLError, TimeoutError, ValueError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Unable to refresh IBGE SIDRA index: {error}") from error
    fetched_at = datetime.now(timezone.utc).isoformat()
    with connect(path) as db:
        db.executemany(
            """INSERT INTO index_observations (index_code, period, value, fetched_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(index_code, period) DO UPDATE SET
                   value = excluded.value, fetched_at = excluded.fetched_at""",
            [
                (SIDRA_INDEX["code"], period, value, fetched_at)
                for period, value in observations.items()
            ],
        )
    print(f"Stored {len(observations)} IBGE index observation(s)")


def report(path):
    with connect(path) as db:
        materials = db.execute(
            """SELECT m.code, m.name, m.grade, m.form, m.unit,
                      p.unit_price, p.observed_on, p.source_reference,
                      i.value AS base_index,
                      latest.value AS latest_index,
                      latest.period AS latest_period,
                      ix.name AS index_name
               FROM materials m
               LEFT JOIN price_observations p ON p.id = (
                   SELECT p2.id FROM price_observations p2
                   WHERE p2.material_code = m.code
                   ORDER BY p2.observed_on DESC, p2.id DESC LIMIT 1
               )
               LEFT JOIN material_index_links l ON l.material_code = m.code
               LEFT JOIN price_indexes ix ON ix.code = l.index_code
               LEFT JOIN index_observations i ON i.index_code = l.index_code
                   AND i.period = (
                       SELECT MAX(i2.period) FROM index_observations i2
                       WHERE i2.index_code = l.index_code
                         AND i2.period <= strftime('%Y%m', p.observed_on)
                   )
               LEFT JOIN index_observations latest ON latest.index_code = l.index_code
                   AND latest.period = (
                       SELECT MAX(i3.period) FROM index_observations i3
                       WHERE i3.index_code = l.index_code
                   )
               WHERE m.active = 1
               ORDER BY m.category, m.name"""
        ).fetchall()
    print(
        "code | material | unit | observed BRL | adjusted BRL | observed on | "
        "index | index period | source"
    )
    for row in materials:
        if row["unit_price"] is None:
            price_text, adjusted_text, observed_on, index_name, period, source = (
                "no quote",
                "-",
                "-",
                "-",
                "-",
                "-",
            )
        elif row["base_index"] is None or row["latest_index"] is None:
            price_text, adjusted_text, observed_on, index_name, period, source = (
                f"{row['unit_price']:.4f}",
                "index unavailable",
                row["observed_on"],
                row["index_name"] or "-",
                "-",
                row["source_reference"],
            )
        else:
            adjusted = adjust_price(
                row["unit_price"], row["base_index"], row["latest_index"]
            )
            price_text = f"{row['unit_price']:.4f}"
            adjusted_text = f"{adjusted:.4f}"
            observed_on = row["observed_on"]
            index_name = row["index_name"]
            period = row["latest_period"]
            source = row["source_reference"]
        print(
            f"{row['code']} | {row['name']} ({row['grade']}, {row['form']}) | "
            f"{row['unit']} | {price_text} | {adjusted_text} | {observed_on} | "
            f"{index_name} | {period} | {source}"
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="create the database and load the material catalog")
    prices_parser = commands.add_parser("import-prices", help="import source-backed BRL prices")
    prices_parser.add_argument("csv_file", type=Path)
    commands.add_parser("sync-indexes", help="fetch the latest IBGE SIDRA IPP series")
    commands.add_parser("report", help="show observed and index-adjusted prices")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            init_db(args.db)
        elif args.command == "import-prices":
            import_prices(args.db, args.csv_file)
        elif args.command == "sync-indexes":
            sync_indexes(args.db)
        else:
            report(args.db)
    except (OSError, sqlite3.Error, ValueError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
