"""Execute the published SQLite query against the same fixtures as the demo."""
import json
from pathlib import Path
import sqlite3
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ExceptionsQuery(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        for name in ("requests", "output"):
            path = ROOT / "examples" / "receipts" / "partial" / (name + ".jsonl")
            rows = [(json.loads(line)["custom_id"],)
                    for line in path.read_text(encoding="utf-8").splitlines()]
            self.db.execute(f"CREATE TABLE {name}(custom_id TEXT)")
            self.db.executemany(f"INSERT INTO {name} VALUES (?)", rows)
        doc = (ROOT / "docs" / "datasette-exceptions.md").read_text(encoding="utf-8")
        self.sql = doc.split("```sql\n", 1)[1].split("```", 1)[0]

    def test_three_error_file_variants(self):
        beta = ("beta", 1, 0, 0, "missing")
        delta = ("delta", 1, 0, 0, "missing")
        for key, expected in [
            ("beta", [delta]),
            ("gamma", [("gamma", 1, 1, 1, "duplicate_or_conflict"), beta, delta]),
            ("epsilon", [("epsilon", 0, 0, 1, "unexpected"), beta, delta]),
        ]:
            with self.subTest(key=key):
                self.assertEqual(self.db.execute(self.sql, {"failed_id": key}).fetchall(), expected)

    def test_optional_error_view_and_duplicate_request(self):
        expanded = self.sql.replace("outputs + errors <> 1", "outputs + errors <> 1 OR errors > 0")
        self.assertEqual(self.db.execute(expanded, {"failed_id": "beta"}).fetchall(),
                         [("beta", 1, 0, 1, "error"), ("delta", 1, 0, 0, "missing")])
        self.db.execute("INSERT INTO requests VALUES ('delta')")
        self.assertEqual(self.db.execute(self.sql, {"failed_id": "beta"}).fetchall(),
                         [("delta", 2, 0, 0, "duplicate_or_conflict")])


if __name__ == "__main__":
    unittest.main()
