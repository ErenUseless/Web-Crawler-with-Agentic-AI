import sqlite3

from .indexer import Indexer


class SearchEngine:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.indexer = Indexer(conn)

    def search(self, query: str, limit: int = 10) -> list[dict]:
        return self.indexer.search(query, limit=limit)

