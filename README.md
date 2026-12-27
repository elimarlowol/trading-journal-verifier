# Trading journal verifier

A small script that checks whether the [Option Lemma trading journal](https://optionlemma.com/journal/) was edited after the fact.

Most track records ask you to trust a screenshot. This one can be recomputed. Every trade in the journal carries a hash that depends
on the trade before it, so changing one old entry breaks every hash after it. Once a day the whole journal is also timestamped on the
Bitcoin blockchain, so an older version can't be swapped for a new one later.

You don't need an account, and there is nothing to install besides Python 3.9 or newer.

## Run it

```
git clone https://github.com/elimarlowol/trading-journal-verifier
cd trading-journal-verifier
python3 verify.py --history --anchors
```

The output on December 27, 2026:

```
Chain: 58 records, every hash matches.
Last hash: e01846cc8a19437bb99c8d0f9964927217d9eccc85a6e57bdbabe3d0fd14ed33
History: 233 of 233 archived versions agree with this journal.
Anchors: 37 of 37 daily proofs cover the version they name.
```

The full check downloads a few hundred small files and takes about half a minute. `python3 verify.py` alone checks the chain in a
second.

If something was changed, the script names the record and exits with code 1:

```
MISMATCH: record #20 does not match its hash
```

## What each check means

| Check | What it does | What it catches |
|---|---|---|
| Chain (always) | Recomputes the hash of every trade | An edited price, time or leg; a removed trade in the middle |
| `--history` | Compares every archived version with today's journal | A journal that was rewritten with all its hashes recomputed; trades dropped from the end |
| `--anchors` | Checks that each day's timestamp proof covers the journal version it names | A proof that belongs to another file |

The script reads the list of versions from our site. A copy you saved yourself is stronger evidence: keep one, and check it later with
`python3 verify.py --file my-copy.json`. Its last hash must still be in the journal.

## How the hash is built

For record number N:

```
sha256( hash of record N-1  +  newline  +  record N )
```

- The record is four fields: `entry`, `loggedAt`, `n` and `pubId`. They are written as JSON with sorted keys and no spaces.
- `entry` is what was known at the fill: the legs, the price, the maximum risk and the time.
- The first record uses 64 zeros in place of the previous hash.

The result of a trade is added later, so it isn't part of the hash. Archived versions and daily timestamps cover it.

You don't have to use this script. The rule above is enough to write your own in any language.

## Check the date

[OpenTimestamps](https://opentimestamps.org/) proves that a file existed before a certain Bitcoin block. For any day since November 20,
2026:

```
pip install opentimestamps-client
curl -O https://optionlemma.com/api/journal/anchors/2026-12-01.json
curl -O https://optionlemma.com/api/journal/anchors/2026-12-01.ots
```

Open the `.json` file and download the journal version from its `versionUrl` as `journal.json`. Then:

```
ots upgrade 2026-12-01.ots
ots --no-bitcoin verify -f journal.json 2026-12-01.ots
```

The last command prints a block number and a `merkleroot`. Look the block up in any Bitcoin explorer: the two values must match. If
you run your own Bitcoin node, leave out `--no-bitcoin` and the tool does this step for you. A proof from the last few hours may still
be waiting for its block.

## What this does not prove

- **That every trade was published.** The hashes show that published trades weren't changed. They can't show a trade that was never
  published.
- **That the fills are real.** The script checks the record, not a brokerage account.
- **That the strategy will keep working.** Past results don't predict future ones.

## Tests

```
python3 -m unittest discover tests
```

## Links

- [The journal](https://optionlemma.com/journal/), including the losing trades
- [How to verify it in your browser](https://optionlemma.com/how-to-verify/)
- [How a tamper-evident trading journal works](https://optionlemma.com/learn/tamper-evident-trading-journal/)

Option Lemma is an educational project. Nothing here is investment advice.

## License

MIT
