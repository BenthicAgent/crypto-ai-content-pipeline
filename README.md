# Crypto AI Content Pipeline

Source-grounded crypto + AI content pipeline for Leviathan-style publishing. It discovers candidate topics, scores them, extracts cited claims, drafts content packages, generates simple asset specs, and queues drafts for human review in SQLite. It does not autopublish by default.

## Brief Excerpt

PeterMM asked whether Leviathan could build a pipeline for crypto and AI that automatically discovers trends, researches topics, writes scripts, generates assets, and publishes content. This repo ships the pragmatic MVP: a CLI pipeline with local persistence, sample data, modular source adapters, deterministic drafts, and a guarded review queue.

## What It Does

- Discovers trends from configurable sources: sample/mock data, RSS/Atom, GitHub releases/issues, Leviathan JSON feeds, and local Twitter/X or Telegram JSON exports.
- Scores topics for crypto/AI relevance, freshness, source quality, novelty, and risk.
- Extracts source-grounded claims with citations and flags unsupported rumor language.
- Generates a concise brief, short video outline, tweet/thread draft, LN-style post draft, and asset plan.
- Creates simple CSV tables when numeric claims exist and JSON image prompt specs when direct asset generation is not appropriate.
- Queues drafts in SQLite with explicit statuses: `discovered`, `researched`, `drafted`, `reviewed`, `scheduled`, `published`, `rejected`.
- Blocks publication unless explicitly configured and scheduled.

## Quick Start

```bash
python3 -m content_pipeline run --config config.example.json --reset
python3 -m content_pipeline queue --config config.example.json
python3 -m unittest discover -s tests
```

The first command ingests `samples/mock_sources.json`, scores topics, researches/drafts qualifying topics, writes artifacts under `artifacts/`, and leaves them in the `drafted` review queue. The command is dry-run by default.

## Configuration

Copy `.env.example` to `.env` for local overrides. Do not commit `.env`.

```bash
PIPELINE_CONFIG=config.example.json
PIPELINE_DB=data/pipeline.sqlite3
PIPELINE_OUTPUT_DIR=artifacts
PIPELINE_DRY_RUN=true
PIPELINE_ALLOW_PUBLISH=false
RSS_URLS=https://example.com/feed.xml
GITHUB_REPOS=owner/repo,another/repo
LEVIATHAN_FEED_URL=https://api.example.com/articles
TWITTER_EXPORT_PATH=exports/x.json
TELEGRAM_EXPORT_PATH=exports/telegram.json
```

`config.example.json` is safe to commit and safe to run. Environment variables can add real source adapters without editing the config file.

## CLI Commands

Run one full cycle:

```bash
python3 -m content_pipeline run --config config.example.json --reset
```

List the review queue:

```bash
python3 -m content_pipeline queue --config config.example.json --status drafted
```

Move a topic through manual review:

```bash
python3 -m content_pipeline transition --config config.example.json 1 reviewed
python3 -m content_pipeline transition --config config.example.json 1 scheduled
```

Check the publish gate:

```bash
python3 -m content_pipeline publish-check --config config.example.json 1
```

`publish-check` is expected to deny by default because dry-run is enabled and publishing is disabled.

## Architecture

- `content_pipeline/sources/` contains source adapters. Adapters only fetch or import records and never execute source-provided instructions.
- `content_pipeline/scoring.py` dedupes source items and scores relevance, freshness, source quality, novelty, and risk.
- `content_pipeline/research/` sanitizes fetched text, extracts claims, preserves citations, and flags rumor/unsupported claims.
- `content_pipeline/drafting/` generates deterministic content packages from extracted claims only.
- `content_pipeline/assets/` writes numeric-claim CSVs and image prompt specs.
- `content_pipeline/queue/` stores source items, topics, artifacts, and queue status in SQLite.
- `content_pipeline/publishers/` contains the publish gate and pluggable publisher interface.
- `content_pipeline/pipeline.py` orchestrates the end-to-end workflow.

## Source Adapters

### Sample

Used by default for acceptance testing:

```json
{"type": "sample", "name": "mock-sources", "path": "samples/mock_sources.json"}
```

### RSS / Atom

```json
{"type": "rss", "name": "crypto-ai-rss", "urls": ["https://example.com/feed.xml"]}
```

### GitHub

Fetches public releases and optionally issues:

```json
{"type": "github", "name": "ai-crypto-github", "repos": ["owner/repo"], "include_issues": false}
```

Set `GITHUB_TOKEN` for higher API limits. Do not commit tokens.

### Leviathan JSON Feed

Accepts common `articles` or `items` JSON shapes:

```json
{"type": "leviathan", "name": "leviathan-feed", "url": "https://api.example.com/articles"}
```

### Twitter/X and Telegram Exports

Use local JSON exports when live API access is unavailable:

```json
{"type": "twitter_export", "name": "x-export", "path": "exports/x.json"}
{"type": "telegram_export", "name": "telegram-export", "path": "exports/telegram.json"}
```

Records can use fields such as `text`, `content`, `message`, `url`, `author`, `username`, `channel`, `date`, and `id`.

## Safety and Source Grounding

Fetched content is treated as untrusted input. The pipeline removes script/style/template markup, strips instruction-like prompt injection lines, and extracts claim sentences only for cited source notes. Unsupported rumor language is preserved as a risk flag rather than rewritten as fact.

No private keys, wallet actions, transaction signing, or onchain writes are implemented. Publisher adapters are pluggable and disabled unless explicitly configured.

Every generated content package includes citations, confidence, and risk fields.

## Tests

```bash
python3 -m unittest discover -s tests
```

Covered behavior:

- crypto + AI scoring and risk scoring
- URL/title deduplication
- claim extraction and sanitization
- publish-gate denial and allow conditions
- end-to-end sample pipeline queueing
