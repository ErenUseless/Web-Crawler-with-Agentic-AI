# Single Node Web Crawler Search

This project implements a single-machine crawler and search system matching `project.YAML`.

## Architecture

- crawler (`web_crawler/crawler.py`)
- fetcher (`web_crawler/fetcher.py`)
- parser (`web_crawler/parser.py`)
- indexer (`web_crawler/indexer.py`)
- search engine (`web_crawler/search_engine.py`)
- queue manager (`web_crawler/queue_manager.py`)
- persistent storage (`web_crawler/storage.py`, SQLite)
- interfaces: CLI + Web UI (`web_crawler/cli.py`, `web_crawler/web_ui.py`)

## Guarantees

- BFS crawl order with depth limit
- Global URL deduplication using URL normalization + unique frontier/page records
- Backpressure via configurable `max_frontier`
- Incremental indexing per fetched page
- Search while crawling (same process, concurrent thread)
- Retry policy and resilience for transient fetch failures
- Observable progress through `status` command and persisted state tables

## How The Project Works

The system runs in one process and stores all state in SQLite. Crawling and searching can run at the same time.

1. A seed URL is submitted (CLI `--origin` or Web UI `Start scan`).
2. The queue manager inserts the normalized URL into the frontier as `READY`.
3. The crawler loop dequeues URLs in BFS order (lower depth first), marks them `FETCHING`, and passes them to the fetcher.
4. The fetcher downloads HTML with timeout/size/content-type checks and marks transient vs permanent failures.
5. The parser extracts title, body text, and normalized outgoing links.
6. The crawler stores page data, records discovered links, and enqueues new URLs (unless depth/backpressure limits block them).
7. The indexer tokenizes content and updates a manual inverted index (`terms` + `postings`) incrementally.
8. The search engine runs ranked retrieval against the current index, so results are available while crawl is still active.

### Queue States

Frontier URLs move through these states:

- `READY`: waiting to be fetched
- `FETCHING`: currently leased by crawler worker
- `RETRY_WAIT`: temporary failure, waiting for retry time
- `FETCHED`: content successfully fetched
- `INDEXED`: page indexed and searchable
- `FAILED_PERM`: non-retryable or max retries reached
- `SKIPPED_DEPTH`: discovered beyond allowed depth

### Data Model (SQLite)

Core tables:

- `frontier`: crawl queue state and retry metadata
- `pages`: fetched page metadata/content/status
- `links`: discovered page-to-page edges
- `terms`: unique dictionary terms + document frequency
- `postings`: term-to-document mappings with term frequencies
- `doc_stats`: per-document length used in ranking

### Ranking

Search uses a lightweight tf-idf-style score with length normalization and title boosting:

- higher score for terms frequent in a document
- lower impact for globally common terms
- small boost when query terms appear in the page title

## Run

```bash
python main.py --origin https://example.com --depth 2
```

Then in interactive mode:

- `status`
- `search example query`
- `wait 2`
- `stop`

## Run Web UI

```bash
python main.py --ui web --host 127.0.0.1 --port 8080
```

Open `http://127.0.0.1:8080`.

From the Web UI:

- enter target website + depth in **Scan website**
- click **Start scan**
- watch live status + recent activity (auto-refresh)
- use **Search** to query indexed pages during crawl
- click **Stop scan** to stop the current run

- `GET /` renders status + search UI
- `GET /status` returns JSON crawl state counts
- `GET /search?q=term` returns JSON search results
- `GET /recent` returns JSON list of recently fetched pages
- `GET /config` returns running/origin/depth JSON
- `POST /start` starts a new scan (form post)
- `POST /stop` stops the current scan

## Practical Notes

- This is intentionally a single-node design (no Kafka/RabbitMQ/Elasticsearch).
- SQLite uses WAL mode for better concurrent read/write behavior.
- Backpressure is controlled by `--max-frontier`.
- If no results appear initially, the crawler may still be collecting/indexing pages.

