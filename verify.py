#!/usr/bin/env python3
"""Check the Option Lemma trading journal yourself.

Downloads the public journal and recomputes every hash. No packages needed: Python 3.9+ only.

    python3 verify.py                  # the hash chain
    python3 verify.py --history        # plus: every archived version agrees with today's journal
    python3 verify.py --anchors        # plus: every daily OpenTimestamps proof covers the version it names
    python3 verify.py --file my.json   # a journal saved on your disk

Exit code: 0 - everything matches, 1 - something does not, 2 - could not run the check.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

SITE = "https://optionlemma.com"
GENESIS = "0" * 64
# First bytes of every OpenTimestamps proof, then version 1 and the SHA-256 marker; the 32-byte hash comes next.
OTS_HEADER = bytes.fromhex("004f70656e54696d657374616d7073000050726f6f6600bf89e2e884e89294") + b"\x01\x08"


class Number(str):
    """A number kept exactly as it is written in the file, so 4.20 or 1e-7 is never reformatted."""


class Mismatch(Exception):
    """The journal does not match its own hashes."""


def parse(data: bytes):
    return json.loads(data, parse_float=Number, parse_int=Number)


def canonical(value) -> str:
    """JSON with sorted keys and no spaces: the exact text that is hashed."""
    if isinstance(value, Number):
        return str(value)
    if isinstance(value, dict):
        return "{" + ",".join(f"{canonical(k)}:{canonical(value[k])}" for k in sorted(value)) + "}"
    if isinstance(value, list):
        return "[" + ",".join(canonical(v) for v in value) + "]"
    return json.dumps(value, ensure_ascii=False)


def link(previous: str, record: dict) -> str:
    """Hash of a record: sha256(previous hash + newline + canonical {entry, loggedAt, n, pubId})."""
    body = {key: record[key] for key in ("n", "pubId", "loggedAt", "entry")}
    return hashlib.sha256(f"{previous}\n{canonical(body)}".encode()).hexdigest()


def check_chain(journal: dict) -> list[str]:
    """Recompute the chain. Returns the hashes in order, raises Mismatch at the first record that is wrong."""
    records = journal.get("records")
    if not isinstance(records, list):
        raise Mismatch("this file has no list of records")
    numbered = sorted((r for r in records if r.get("n") is not None), key=lambda r: int(r["n"]))
    hashes: list[str] = []
    for expected, record in enumerate(numbered, start=1):
        if int(record["n"]) != expected:
            raise Mismatch(f"record #{expected} is missing (the next one is #{record['n']})")
        try:
            found = link(hashes[-1] if hashes else GENESIS, record)
        except KeyError as missing:
            raise Mismatch(f"record #{expected} has no {missing}") from None
        if found != record.get("chainHash"):
            raise Mismatch(f"record #{expected} does not match its hash")
        hashes.append(found)
    return hashes


def check_version(current: list[str], old: list[str]) -> None:
    """An archived version must be the beginning of today's chain."""
    if len(old) > len(current):
        raise Mismatch(f"it has {len(old)} records, today's journal has only {len(current)}")
    for n, (then, now) in enumerate(zip(old, current), start=1):
        if then != now:
            raise Mismatch(f"record #{n} was different")


def check_anchor(meta: dict, version: bytes, proof: bytes) -> None:
    """The proof must cover the hash in the day's file, and that hash must be the hash of the version it names."""
    digest = hashlib.sha256(version).hexdigest()
    if digest != meta.get("journalSha256"):
        raise Mismatch("the version's SHA-256 is not the one in the day's file")
    if not proof.startswith(OTS_HEADER + bytes.fromhex(digest)):
        raise Mismatch("the .ots proof covers a different hash")


def fetch(path: str) -> bytes:
    request = urllib.request.Request(SITE + path, headers={"User-Agent": "trading-journal-verifier"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def report(items: list[str], check) -> int:
    """Run `check` for every item, print the failures, return how many there were."""

    def run(item: str) -> str | None:
        try:
            check(item)
        except Mismatch as problem:
            return f"  MISMATCH {item}: {problem}"
        return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        problems = [line for line in pool.map(run, items) if line]
    print("\n".join(problems), end="\n" if problems else "")
    return len(problems)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the Option Lemma trading journal yourself.")
    parser.add_argument("--file", help="check a journal saved on your disk instead of downloading it")
    parser.add_argument("--history", action="store_true", help="compare every archived version with today's journal")
    parser.add_argument("--anchors", action="store_true", help="check that every daily OpenTimestamps proof covers its version")
    args = parser.parse_args()

    if args.file:
        with open(args.file, "rb") as file:
            journal = parse(file.read())
    else:
        journal = parse(fetch("/api/journal"))
    try:
        current = check_chain(journal)
    except Mismatch as problem:
        print(f"MISMATCH: {problem}")
        return 1
    print(f"Chain: {len(current)} records, every hash matches.")
    if current:
        print(f"Last hash: {current[-1]}")

    failures = 0
    if args.history:
        ids = [v["id"] for v in json.loads(fetch("/api/journal/versions"))["versions"]]
        bad = report(ids, lambda i: check_version(current, check_chain(parse(fetch(f"/api/journal/v/{i}")))))
        print(f"History: {len(ids) - bad} of {len(ids)} archived versions agree with this journal.")
        failures += bad
    if args.anchors:
        days = json.loads(fetch("/api/journal/anchors"))["days"]

        def anchor(day: str) -> None:
            meta = json.loads(fetch(f"/api/journal/anchors/{day}.json"))
            if "versionUrl" not in meta:
                raise Mismatch("the day's file does not name a version")
            check_anchor(meta, fetch(meta["versionUrl"]), fetch(f"/api/journal/anchors/{day}.ots"))

        bad = report(days, anchor)
        print(f"Anchors: {len(days) - bad} of {len(days)} daily proofs cover the version they name.")
        print("To check a proof against the Bitcoin blockchain, see README: Check the date.")
        failures += bad
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as error:
        print(f"Could not run the check: {error}", file=sys.stderr)
        sys.exit(2)
