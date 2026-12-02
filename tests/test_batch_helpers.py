import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import batch_text
import batch_result


class BatchRegressionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.tsv = self.work / "batch_survey_results.tsv"
        self.checkpoint = self.work / "batch_checkpoint.json"

    def rows(self):
        with self.tsv.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, dialect="excel-tab")
            self.assertEqual(len(reader.fieldnames), 38)
            return list(reader)

    def result(self, key, status="ok"):
        return {"paper_meta": {"paper_id": key, "title": "Caf\u00e9\tstudy"},
                "status": status, "source_fingerprint": "test-hash"}

    def test_legacy_table_and_repeated_paper(self):
        batch_result.persist(self.work, self.result("p1"))
        self.checkpoint.write_text(json.dumps({"papers": {"p1": {"status": "pending"}},
                                              "total": 3}), encoding="utf-8")
        batch_result.persist(self.work, self.result("p2", "error"))
        batch_result.persist(self.work, self.result("p1"))
        batch_result.persist(self.work, self.result("p2"))
        self.assertEqual(sorted(r["paper_id"] for r in self.rows()), ["p1", "p2"])
        self.assertEqual(self.rows()[0]["title"], "Caf\u00e9 study")
        state = batch_result.json_read(self.checkpoint)
        self.assertEqual((state["completed"], state["failed"], state["pending"]), (2, 0, 1))

    def test_interrupted_append_and_checkpoint(self):
        batch_result.persist(self.work, self.result("one"))
        offset = self.tsv.stat().st_size
        batch_result.persist(self.work, self.result("two"))
        expected = self.tsv.read_bytes()
        for length in (offset, offset + 2, len(expected)):
            self.tsv.write_bytes(expected[:length])
            batch_result.put_json(self.work / ".batch-pending.json",
                                  {"append_offset": offset, "result": self.result("two"), "tsv": str(self.tsv)})
            subprocess.run([sys.executable, str(SCRIPTS / "batch_result.py"), str(self.work), "--recover"],
                           check=True)
            self.assertEqual(self.tsv.read_bytes(), expected)
            self.assertEqual(len(self.rows()), 2)

    def test_page_ocr_cache_and_source_change(self):
        pdf = self.work / "sample.pdf"
        pdf.write_bytes(b"first fixture")
        native = "Readable native text containing the complete description of this page."
        with patch.object(batch_text, "native_pages", side_effect=lambda _: [native, ""]) as extract, \
             patch.object(batch_text, "ocr_page", return_value=native) as ocr:
            first = batch_text.prepare(pdf, self.work, "eng")
            self.assertEqual(first, batch_text.prepare(pdf, self.work, "eng"))
            self.assertEqual((extract.call_count, ocr.call_count), (1, 1))
            self.assertIn("[Page 2]", first[1].read_text(encoding="utf-8"))
            pdf.write_bytes(b"revised fixture")
            self.assertNotEqual(first, batch_text.prepare(pdf, self.work, "eng"))
            self.assertEqual((extract.call_count, ocr.call_count), (2, 2))


if __name__ == "__main__":
    unittest.main()
