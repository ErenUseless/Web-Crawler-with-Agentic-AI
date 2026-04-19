import sqlite3
import threading
import time

from .fetcher import FetchConfig, fetch_url
from .indexer import Indexer
from .parser import normalize_url, parse_html
from .queue_manager import QueueManager


class CrawlerService:
    def __init__(
        self,
        conn: sqlite3.Connection,
        origin_url: str,
        max_depth: int,
        max_frontier: int = 5000,
    ) -> None:
        self.conn = conn
        self.origin_url = normalize_url(origin_url, origin_url) or origin_url
        self.queue = QueueManager(conn, max_depth=max_depth, max_frontier=max_frontier)
        self.indexer = Indexer(conn)
        self.fetch_config = FetchConfig()
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        self.queue.enqueue_seed(self.origin_url)
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=3)

    def _run_loop(self) -> None:
        while not self.stop_event.is_set():
            item = self.queue.dequeue()
            if not item:
                time.sleep(0.2)
                continue
            url, depth = item
            self._process_url(url, depth)

    def _process_url(self, url: str, depth: int) -> None:
        result = fetch_url(url, self.fetch_config)
        if result.error:
            self.indexer.upsert_page(
                url=url,
                depth=depth,
                status="FAILED",
                title="",
                content="",
                error=result.error,
            )
            self.queue.mark_failed(url, retryable=result.retryable_error)
            return

        parsed = parse_html(result.final_url, result.body)
        page_id = self.indexer.upsert_page(
            url=result.final_url,
            depth=depth,
            status="FETCHED",
            title=parsed.title,
            content=parsed.text,
        )
        self.queue.mark_fetched(url)

        if not self.queue.should_apply_backpressure():
            for link in parsed.links:
                self.indexer.add_link(result.final_url, link)
                self.queue.enqueue(link, depth=depth + 1)

        self.indexer.index_page(page_id=page_id, title=parsed.title, content=parsed.text)
        self.queue.mark_indexed(url)

    def status(self) -> dict[str, int]:
        return self.queue.stats()

