import argparse
import time

from .crawler import CrawlerService
from .search_engine import SearchEngine
from .storage import connect, init_db
from .web_ui import run_web_ui


def run_cli(db_path: str, origin: str, max_depth: int, max_frontier: int) -> None:
    conn = connect(db_path)
    init_db(conn)

    crawler = CrawlerService(
        conn=conn,
        origin_url=origin,
        max_depth=max_depth,
        max_frontier=max_frontier,
    )
    search_engine = SearchEngine(conn)
    crawler.start()

    print("crawler started")
    print("commands: search <query> | status | wait <sec> | stop")

    try:
        while True:
            raw = input("> ").strip()
            if not raw:
                continue
            if raw == "stop":
                break
            if raw == "status":
                print(crawler.status())
                continue
            if raw.startswith("wait "):
                try:
                    sec = float(raw.split(" ", 1)[1])
                    time.sleep(sec)
                except ValueError:
                    print("invalid seconds")
                continue
            if raw.startswith("search "):
                query = raw.split(" ", 1)[1]
                results = search_engine.search(query, limit=10)
                if not results:
                    print("no results")
                    continue
                for i, item in enumerate(results, 1):
                    print(f"{i}. [{item['score']:.4f}] {item['title']} -> {item['url']}")
                continue
            print("unknown command")
    finally:
        crawler.stop()
        conn.close()
        print("crawler stopped")


def main() -> None:
    parser = argparse.ArgumentParser(description="Single-node crawler + search")
    parser.add_argument("--db", default="data/crawler.db", help="sqlite database path")
    parser.add_argument("--origin", default="", help="origin URL (required for CLI mode)")
    parser.add_argument("--depth", type=int, default=2, help="maximum crawl depth")
    parser.add_argument(
        "--ui",
        choices=("cli", "web"),
        default="cli",
        help="interface mode",
    )
    parser.add_argument("--host", default="127.0.0.1", help="web ui host")
    parser.add_argument("--port", type=int, default=8080, help="web ui port")
    parser.add_argument(
        "--max-frontier",
        type=int,
        default=5000,
        help="frontier size threshold for backpressure",
    )
    args = parser.parse_args()
    if args.ui == "cli":
        if not args.origin.strip():
            raise SystemExit("--origin is required when --ui cli")
        run_cli(args.db, args.origin, args.depth, args.max_frontier)
        return

    conn = connect(args.db)
    init_db(conn)
    try:
        if args.origin.strip():
            crawler = CrawlerService(
                conn=conn,
                origin_url=args.origin,
                max_depth=args.depth,
                max_frontier=args.max_frontier,
            )
            search_engine = SearchEngine(conn)
            crawler.start()
            run_web_ui(
                conn,
                crawler,
                search_engine,
                host=args.host,
                port=args.port,
                max_frontier=args.max_frontier,
            )
        else:
            run_web_ui(
                conn,
                None,
                None,
                host=args.host,
                port=args.port,
                max_frontier=args.max_frontier,
            )
    finally:
        conn.close()


if __name__ == "__main__":
    main()

