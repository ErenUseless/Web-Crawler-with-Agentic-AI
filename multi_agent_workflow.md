# Multi-Agent Workflow

This document explains how the project was implemented with a multi-agent AI workflow, including agent responsibilities, prompt design, interaction patterns, and key technical decisions.

## 1) Workflow Overview

The system was developed with an **orchestrator-driven parallel workflow**:

1. The **Orchestrator Agent** parsed `project.YAML` and extracted hard constraints.
2. Three specialized design agents were launched in parallel:
   - storage/queue design
   - fetch/parse design
   - index/search design
3. The orchestrator merged outputs into a single architecture and implemented code modules.
4. Additional implementation focused on UI control and live observability.
5. A validation pass verified lint status and runtime smoke behavior.

This approach reduced design blind spots and kept each core subsystem aligned with the project rules.

## 2) Agents and Purposes

### Orchestrator Agent

**Purpose:** Convert spec into execution plan and integrate all outputs.

**Responsibilities:**
- Parse and enforce YAML constraints.
- Decompose the system into component tasks.
- Launch and manage specialist agents.
- Resolve cross-module consistency.
- Finalize implementation and run validations.

### Storage and Queue Agent

**Purpose:** Design persistence, lifecycle states, and crawl queue semantics.

**Responsibilities:**
- Propose SQLite schema and indexes.
- Define URL state transitions.
- Ensure global deduplication.
- Provide retry/backoff and backpressure strategy.
- Define invariants for no duplicate crawls.

### Fetch and Parse Agent

**Purpose:** Design robust manual network retrieval and HTML extraction.

**Responsibilities:**
- Define fetch-time safety controls (timeout, size limit, content-type checks).
- Classify retryable vs permanent failures.
- Specify HTML parsing strategy.
- Define URL normalization for dedupe.
- Provide link and text extraction design.

### Index and Search Agent

**Purpose:** Design manual inverted index and query ranking logic.

**Responsibilities:**
- Define terms/postings schema.
- Specify incremental indexing updates.
- Propose ranking formula (tf-idf style).
- Keep search responsive while crawling is active.
- Suggest SQL query shape for ranked retrieval.

### Web UI Agent (implemented by orchestrator phase)

**Purpose:** Provide minimal browser UX for scan control, progress, and search.

**Responsibilities:**
- Add seed URL + depth input.
- Start/stop crawling from UI.
- Show live crawl status and recent pages.
- Provide search box and render ranked results.
- Expose JSON endpoints for polling and integration.

### Validation Agent (implemented by orchestrator phase)

**Purpose:** Verify practical correctness after edits.

**Responsibilities:**
- Check lints.
- Run CLI and web smoke tests.
- Validate start/stop/status/recent/search flows.
- Confirm crawl + search concurrency behavior.

## 3) Prompts Used for Specialist Agents

The orchestrator used explicit prompts to keep outputs precise and actionable:

### Prompt: Storage and Queue

Requested:
- SQLite schema (`CREATE TABLE` statements)
- queue manager API
- URL lifecycle transitions
- failure/retry policy
- invariants preventing duplicate crawls

Intent:
- guarantee BFS and dedupe correctness
- define reliable queue semantics before coding

### Prompt: Fetch and Parse

Requested:
- stdlib-focused implementation plan
- fetch signatures and safety behavior
- parser signatures and robust link extraction
- URL normalization strategy

Intent:
- avoid heavy crawler frameworks
- ensure resilient fetch pipeline with manual logic

### Prompt: Index and Search

Requested:
- schema for manual inverted index
- tokenization and incremental update algorithm
- ranking formula and SQL query pattern
- search API signature

Intent:
- meet manual indexing/ranking constraint
- preserve low-latency query path

## 4) Interaction and Communication Model

The interaction model followed a **hub-and-spoke** architecture:

- **Hub:** Orchestrator agent
- **Spokes:** Specialist agents (storage/queue, fetch/parse, index/search)

Communication pattern:

1. Orchestrator sends bounded tasks with strict output format.
2. Each specialist returns structured recommendations.
3. Orchestrator reconciles differences and selects implementation details.
4. Orchestrator writes/edits code and performs integrated tests.

No direct specialist-to-specialist communication was required; integration happened at orchestration level.

## 5) Major Decisions and Rationale

## 5.1 Single-Machine Execution

**Decision:** Use one Python process with SQLite (WAL mode) and thread-based crawler/UI operation.

**Why:** Meets single-node requirement while enabling concurrent crawl + search access.

## 5.2 Queue and Dedup Strategy

**Decision:** Keep frontier and pages keyed by normalized URL uniqueness; dequeue in BFS order using depth then enqueue time.

**Why:** Enforces no duplicate crawls and depth-bounded exploration.

## 5.3 Backpressure

**Decision:** Introduce `max_frontier` threshold; pause link expansion when frontier pressure is high.

**Why:** Controls resource growth and stabilizes runtime on a single machine.

## 5.4 Failure Handling

**Decision:** Classify transient/permanent errors and apply exponential retry for transient failures.

**Why:** Improves resilience without endless retries.

## 5.5 Manual Inverted Index

**Decision:** Implement `terms`, `postings`, and `doc_stats` tables manually with incremental updates.

**Why:** Satisfies constraint forbidding ready-made search engines/libraries.

## 5.6 Ranking

**Decision:** Use lightweight tf-idf-style score with title boosting and document-length normalization.

**Why:** Good relevance/complexity balance and fast in-process execution.

## 5.7 UI and Observability

**Decision:** Build minimal web UI with polling endpoints (`/status`, `/recent`, `/config`) and search endpoint (`/search`).

**Why:** Meets requirement for observable progress and active search during crawling.

## 6) Implemented Components Mapped to Workflow

- `web_crawler/storage.py`: persistence initialization and schema creation.
- `web_crawler/queue_manager.py`: frontier queue lifecycle, retry, backpressure, stats.
- `web_crawler/fetcher.py`: bounded HTML fetching and error classification.
- `web_crawler/parser.py`: HTML text/link extraction and URL normalization.
- `web_crawler/indexer.py`: incremental indexing and ranking search logic.
- `web_crawler/search_engine.py`: search abstraction.
- `web_crawler/crawler.py`: end-to-end crawl orchestration loop.
- `web_crawler/web_ui.py`: browser control, progress view, and search UX.
- `web_crawler/cli.py`: entrypoint mode selection (CLI/Web).

## 7) Quality Controls Applied

- Lint diagnostics checked after substantive edits.
- CLI help and startup behavior validated.
- Web mode endpoints smoke-tested:
  - start scan
  - stop scan
  - status polling
  - recent activity feed
  - search endpoint

## 8) Summary

The multi-agent workflow was intentionally split by subsystem expertise, then integrated through a single orchestrator. This produced a system that follows the YAML constraints while remaining understandable, testable, and demonstrably aligned with single-machine crawling/search requirements.

