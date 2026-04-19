import random
import sqlite3
import time


class QueueManager:
    def __init__(
        self,
        conn: sqlite3.Connection,
        max_depth: int,
        max_frontier: int = 5000,
        max_retries: int = 3,
        retry_base_seconds: float = 1.5,
    ) -> None:
        self.conn = conn
        self.max_depth = max_depth
        self.max_frontier = max_frontier
        self.max_retries = max_retries
        self.retry_base_seconds = retry_base_seconds

    def enqueue_seed(self, url: str) -> None:
        self.enqueue(url, depth=0)

    def should_apply_backpressure(self) -> bool:
        row = self.conn.execute(
            "SELECT COUNT(*) AS c FROM frontier WHERE state IN ('READY','FETCHING','RETRY_WAIT')"
        ).fetchone()
        return int(row["c"]) >= self.max_frontier

    def enqueue(self, url: str, depth: int) -> bool:
        now = int(time.time())
        if depth > self.max_depth:
            self.conn.execute(
                """
                INSERT OR IGNORE INTO frontier(url, depth, state, enqueued_at)
                VALUES (?, ?, 'SKIPPED_DEPTH', ?)
                """,
                (url, depth, now),
            )
            self.conn.commit()
            return False

        self.conn.execute(
            """
            INSERT OR IGNORE INTO frontier(url, depth, state, enqueued_at)
            VALUES (?, ?, 'READY', ?)
            """,
            (url, depth, now),
        )
        self.conn.commit()
        return True

    def dequeue(self) -> tuple[str, int] | None:
        now = int(time.time())
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            row = self.conn.execute(
                """
                SELECT url, depth
                FROM frontier
                WHERE
                  state = 'READY'
                  OR (state = 'RETRY_WAIT' AND next_retry_at <= ?)
                ORDER BY depth ASC, enqueued_at ASC
                LIMIT 1
                """,
                (now,),
            ).fetchone()
            if not row:
                self.conn.execute("COMMIT")
                return None

            self.conn.execute(
                "UPDATE frontier SET state='FETCHING' WHERE url=?",
                (row["url"],),
            )
            self.conn.execute("COMMIT")
            return row["url"], int(row["depth"])
        except Exception:
            self.conn.execute("ROLLBACK")
            raise

    def mark_fetched(self, url: str) -> None:
        self.conn.execute("UPDATE frontier SET state='FETCHED' WHERE url=?", (url,))
        self.conn.commit()

    def mark_indexed(self, url: str) -> None:
        self.conn.execute("UPDATE frontier SET state='INDEXED' WHERE url=?", (url,))
        self.conn.commit()

    def mark_failed(self, url: str, retryable: bool) -> None:
        row = self.conn.execute(
            "SELECT retry_count FROM frontier WHERE url=?",
            (url,),
        ).fetchone()
        retry_count = int(row["retry_count"]) if row else 0

        if retryable and retry_count < self.max_retries:
            delay = self.retry_base_seconds * (2**retry_count) + random.random()
            next_retry = int(time.time() + delay)
            self.conn.execute(
                """
                UPDATE frontier
                SET state='RETRY_WAIT', retry_count=retry_count+1, next_retry_at=?
                WHERE url=?
                """,
                (next_retry, url),
            )
        else:
            self.conn.execute(
                "UPDATE frontier SET state='FAILED_PERM' WHERE url=?",
                (url,),
            )
        self.conn.commit()

    def stats(self) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT state, COUNT(*) AS c FROM frontier GROUP BY state"
        ).fetchall()
        out: dict[str, int] = {}
        for row in rows:
            out[str(row["state"])] = int(row["c"])
        return out

