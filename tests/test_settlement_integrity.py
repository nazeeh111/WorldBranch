"""Exercise write-once settlement against real releases and disposable journals."""

import json
import sqlite3
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from unittest.mock import patch

from worldbranch import Ledger, Panel, World, as_of, issue, releases, score
from worldbranch.ledger import target
from worldbranch.receipts import export_open, inspect_open, publish, validate
from worldbranch.world import position

OPEN = Path(__file__).resolve().parents[1] / "results/open-2026-12-23.jsonl"


class Settlements(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        panel = Panel(as_of("2026-07-02"))
        cls.wa = issue(panel, "WA")
        cls.nh = issue(panel, "NH")
        cls.key = target(cls.wa.thaw())
        reports = list(releases())
        i = next(i for i, r in enumerate(reports) if r.document == "20261188")
        cls.report, cls.next_report = reports[i : i + 2]
        cls.cohort = [json.loads(line) for line in OPEN.read_text().splitlines()]

    def setUp(self):
        with NamedTemporaryFile(suffix=" Washington # 2026.sqlite", delete=False) as tmp:
            self.db = Path(tmp.name)
        self.receipt = self.db.with_suffix(".jsonl")
        self.addCleanup(self.db.unlink, missing_ok=True)
        self.addCleanup(self.receipt.unlink, missing_ok=True)

    def test_skipped_insert_rolls_back_and_retry_settles_once(self):
        with Ledger(self.db) as book:
            for kind in ("issue", "score", "ingest"):
                with self.subTest(kind=kind):
                    book.db.execute(
                        f"CREATE TRIGGER skip BEFORE INSERT ON events WHEN NEW.kind='{kind}' "
                        "AND (NEW.kind='ingest' OR NEW.target LIKE '%/WA') "
                        "BEGIN SELECT RAISE(IGNORE); END"
                    )
                    before = book.events()
                    with self.assertRaisesRegex(ValueError, "not recorded"):
                        if kind == "issue":
                            book.register(self.wa)
                        else:
                            book.ingest(self.report)
                    self.assertEqual(book.events(), before)
                    book.db.execute("DROP TRIGGER skip")
                    if kind == "issue":
                        book.register(self.wa)
                        book.register(self.nh)
        keys = [target(self.nh.thaw()), self.key]
        with Ledger(self.db) as book:
            self.assertEqual(book.audit()["open"], keys)
            self.assertEqual(book.ingest(self.report), keys)
            settled = book.events()
            self.assertEqual(
                [e["kind"] for e in settled], ["issue", "issue", "score", "score", "ingest"]
            )
            self.assertEqual(book.lookup(self.key)["settlement"]["result"], score(self.wa, 5671))
        with Ledger(self.db) as book:
            self.assertEqual(book.ingest(self.report), keys)
            self.assertEqual(book.events(), settled)
            with self.assertRaisesRegex(ValueError, "conflicting"):
                book.ingest(replace(self.report, prior=(0,) * len(self.report.prior)))
            self.assertEqual(book.events(), settled)

    def test_gaps_never_borrow_a_later_report(self):
        with Ledger() as book:
            book.register(self.wa)
            self.assertEqual(book.ingest(self.next_report), [])
            self.assertEqual(book.audit()["open"], [self.key])
            with self.assertRaisesRegex(ValueError, "out of order"):
                book.ingest(self.report)
            with self.assertRaises(ValueError):
                book.register(self.nh)
            self.assertEqual(book.lookup(self.key)["status"], "open")

    def test_duplicate_document_cannot_settle_another_week(self):
        with Ledger() as book:
            book.ingest(self.report)
            with self.assertRaisesRegex(ValueError, "duplicate report"):
                book.ingest(replace(self.next_report, document=self.report.document))
            self.assertEqual(book.audit()["ingested"], 1)

    def test_audit_requires_the_exact_following_week(self):
        # Even a correctly calculated score cannot be paired to a different report.
        later = self.next_report
        result = score(self.wa, later.prior[position("WA")])
        with Ledger(self.db) as book:
            book.register(self.wa)
            book._append("score", self.key, {"source": later.source, "result": result})
            book._append(
                "ingest",
                later.week.isoformat(),
                {"source": later.source, "residence": list(later.prior), "scored": []},
            )
            with self.assertRaisesRegex(ValueError, "ingestion mismatch"):
                book.audit()
        with self.assertRaises(ValueError):
            Ledger.audit_file(self.db)

    def test_audit_rejects_a_late_prospective_original(self):
        with Ledger() as book:
            record = book.register(self.wa)
        record.update(mode="prospective", recorded_at=self.report.source["released_at"])
        with Ledger() as book:
            book._append("issue", self.key, record)
            with self.assertRaisesRegex(ValueError, "window closed"):
                book.audit()

    def test_release_metadata_is_checked_even_without_pending_scores(self):
        with Ledger() as book:
            bad = {**self.report.source, "released_at": self.next_report.source["released_at"]}
            book._append(
                "ingest",
                self.report.week.isoformat(),
                {"source": bad, "residence": list(self.report.prior), "scored": []},
            )
            with self.assertRaisesRegex(ValueError, "invalid release source"):
                book.audit()

    def test_changed_journal_cannot_be_extended_or_retried(self):
        with Ledger(self.db) as book:
            book.register(self.wa)
            with sqlite3.connect(self.db) as other:
                other.execute("DROP TRIGGER fix_events")
                other.execute("UPDATE events SET seq=2")
            other.close()
            with self.assertRaisesRegex(ValueError, "chain changed"):
                book.ingest(self.report)
            with self.assertRaisesRegex(ValueError, "chain changed"):
                book.register(self.wa)
            self.assertEqual(len(book.events()), 1)

    def test_read_only_audit(self):
        with Ledger(self.db) as book:
            book.register(self.wa)
            book.ingest(self.report)
            expected = book.audit()
        before = self.db.read_bytes()
        self.assertEqual(Ledger.audit_file(self.db), expected)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(list(self.db.parent.glob(self.db.name + "*")), [self.db])
        with sqlite3.connect(self.db) as db:
            db.execute("DROP TRIGGER keep_events")
        db.close()
        before = self.db.read_bytes()
        with self.assertRaisesRegex(ValueError, "missing append-only"):
            Ledger.audit_file(self.db)
        self.assertEqual(self.db.read_bytes(), before)

    def test_audit_never_initializes_or_repairs_invalid_files(self):
        self.db.unlink()
        with self.assertRaises(ValueError):
            Ledger.audit_file(self.db)
        self.assertFalse(self.db.exists())
        for payload in (b"", b"not a database"):
            self.db.write_bytes(payload)
            with self.assertRaises((ValueError, sqlite3.Error)):
                Ledger.audit_file(self.db)
            self.assertEqual(self.db.read_bytes(), payload)
        self.db.unlink()
        for sql in ("VACUUM", "CREATE TABLE events(seq,kind,target,body,parent,id)"):
            with sqlite3.connect(self.db) as db:
                db.execute(sql)
            db.close()
            before = self.db.read_bytes()
            with self.assertRaises(ValueError):
                Ledger.audit_file(self.db)
            self.assertEqual(self.db.read_bytes(), before)

    def test_receipt_requires_unambiguous_fields(self):
        first, *rest = self.cohort
        for changes in ({"seq": True}, {"seq": 1.0}, {"status": "scored"}, {"body": None}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate([{**first, **changes}, *rest])
        corrupt = self.receipt
        corrupt.write_bytes(OPEN.read_bytes().replace(b'{"body":', b'{"body":0,"body":', 1))
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            inspect_open(corrupt, rebuild=False)

    def test_export_is_atomic_retryable_and_keeps_the_published_bytes(self):
        path = self.receipt
        with Ledger() as book:
            for row in self.cohort:
                self.assertEqual(book._append("issue", row["key"], row["body"]), row["id"])
            with (
                patch("worldbranch.receipts.os.link", side_effect=OSError("interrupted")),
                self.assertRaisesRegex(OSError, "interrupted"),
            ):
                export_open(book, path)
            self.assertFalse(path.exists())
            audit = export_open(book, path)
            self.assertEqual(path.read_bytes(), OPEN.read_bytes())
            self.assertEqual(inspect_open(path)["head"], audit["head"])
            inode = path.stat().st_ino
            self.assertEqual(export_open(book, path), audit)
            self.assertEqual(path.stat().st_ino, inode)
            path.write_bytes(b"existing receipt")
            with self.assertRaises(FileExistsError):
                export_open(book, path)
            self.assertEqual(path.read_bytes(), b"existing receipt")

    def test_conflicting_publication_does_not_register_other_states(self):
        with patch("worldbranch.ledger.datetime") as clock:
            clock.now.return_value = datetime(2026, 7, 3, tzinfo=UTC)
            with Ledger(self.db) as book:
                book.register(
                    issue(as_of("2026-07-02"), "WA", World(graph="none")), prospective=True
                )
                before = book.audit()
            with self.assertRaisesRegex(ValueError, "already locked"):
                publish("2026-07-02", self.receipt, db=self.db)
            self.assertFalse(self.receipt.exists())
            self.assertEqual(Ledger.audit_file(self.db), before)

    def test_publication_retry_reuses_committed_locks_after_window_closes(self):
        with patch("worldbranch.ledger.datetime") as clock:
            clock.now.return_value = datetime(2026, 7, 3, tzinfo=UTC)
            with (
                patch("worldbranch.receipts.os.link", side_effect=OSError("interrupted")),
                self.assertRaisesRegex(OSError, "interrupted"),
            ):
                publish("2026-07-02", self.receipt, db=self.db)
            self.assertFalse(self.receipt.exists())
            committed = Ledger.audit_file(self.db)
            self.assertEqual(committed["locked"], 51)
            clock.now.return_value = datetime(2026, 7, 10, tzinfo=UTC)
            self.assertEqual(publish("2026-07-02", self.receipt, db=self.db), committed)
            self.assertEqual(publish("2026-07-02", self.receipt, db=self.db), committed)
        resolved = inspect_open(self.receipt)
        self.assertEqual(resolved["head"], committed["head"])
        self.assertEqual(resolved["scores"]["WA"], score(self.wa, 5671))
