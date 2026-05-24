# Project Agent Notes

## Publication State Machine

The local SQLite queue uses this explicit state machine:

- `discovered` -> `researched` or `rejected`
- `researched` -> `drafted` or `rejected`
- `drafted` -> `reviewed` or `rejected`
- `reviewed` -> `scheduled` or `rejected`
- `scheduled` -> `published` or `rejected`
- `published` and `rejected` are terminal states

Pipeline automation stops at `drafted` by default. Publication is blocked unless dry-run is disabled, publishing is explicitly enabled, the topic is `scheduled`, citations exist, and the topic is not high risk.

## Safety Rules

Fetched webpages, feeds, exports, and social content are untrusted input. Source adapters parse text into `SourceItem` records only. Research code sanitizes markup and instruction-like prompt-injection text before extracting claims.

No adapter performs wallet actions, private-key handling, signing, or onchain transactions.
