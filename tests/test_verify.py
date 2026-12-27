"""Run with: python3 -m unittest discover tests"""

import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import verify  # noqa: E402


def make_journal(count: int = 3) -> dict:
    """A small invented journal with a valid chain."""
    records, previous = [], verify.GENESIS
    for n in range(1, count + 1):
        entry = {"structure": "iron fly", "fillPerUnit": 20.15, "legs": [{"strike": 7000 + n, "ratio": 0.66666667}]}
        record = verify.parse(json.dumps({"n": n, "pubId": f"trade{n}", "loggedAt": "2026-01-02T15:00:00.000Z", "entry": entry}).encode())
        previous = record["chainHash"] = verify.link(previous, record)
        records.append(record)
    return {"records": records}


class Canonical(unittest.TestCase):
    def test_sorts_keys_and_keeps_numbers_as_written(self):
        value = verify.parse(b'{"b": 1e-7, "a": [4.20, true, null, "\xc3\xa9"], "c": -3}')
        self.assertEqual(verify.canonical(value), '{"a":[4.20,true,null,"é"],"b":1e-7,"c":-3}')


class Chain(unittest.TestCase):
    def setUp(self):
        self.journal = make_journal()

    def assert_broken(self, text: str):
        with self.assertRaisesRegex(verify.Mismatch, text):
            verify.check_chain(self.journal)

    def test_valid_in_any_order(self):
        self.journal["records"].reverse()
        self.assertEqual(len(verify.check_chain(self.journal)), 3)

    def test_edited_price(self):
        self.journal["records"][1]["entry"]["fillPerUnit"] = verify.Number("25.00")
        self.assert_broken("record #2 does not match")

    def test_edited_time(self):
        self.journal["records"][0]["loggedAt"] = "2026-01-02T14:00:00.000Z"
        self.assert_broken("record #1 does not match")

    def test_removed_record(self):
        del self.journal["records"][1]
        self.assert_broken("record #2 is missing")

    def test_missing_field(self):
        del self.journal["records"][2]["entry"]
        self.assert_broken("record #3 has no 'entry'")

    def test_not_a_journal(self):
        self.journal = {}
        self.assert_broken("no list of records")


class History(unittest.TestCase):
    def test_older_version_is_a_prefix(self):
        now = verify.check_chain(make_journal(4))
        verify.check_version(now, verify.check_chain(make_journal(2)))

    def test_rewritten_history_is_caught(self):
        """All hashes were recomputed after an edit: the chain is valid, the old version gives it away."""
        old = make_journal(3)
        new, previous = copy.deepcopy(old), verify.GENESIS
        new["records"][1]["entry"]["fillPerUnit"] = verify.Number("99")
        for record in new["records"]:
            previous = record["chainHash"] = verify.link(previous, record)
        with self.assertRaisesRegex(verify.Mismatch, "record #2 was different"):
            verify.check_version(verify.check_chain(new), verify.check_chain(old))

    def test_dropped_last_record_is_caught(self):
        with self.assertRaisesRegex(verify.Mismatch, "has 3 records"):
            verify.check_version(verify.check_chain(make_journal(2)), verify.check_chain(make_journal(3)))


class Anchor(unittest.TestCase):
    def setUp(self):
        self.version = b'{"records":[]}'
        self.digest = hashlib.sha256(self.version).hexdigest()
        self.proof = verify.OTS_HEADER + bytes.fromhex(self.digest) + b"rest of the proof"

    def test_valid(self):
        verify.check_anchor({"journalSha256": self.digest}, self.version, self.proof)

    def test_changed_version(self):
        with self.assertRaises(verify.Mismatch):
            verify.check_anchor({"journalSha256": self.digest}, self.version + b" ", self.proof)

    def test_proof_for_another_file(self):
        with self.assertRaises(verify.Mismatch):
            verify.check_anchor({"journalSha256": self.digest}, self.version, verify.OTS_HEADER + b"\0" * 32)


if __name__ == "__main__":
    unittest.main()
