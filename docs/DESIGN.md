# Paired review docket

The pair catalog records candidate versions, their public keys and the prompt revision. The registry maps evaluator gateways to upstream sources and defines reviewer seats over time. A ballot is a delivered choice for the exact presented keys. Duplicate delivery IDs share the earliest receipt. Conflicting retries fail without applying the rest of the upload.

Scanning selects the active pair versions and a prefix of received ballots. The comparison layer rejects deliveries for unrelated prompts, expired sources and invalid candidate layouts. Statistics translate the two displayed positions to stable candidate identities before calculating vote shares.

An independent workbench receives exact pair requests and opens stored tickets under its seats. Blind opens return the displayed keys and full opens return a provenance field. The docket stores the opening receipt with the pair ticket reference. Holdout manifests are content-addressed records that can be fetched across restarts.
