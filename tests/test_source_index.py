import csv
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from research.sources import FIELDS, check, sources, verify


class SourceIndex(unittest.TestCase):
    def test_one_file_per_release(self):
        rows = sources()
        self.assertEqual(len(rows), 149)
        self.assertEqual(len({r["url"] for r in rows}), len(rows))
        self.assertEqual(len({r["pdf_sha256"] for r in rows}), len(rows))
        dc = next(r for r in rows if r["document"] == "20241951")
        self.assertEqual(dc["release"], "2024-09-19")
        self.assertEqual(
            dc["pdf_sha256"], "a4023a2837b550224ef3909edcf732f4550fc7f8ff6754c08723ea20b75cade6"
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "index.csv"
            for name, value in (
                ("week", "2020-12-12"),
                ("url", "example"),
                ("table_sha256", "0" * 64),
                ("pdf_sha256", rows[0]["pdf_sha256"]),
                ("pages", "0"),
                ("bytes", "-1"),
            ):
                with self.subTest(field=name):
                    changed = [*rows[:-1], {**rows[-1], name: value}]
                    with path.open("w", newline="") as f:
                        w = csv.DictWriter(f, fieldnames=FIELDS)
                        w.writeheader()
                        w.writerows(changed)
                    with self.assertRaises(ValueError):
                        sources(path)

    def test_wrong_files_fail_before_parsing(self):
        data = b"example"
        info = {"pdf_sha256": sha256(data).hexdigest(), "bytes": str(len(data))}
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            path = directory / "20241951.pdf"
            path.write_bytes(data)
            check(path, info)
            with patch("research.sources.read_next") as read:
                for damaged in (b"examplE", b""):
                    path.write_bytes(damaged)
                    with self.assertRaises(ValueError):
                        check(path, info, extract=True)
                read.assert_not_called()
            with self.assertRaisesRegex(ValueError, "20241951 file size changed.*"):
                verify(directory, documents=["20241951", "20261188"])
            for invalid in (["../bad"], ["20241951", "20241951"]):
                with self.assertRaises(ValueError):
                    verify(directory, documents=invalid)
