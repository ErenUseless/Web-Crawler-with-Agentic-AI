import math
import sqlite3
import time
from collections import Counter

from .parser import tokenize


class Indexer:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def upsert_page(self, url: str, depth: int, status: str, title: str, content: str, error: str | None = None) -> int:
        fetched_at = int(time.time())
        self.conn.execute(
            """
            INSERT INTO pages(url, depth, status, title, content, error, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                depth=excluded.depth,
                status=excluded.status,
                title=excluded.title,
                content=excluded.content,
                error=excluded.error,
                fetched_at=excluded.fetched_at
            """,
            (url, depth, status, title, content, error, fetched_at),
        )
        row = self.conn.execute("SELECT id FROM pages WHERE url=?", (url,)).fetchone()
        self.conn.commit()
        return int(row["id"])

    def add_link(self, src_url: str, dst_url: str) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO links(src_url, dst_url) VALUES (?, ?)",
            (src_url, dst_url),
        )
        self.conn.commit()

    def index_page(self, page_id: int, title: str, content: str) -> None:
        title_tokens = tokenize(title)
        content_tokens = tokenize(content)
        all_tokens = title_tokens + content_tokens
        if not all_tokens:
            self.conn.execute(
                "INSERT OR REPLACE INTO doc_stats(page_id, doc_len) VALUES (?, ?)",
                (page_id, 0),
            )
            self.conn.commit()
            return

        tf_counter = Counter(all_tokens)
        title_tf_counter = Counter(title_tokens)

        self.conn.execute("BEGIN IMMEDIATE")
        try:
            old_rows = self.conn.execute(
                """
                SELECT t.term, p.tf
                FROM postings p
                JOIN terms t ON p.term_id = t.id
                WHERE p.page_id = ?
                """,
                (page_id,),
            ).fetchall()
            for row in old_rows:
                self.conn.execute(
                    "UPDATE terms SET df = CASE WHEN df > 0 THEN df - 1 ELSE 0 END WHERE term = ?",
                    (row["term"],),
                )
            self.conn.execute("DELETE FROM postings WHERE page_id=?", (page_id,))

            for term, tf in tf_counter.items():
                self.conn.execute(
                    "INSERT OR IGNORE INTO terms(term, df) VALUES (?, 0)",
                    (term,),
                )
                term_row = self.conn.execute(
                    "SELECT id FROM terms WHERE term=?",
                    (term,),
                ).fetchone()
                term_id = int(term_row["id"])
                self.conn.execute(
                    """
                    INSERT OR REPLACE INTO postings(term_id, page_id, tf, title_tf)
                    VALUES (?, ?, ?, ?)
                    """,
                    (term_id, page_id, int(tf), int(title_tf_counter.get(term, 0))),
                )
                self.conn.execute(
                    "UPDATE terms SET df = df + 1 WHERE id = ?",
                    (term_id,),
                )

            self.conn.execute(
                "INSERT OR REPLACE INTO doc_stats(page_id, doc_len) VALUES (?, ?)",
                (page_id, len(all_tokens)),
            )
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise

    def search(self, query: str, limit: int = 10) -> list[dict]:
        terms = sorted(set(tokenize(query)))
        if not terms:
            return []

        total_docs_row = self.conn.execute(
            "SELECT COUNT(*) AS c FROM pages WHERE status='FETCHED'"
        ).fetchone()
        total_docs = max(int(total_docs_row["c"]), 1)

        rows = self.conn.execute(
            """
            SELECT
                p.page_id,
                pg.url,
                pg.title,
                t.term,
                t.df,
                p.tf,
                p.title_tf,
                ds.doc_len
            FROM postings p
            JOIN terms t ON t.id = p.term_id
            JOIN pages pg ON pg.id = p.page_id
            JOIN doc_stats ds ON ds.page_id = p.page_id
            WHERE t.term IN ({})
              AND pg.status='FETCHED'
            """.format(",".join("?" * len(terms))),
            terms,
        ).fetchall()

        score_by_page: dict[int, float] = {}
        meta_by_page: dict[int, tuple[str, str]] = {}
        for row in rows:
            page_id = int(row["page_id"])
            df = max(int(row["df"]), 1)
            tf = int(row["tf"])
            title_tf = int(row["title_tf"])
            doc_len = max(int(row["doc_len"]), 1)

            idf = math.log(1.0 + (total_docs / df))
            tf_norm = tf / math.sqrt(doc_len)
            score = idf * tf_norm * (1.0 + 0.25 * title_tf)

            score_by_page[page_id] = score_by_page.get(page_id, 0.0) + score
            meta_by_page[page_id] = (str(row["url"]), str(row["title"] or ""))

        ranked = sorted(score_by_page.items(), key=lambda x: x[1], reverse=True)
        out: list[dict] = []
        for page_id, score in ranked[:limit]:
            url, title = meta_by_page[page_id]
            out.append({"page_id": page_id, "url": url, "title": title, "score": score})
        return out

