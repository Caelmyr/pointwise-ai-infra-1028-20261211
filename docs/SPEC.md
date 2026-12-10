# Review inputs and workbench

The pair catalog is a JSON array of `item`, `version`, `prompt`, `candidates`, `models` and activation `began`. Exactly two stable candidate keys and two model names are present. `review-sources.json` contains `sources` and `seats`. A source declares `alias`, `upstream`, `first` and optional open-ended `last` as null. A seat declares `reviewer`, `role`, `opens`, and `stops`. Curation seats can request full views while blind seats can request blind views.

Each ballot row has `identifier`, `judge`, `item`, `version`, `prompt`, `left`, `right`, `choice`, `sent` and `received`. `choice` is `left`, `right`, `tie` or `skip`. Scan accepts `cutoff`, optional `earliest` and optional `items`. Receipt at `cutoff` is not visible. The response contains canonical candidate totals, orientation totals, transport stats and discarded counts.

A ticket request has `name`, `item`, `version`, `reviewer` and `at`. A workbench request has `ticket`, `mode` and `at`. An export request has `name`, `scan` and vote `minimum`. Each stored manifest has a digest. Use `explain`, `lineage`, `catalog`, `history` and `compare` to inspect individual records.

`seats ROLE AT` gives the next tick at or after `AT` when a seat of that exact role is open. It includes every seat of the role open at that tick. Seat roles in this query identify staffing windows. Existing desk permissions allow a curation reviewer to open a blind ticket.

| Method and path | Inputs |
|---|---|
| POST /setup | pairs and pedigree |
| POST /ballots | array of ballots |
| POST /report | scan |
| POST /report/item | scan and item |
| POST /docket/item | item |
| POST /docket/lineage | alias and at |
| POST /docket/seats | role and at |
| POST /ballots/extent | optional item |
| POST /tickets | ticket request |
| POST /desk | desk request |
| POST /desk/history | ticket |
| POST /holdout | export request |
| POST /holdout/read | name |
| POST /holdout/compare | earlier and later manifest names |
| GET /holdout | empty |
