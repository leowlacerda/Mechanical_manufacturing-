import csv
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import price_db


class PriceDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "prices.sqlite"
        price_db.init_db(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_initialization_loads_catalog_and_index_mapping(self):
        with (price_db.ROOT / "data" / "materials.csv").open(
            newline="", encoding="utf-8"
        ) as file:
            catalog_count = sum(1 for _ in csv.DictReader(file))
        with price_db.connect(self.db_path) as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM materials").fetchone()[0],
                catalog_count,
            )
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM material_index_links").fetchone()[0],
                catalog_count,
            )
            aluminum = db.execute(
                "SELECT COUNT(*) FROM materials WHERE category LIKE '%Aluminum%'"
            ).fetchone()[0]
            self.assertGreaterEqual(aluminum, 10)

    def test_import_requires_provenance_and_rejects_non_brl(self):
        csv_path = Path(self.temp_dir.name) / "quotes.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=price_db.PRICE_COLUMNS)
            writer.writeheader()
            writer.writerow(
                {
                    "material_code": "steel-a36-plate",
                    "unit_price": "14.25",
                    "currency": "BRL",
                    "observed_on": "2026-06-15",
                    "source_type": "supplier",
                    "source_reference": "Quote 123",
                }
            )
        price_db.import_prices(self.db_path, csv_path)
        with price_db.connect(self.db_path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM price_observations").fetchone()[0], 1)

        with csv_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=price_db.PRICE_COLUMNS)
            writer.writeheader()
            writer.writerow(
                {
                    "material_code": "steel-a36-plate",
                    "unit_price": "14.25",
                    "currency": "USD",
                    "observed_on": "2026-06-16",
                    "source_type": "supplier",
                    "source_reference": "Quote 124",
                }
            )
        with self.assertRaisesRegex(ValueError, "BRL currency"):
            price_db.import_prices(self.db_path, csv_path)

    def test_sidra_parser_extracts_monthly_values(self):
        payload = (
            '[{"D3C":"Mês","V":"Índice"},'
            '{"D3C":"202601","V":"100.5"},'
            '{"D3C":"202602","V":"101,25"}]'
        )
        self.assertEqual(
            price_db.parse_sidra_response(payload),
            {"202601": 100.5, "202602": 101.25},
        )

    def test_index_update_preserves_price_basis(self):
        self.assertAlmostEqual(price_db.adjust_price(100, 125, 150), 120)
        with self.assertRaisesRegex(ValueError, "must be positive"):
            price_db.adjust_price(100, 0, 150)

    def test_report_uses_index_ratio_without_changing_original_quote(self):
        csv_path = Path(self.temp_dir.name) / "quotes.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=price_db.PRICE_COLUMNS)
            writer.writeheader()
            writer.writerow(
                {
                    "material_code": "steel-a36-plate",
                    "unit_price": "100",
                    "currency": "BRL",
                    "observed_on": "2026-05-15",
                    "source_type": "supplier",
                    "source_reference": "Quote 125",
                }
            )
        price_db.import_prices(self.db_path, csv_path)
        with price_db.connect(self.db_path) as db:
            db.executemany(
                """INSERT INTO index_observations
                   (index_code, period, value, fetched_at) VALUES (?, ?, ?, ?)""",
                [
                    (price_db.SIDRA_INDEX["code"], "202605", 100, "test"),
                    (price_db.SIDRA_INDEX["code"], "202606", 110, "test"),
                ],
            )

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            price_db.report(self.db_path)
        self.assertIn(
            "100.0000 | 110.0000 | 2026-05-15 | "
            "IBGE Producer Price Index - industry total | 202606 | Quote 125",
            output.getvalue(),
        )
        with price_db.connect(self.db_path) as db:
            quote = db.execute(
                "SELECT unit_price FROM price_observations"
            ).fetchone()[0]
            self.assertEqual(quote, 100)


if __name__ == "__main__":
    unittest.main()
