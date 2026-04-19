import sqlite3
from pathlib import Path


def connect(db_path: str) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS pages (
            id INTEGER PRIMARY KEY,
            url TEXT NOT NULL UNIQUE,
            depth INTEGER NOT NULL,
            status TEXT NOT NULL,
            title TEXT,
            content TEXT,
            error TEXT,
            fetched_at INTEGER
        );

        CREATE TABLE IF NOT EXISTS frontier (
            url TEXT PRIMARY KEY,
            depth INTEGER NOT NULL,
            state TEXT NOT NULL,
            retry_count INTEGER NOT NULL DEFAULT 0,
            next_retry_at INTEGER NOT NULL DEFAULT 0,
            enqueued_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS links (
            src_url TEXT NOT NULL,
            dst_url TEXT NOT NULL,
            PRIMARY KEY (src_url, dst_url)
        );

        CREATE TABLE IF NOT EXISTS terms (
            id INTEGER PRIMARY KEY,
            term TEXT NOT NULL UNIQUE,
            df INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS postings (
            term_id INTEGER NOT NULL,
            page_id INTEGER NOT NULL,
            tf INTEGER NOT NULL,
            title_tf INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (term_id, page_id),
            FOREIGN KEY (term_id) REFERENCES terms(id) ON DELETE CASCADE,
            FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS doc_stats (
            page_id INTEGER PRIMARY KEY,
            doc_len INTEGER NOT NULL,
            FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_frontier_ready
            ON frontier(state, depth, enqueued_at);
        CREATE INDEX IF NOT EXISTS idx_frontier_retry
            ON frontier(state, next_retry_at);
        CREATE INDEX IF NOT EXISTS idx_postings_term
            ON postings(term_id);
        """
    )
    conn.commit()

