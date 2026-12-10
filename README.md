# Blindrank

Read paired inference comparisons, inspect evaluator deliveries, and export a ranking-evaluation deck. Reviewers open a stored ticket from a blind or curation seat.

## Local Python 3.11

```sh
export PYTHONPATH=src
python3 -m unittest discover -s tests -v
python3 -m blindrank demo
python3 -m blindrank bench --size 300
python3 -m blindrank fuzz --rounds 9
```

```sh
python3 -m blindrank --docket /tmp/blindrank.sqlite configure sample_data/ranking-pairs.json sample_data/review-sources.json
python3 -m blindrank --docket /tmp/blindrank.sqlite collect sample_data/gateway-ballots.jsonl
python3 -m blindrank --docket /tmp/blindrank.sqlite report sample_data/early.json
python3 -m blindrank --docket /tmp/blindrank.sqlite reserve sample_data/opal-ticket.json
python3 -m blindrank --docket /tmp/blindrank.sqlite desk sample_data/opal-blind.json
python3 -m blindrank --docket /tmp/blindrank.sqlite export sample_data/blind-deck.json
```

`serve` starts the HTTP API. See `docs/SPEC.md` for inputs and route names.

## Evidence is counted in independent sessions

Two ballots sharing one upstream are one session, even when a wrapper gateway
(`alpha-mirror`) forwards them. jade and opal have identical raw faces and
one/one position splits, but jade's ballots both trace to `r1` while opal's
trace to `r1` and `r2`. With `minimum: 2`, only opal has independent support:

```sh
python3 -m blindrank --docket /tmp/blindrank.sqlite explain sample_data/early.json jade
python3 -m blindrank --docket /tmp/blindrank.sqlite explain sample_data/early.json opal
```

`explain` prints the per-session trace, the release counterproof (two sessions,
opposite display order) and any unblinding time. `export` refuses pairs without
such a counterproof and lists them under `withheld`.

## Workbench policy and unblinding

A `full` open is unrecoverable: the candidate version leaves every later blind
deck and post-reveal receipts stop counting. The workbench therefore honours a
`full` request only when the pair already meets its independent-session floor,
and otherwise preserves it:

```sh
python3 -m blindrank --docket /tmp/blindrank.sqlite reserve sample_data/jade-ticket.json
python3 -m blindrank --docket /tmp/blindrank.sqlite desk sample_data/jade-full.json      # decision: preserve
python3 -m blindrank --docket /tmp/blindrank.sqlite desk sample_data/opal-full.json      # after reserving opal
python3 -m blindrank --docket /tmp/blindrank.sqlite reveals
python3 -m blindrank --docket /tmp/blindrank.sqlite history check-jade
python3 -m blindrank --docket /tmp/blindrank.sqlite seats blind 20
```

`preserve` returns model names for a repair ticket with the mapping sealed, the
acceptance state and the next blind-seat window; the pair stays eligible. A
`reveal` records an unblinding and the version is quarantined (`withheld`).
Pass `"policy": "preserve"` or `"policy": "reveal"` in a desk request to force
a route, and `"blind": false` in an export request for an internal manifest.

## Container

`docker compose up --build` runs one service and stores its SQLite docket in a named volume.
