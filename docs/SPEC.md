# Review inputs and workbench

The pair catalog is a JSON array of `item`, `version`, `prompt`, `candidates`, `models` and activation `began`. Exactly two stable candidate keys and two model names are present. `review-sources.json` contains `sources` and `seats`. A source declares `alias`, `upstream`, `first` and optional open-ended `last` as null. A seat declares `reviewer`, `role`, `opens`, and `stops`. Curation seats can request full views while blind seats can request blind views.

Each ballot row has `identifier`, `judge`, `item`, `version`, `prompt`, `left`, `right`, `choice`, `sent` and `received`. `choice` is `left`, `right`, `tie` or `skip`. Scan accepts `cutoff`, optional `earliest` and optional `items`. Receipt at `cutoff` is not visible. The response contains canonical candidate totals, orientation totals, transport stats and discarded counts.

Ballot counts are reported for debugging, but evaluation counts **independent original review sessions**, not delivered rows. A session is the root upstream of a ballot's gateway lineage, so several gateways that wrap one upstream still contribute a single session. A session supports a candidate only when every effective decision ballot it delivered agrees; if its decisions conflict the session supplies no definite support. Ties, skips, wrong versions and post-cutoff receipts keep their own buckets and never become definite support. Replaying a delivery, changing import batching or receiving a duplicate does not change the recorded evidence.

A reveal proof must be able to select two ballots from **different sessions** that support the same candidate while being displayed in opposite order (`catalog` vs `reversed`), so agreement cannot be explained by position bias. `explain` returns the per-session trace, the counterproof (or null), and any unblinding time.

A ticket request has `name`, `item`, `version`, `reviewer` and `at`. A workbench request has `ticket`, `mode` and `at`, optional `policy` (`auto`, `preserve`, `reveal`) and optional `minimum` (default 2). An export request has `name`, `scan`, vote `minimum` and optional `blind` (default true); each stored manifest has a digest. Use `explain`, `lineage`, `catalog`, `history`, `reveals` and `compare` to inspect individual records.

A `full` open is permanent unblinding: once it succeeds, that candidate version is quarantined from every later blind deck regardless of cutoff, reticket or restart, and ballots received after it are not blind evidence for that pair. A `full` request is honoured only when the pair already meets the independent-session floor; otherwise the workbench answers `decision: preserve` with model names (mapping sealed), the acceptance state and the next independent blind seat window, and keeps the pair eligible for blind acceptance. Both decisions are durable receipts readable at entry and in `history`; frozen manifests and workbench receipts remain auditable.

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
| GET /docket/reveals | empty |
| POST /ballots/extent | optional item |
| POST /tickets | ticket request |
| POST /desk | desk request |
| POST /desk/history | ticket |
| POST /holdout | export request |
| POST /holdout/read | name |
| POST /holdout/compare | earlier and later manifest names |
| GET /holdout | empty |
