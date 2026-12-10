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

## Container

`docker compose up --build` runs one service and stores its SQLite docket in a named volume.
