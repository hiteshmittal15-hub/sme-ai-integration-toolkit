import os
import json
from pathlib import Path
import tempfile
import unittest

from sme_toolkit.core import DataError, anonymize, draft_reminders, read_csv, read_json, read_tally_xml, report, validate
from sme_toolkit.cli import main

ROOT = Path(__file__).resolve().parents[1]
class ToolkitTests(unittest.TestCase):
    def setUp(self):
        self.rows = read_csv(ROOT / "examples/invoices.csv")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)

    def write(self, name, data):
        p = self.dir / name
        p.write_text(data, encoding="utf-8")
        return p

    def test_currency_separation(self):
        t = report(self.rows, "2026-03-01")["currencies"]
        self.assertEqual(t["USD"]["invoiced"], "2500.50")
        self.assertEqual(t["USD"]["open"], "2000.50")
        self.assertEqual(t["USD"]["overdue"], "1250.50")
        self.assertEqual(t["USD"]["unknown_due"], "750.00")
        self.assertEqual(t["INR"]["open"], "45000.00")
        self.assertEqual(t["INR"]["overdue"], "0")

    def test_drafts(self):
        d = draft_reminders(self.rows, "2026-03-01", "email")
        self.assertEqual(len(d), 1)
        self.assertTrue(d[0]["requires_human_review"])
        self.assertIn("DEMO-001", d[0]["subject"])
        self.assertNotIn("subject", draft_reminders(self.rows, "2026-03-01", "whatsapp")[0])

    def test_due_today_not_overdue(self):
        self.assertEqual(draft_reminders(self.rows, "2026-02-01", "email"), [])

    def test_pseudonymization(self):
        a = anonymize(self.rows, "long-test-key-only")
        self.assertNotEqual(a[0].customer, self.rows[0].customer)
        self.assertEqual(a[0].customer, a[3].customer)
        self.assertEqual(a[0].amount, self.rows[0].amount)
        self.assertNotEqual(a[0].customer, anonymize(self.rows, "another-test-key-only")[0].customer)

    def test_tally(self):
        rows = read_tally_xml(ROOT / "examples/tally_sales.xml", "USD")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].amount, "1250.50")
        self.assertEqual(rows[0].due_date, "")

    def test_block_xml_entities(self):
        p = self.write("bad.xml", '<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><a>&x;</a>')
        with self.assertRaises(DataError):
            read_tally_xml(p, "USD")

    def test_bad_amount(self):
        for amount in ["NaN", "-1", "1,000", "1e10", "Infinity"]:
            row = self.rows[0].as_dict()
            row["amount"] = amount
            with self.subTest(amount=amount), self.assertRaises(DataError):
                validate(row)

    def test_duplicate_invoice(self):
        p = self.write("duplicates.json", json.dumps([self.rows[0].as_dict()]*2))
        with self.assertRaises(DataError):
            read_json(p)

    def test_invalid_due_date(self):
        row = self.rows[0].as_dict()
        row["due_date"] = "2025-01-01"
        with self.assertRaises(DataError):
            validate(row)

    def test_malformed_json_date(self):
        row = self.rows[0].as_dict()
        row["due_date"] = 123
        with self.assertRaises(DataError):
            validate(row)

    def test_ragged_csv(self):
        with self.assertRaises(DataError):
            read_csv(self.write("ragged.csv", "invoice_id,date,customer,currency,amount\nX,2026-01-01,Example,USD,100,extra\n"))

    def test_cli_end_to_end(self):
        p = self.dir / "normalized.json"
        q = self.dir / "report.json"
        self.assertEqual(main(["normalize", str(ROOT/"examples/invoices.csv"), "--format", "csv", "-o", str(p)]), 0)
        self.assertEqual(main(["report", str(p), "--as-of", "2026-03-01", "-o", str(q)]), 0)
        self.assertEqual(json.loads(q.read_text())["currencies"]["USD"]["overdue"], "1250.50")
        self.assertEqual(main(["report", str(p), "--as-of", "2026-03-01", "-o", str(q)]), 1)

if __name__ == "__main__":
    unittest.main()
