# Product Requirements Document (PRD)

## Product Name

Single-Node Web Crawler Search

## Objective

Build a production-minded, single-machine web crawler and searchable index system that:

- crawls from a user-provided origin URL up to depth `k`
- deduplicates URLs globally
- applies queue backpressure and retry policies
- indexes content incrementally while crawling
- supports low-latency search during active crawling
- provides both CLI and minimal Web UI control surfaces

This PRD is written so an AI coding agent can implement the product directly.

## Problem Statement

Users need a lightweight crawler/search engine for local or small-scale deployments without distributed infrastructure. Existing enterprise tools are heavy for this use case. The product should demonstrate core systems design and algorithms with minimal dependencies.

## Success Criteria

The product is successful when:

1. A user can start a crawl from CLI or Web UI using an origin URL and depth.
2. The system crawls pages in BFS order and avoids duplicate crawls.
3. Search returns relevant results while the crawl is still running.
4. The UI shows real-time crawl progress and recent activity.
5. Fetch failures are handled robustly with retry logic and permanent-fail classification.
6. The system runs on a single machine with SQLite persistence.

## In-Scope

- Single-process or single-machine multi-threaded architecture
- Manual queue manager
- Manual inverted index + ranking logic
- URL normalization and dedup
- HTML parsing and text extraction
- Basic crawl observability
- CLI and minimal Web UI

## Out-of-Scope

- Distributed workers
- External queue brokers (Kafka, RabbitMQ, etc.)
- External search engines (Elasticsearch, Solr, etc.)
- Full crawler frameworks
- Authentication-heavy crawling
- JavaScript rendering browser automation

## Non-Functional Requirements

- Single-machine execution
- Incremental indexing
- Controlled resource usage (timeouts, body limits, queue limits)
- Resilience to fetch failures
- Observable progress
- Low search latency
- No duplicate crawls

## Target Users

- Developers learning crawler/search internals
- Small teams needing local indexed crawling
- Demo and interview project users

## User Stories

1. As a user, I can enter a website and depth in Web UI and start scanning.
2. As a user, I can stop a running scan from Web UI.
3. As a user, I can monitor crawl states and recent fetched pages.
4. As a user, I can search indexed content while scan is active.
5. As a CLI user, I can run crawl and search commands interactively.

## Functional Requirements

## 1) Crawler

- Start from one origin URL.
- Traverse links with BFS ordering.
- Enforce max depth `k`.
- Normalize URLs before enqueue.
- Skip unsupported schemes.

## 2) Queue Manager

- Maintain frontier states:
  - `READY`, `FETCHING`, `RETRY_WAIT`, `FETCHED`, `INDEXED`, `FAILED_PERM`, `SKIPPED_DEPTH`
- Dequeue BFS (depth ascending, enqueue time ascending).
- Enforce backpressure with configurable frontier threshold.
- Retry transient failures with exponential backoff.

## 3) Fetcher

- HTTP/HTTPS only.
- Configurable timeout.
- Configurable max response size.
- Content-type filtering for HTML-like pages.
- Retryable vs permanent error classification.

## 4) Parser

- Extract title and visible text.
- Extract outgoing links from anchor tags.
- Normalize discovered URLs.
- Deduplicate links per page.

## 5) Indexer

- Manual inverted index in SQLite.
- Tokenization of text + title.
- Incremental index update per fetched page.
- Store doc statistics for ranking normalization.

## 6) Search Engine

- Query tokenization.
- Ranked retrieval (tf-idf style + title boost).
- Return top-N results with score/title/url.
- Must function while crawler runs.

## 7) Persistence

- SQLite schema for pages, frontier, links, terms, postings, doc stats.
- WAL mode enabled for concurrent read/write behavior.

## 8) Interfaces

### CLI

- Start crawl with origin and depth.
- Commands: `status`, `search <query>`, `wait <sec>`, `stop`.

### Web UI

- Enter origin URL + depth and start scan.
- Stop scan.
- Show live status counts and recent activity.
- Search box with ranked result rendering.
- JSON endpoints:
  - `/status`
  - `/recent`
  - `/config`
  - `/search?q=...`
  - `/start` (POST)
  - `/stop` (POST)

## Data Schema Requirements (Minimum)

- `frontier(url, depth, state, retry_count, next_retry_at, enqueued_at)`
- `pages(id, url, depth, status, title, content, error, fetched_at)`
- `links(src_url, dst_url)`
- `terms(id, term, df)`
- `postings(term_id, page_id, tf, title_tf)`
- `doc_stats(page_id, doc_len)`

All uniqueness constraints required for deduplication must be enforced at DB level.

## Ranking Requirements

Use a lightweight formula that includes:

- term frequency within document
- inverse document frequency across corpus
- optional document length normalization
- title field boost

## AI Implementation Instructions

The coding AI must follow this execution plan:

1. Create project structure and modules:
   - `web_crawler/storage.py`
   - `web_crawler/queue_manager.py`
   - `web_crawler/fetcher.py`
   - `web_crawler/parser.py`
   - `web_crawler/indexer.py`
   - `web_crawler/search_engine.py`
   - `web_crawler/crawler.py`
   - `web_crawler/web_ui.py`
   - `web_crawler/cli.py`
   - `main.py`
2. Implement SQLite schema initialization first.
3. Implement queue manager with BFS + retry + backpressure.
4. Implement fetcher/parser pipeline.
5. Implement crawler loop integrating queue/fetch/parser/index.
6. Implement inverted index and search ranking.
7. Implement CLI commands.
8. Implement Web UI controls and status/search endpoints.
9. Add README usage and architecture explanation.
10. Run lint and smoke tests:
   - CLI help runs
   - web UI starts
   - start/stop endpoints work
   - `/status` and `/search` return valid responses

## Multi-Agent Execution Plan (Required)

The AI should use specialized agents with clear boundaries:

- **Orchestrator Agent**: owns scope, acceptance, integration decisions.
- **Storage/Queue Agent**: DB schema, dedup invariants, queue transitions.
- **Fetch/Parse Agent**: networking/parsing robustness and URL normalization.
- **Index/Search Agent**: tokenization, postings updates, ranking and query SQL.
- **UI Agent**: web routes, controls, polling UX.
- **Validation Agent**: linting, smoke testing, endpoint verification.

Agent outputs must be merged by orchestrator and validated end-to-end.

## Milestones

### M1: Core Crawl Skeleton
- DB setup
- queue transitions
- fetch + parse basics

### M2: Incremental Index + Search
- terms/postings/doc_stats
- ranked query path

### M3: Interfaces
- CLI commands
- Web UI controls + status/search views

### M4: Hardening
- retries/backpressure tuning
- smoke tests and docs

## Acceptance Criteria Checklist

- [ ] Crawl can be started from CLI and Web UI.
- [ ] BFS with depth limit is enforced.
- [ ] Duplicate URLs are not crawled more than once.
- [ ] Retryable errors are retried with backoff.
- [ ] Non-retryable errors end in permanent failure state.
- [ ] Index updates incrementally after each fetched page.
- [ ] Search returns ranked results during active crawl.
- [ ] Web UI displays status and recent crawl activity.
- [ ] Project runs on a single machine without forbidden external systems.

## Risks and Mitigations

- **Risk:** SQLite writer contention under heavy activity.  
  **Mitigation:** WAL mode, short transactions, batched writes where helpful.

- **Risk:** Frontier explosion from high-link pages.  
  **Mitigation:** strict `max_frontier` backpressure and depth limits.

- **Risk:** Poor relevance quality.  
  **Mitigation:** improve tokenization/stopwords/title boosts incrementally.

- **Risk:** Crawl stalls due to repeated transient failures.  
  **Mitigation:** retry cap, clear permanent-failure transitions, status observability.

## Definition of Done

The product is done when all acceptance checklist items are true, interfaces are documented, and a new user can start crawling and search data in under five minutes using README instructions.

