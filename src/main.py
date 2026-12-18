import argparse
import asyncio
import json
import subprocess
import sys
import webbrowser
from pathlib import Path

import reflow
from refresh import validate_books
from scraper import AUTH_MODES, scrape_kindle_highlights, validate_asin

SEND_URL = "https://www.amazon.com/sendtokindle"


def kindle_document(value: str) -> Path:
    path = Path(value).expanduser().absolute()
    if path.suffix.lower() not in {".pdf", ".epub"}:
        raise argparse.ArgumentTypeError("Choose a local PDF or EPUB")
    if not path.is_file():
        raise argparse.ArgumentTypeError("Document must be an existing file")
    try:
        with path.open("rb") as document:
            header = document.read(1024)
    except OSError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    if path.suffix.lower() == ".pdf":
        valid = b"%PDF-" in header
    else:
        valid = header.startswith(b"PK\x03\x04") and b"application/epub+zip" in header
    if not valid:
        raise argparse.ArgumentTypeError("Unexpected file header. Check the download.")
    return path


def prepare_kindle(path: Path, no_open: bool) -> None:
    """Guide a manual upload without submitting a document or accessing credentials."""
    print(f"Document: {path}")
    print(f"Send to Kindle for Web: {SEND_URL}")
    print("Check Recently sent files for duplicates. Drop the file onto the page,")
    print("enable Add to your library, review the title and author, then click Send.")
    print("Processing means Amazon accepted the upload. Verify arrival in your library.")
    if no_open:
        return
    if not webbrowser.open(SEND_URL):
        print("Open the link above in your signed-in browser.")
    if sys.platform == "darwin":
        subprocess.run(["/usr/bin/open", "-R", str(path)], check=False)


def argparse_asin(value: str) -> str:
    try:
        return validate_asin(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def export_counts(output_path: str) -> tuple[int, int]:
    """Return total export counts without conflating them with this run."""
    path = Path(output_path)
    if not path.exists():
        return 0, 0
    data = json.loads(path.read_text(encoding="utf-8"))
    books = data.get("books", [])
    return len(books), sum(len(book.get("highlights", [])) for book in books)


def read_export(path: Path) -> list[dict]:
    books = json.loads(path.expanduser().read_text(encoding="utf-8"))["books"]
    if not isinstance(books, list) or not all(isinstance(b["highlights"], list) for b in books):
        raise ValueError("Invalid book list")
    validate_books(books)
    for book in books:
        for item in book["highlights"]:
            if not isinstance(item["text"], str) or not isinstance(item.get("note") or "", str):
                raise ValueError("Invalid highlight text")
    return books


def search_export(books: list[dict], query: str, limit: int) -> dict:
    """Return only matching fields and source locations, without unrelated notes."""
    phrase = " ".join(query.casefold().split())
    results = []
    total = 0
    for book in books:
        for item in book["highlights"]:
            matches = {
                key: item[key]
                for key in ("text", "note")
                if phrase in " ".join((item.get(key) or "").casefold().split())
            }
            if not matches:
                continue
            total += 1
            if len(results) < limit:
                location = {
                    key: item[key] for key in ("page", "location") if item.get(key) is not None
                }
                results.append(
                    {"title": book["title"], "asin": book["asin"], **location, **matches}
                )
    return {"total": total, "results": results}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export Kindle highlights and prepare reflowable EPUBs",
        prog="kindle-highlights",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    scrape_parser = subparsers.add_parser("scrape", help="Scrape highlights from Kindle notebook")
    scrape_parser.add_argument(
        "--out",
        default="data/highlights.json",
        help="Output JSON file path (default: data/highlights.json)",
    )
    scrape_parser.add_argument("--asin", type=argparse_asin, help="Refresh one 10-character ASIN")
    browser_group = scrape_parser.add_mutually_exclusive_group()
    browser_group.add_argument(
        "--headless",
        action="store_true",
        help="Run without a visible browser (requires a saved session or credentials)",
    )
    browser_group.add_argument(
        "--headful",
        dest="headless",
        action="store_false",
        help="Run with a visible browser (default; supports interactive sign-in)",
    )
    refresh_group = scrape_parser.add_mutually_exclusive_group()
    refresh_group.add_argument(
        "--resume",
        action="store_true",
        help="Skip ASINs already in the output (fast recovery, but does not refresh changed books)",
    )
    refresh_group.add_argument(
        "--fresh",
        dest="resume",
        action="store_false",
        help="Refresh every current book (default)",
    )
    scrape_parser.add_argument(
        "--auth",
        choices=sorted(AUTH_MODES),
        default="auto",
        help="Authentication fallback after trying saved session state (default: auto)",
    )
    scrape_parser.set_defaults(headless=False, resume=False)

    prepare = subparsers.add_parser(
        "prepare-kindle", help="Open Send to Kindle for manual PDF or EPUB upload"
    )
    prepare.add_argument("document", type=kindle_document)
    prepare.add_argument("--no-open", action="store_true", help="Only print instructions")

    convert = subparsers.add_parser("reflow", help="Convert a text PDF to EPUB locally")
    reflow.add_arguments(convert)
    summary = subparsers.add_parser("summary", help="Check an export and print only JSON counts")
    summary.add_argument("export", type=Path)

    search = subparsers.add_parser("search", help="Find a phrase in local highlights and notes")
    search.add_argument("query", help="Literal phrase, case-insensitive")
    search.add_argument("--export", type=Path, default=Path("data/highlights.json"))
    search.add_argument("--limit", type=int, default=5, help="Max results to print (1-100)")
    args = parser.parse_args()

    if args.command == "reflow":
        reflow.run(convert, args)
        return

    if args.command in {"summary", "search"}:
        try:
            books = read_export(args.export)
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            parser.error("Unreadable or invalid Kindle highlights export")
        if args.command == "summary":
            print(
                json.dumps(
                    {"books": len(books), "highlights": sum(len(b["highlights"]) for b in books)}
                )
            )
        else:
            if not args.query.strip() or not 1 <= args.limit <= 100:
                search.error("Use a nonempty query and a limit between 1 and 100")
            print(json.dumps(search_export(books, args.query, args.limit), ensure_ascii=False))
        return

    if args.command == "prepare-kindle":
        prepare_kindle(args.document, args.no_open)
        return

    if args.command == "scrape":
        print("Starting Kindle highlights scraper...")
        print(f"Output file: {args.out}")
        if args.asin:
            print(f"Scraping specific book: {args.asin}")
        print(f"Browser mode: {'headless' if args.headless else 'visible'}")
        print(f"Authentication: {args.auth} (saved session is always tried first)")
        print(f"Refresh existing books: {'no (--resume)' if args.resume else 'yes'}")
        print()

        try:
            books = asyncio.run(
                scrape_kindle_highlights(
                    output_path=args.out,
                    asin=args.asin,
                    headless=args.headless,
                    resume=args.resume,
                    auth_mode=args.auth,
                )
            )

            total_books, total_highlights = export_counts(args.out)
            print()
            print("Scraping completed successfully!")
            print(f"Books processed this run: {len(books)}")
            print(f"Export totals: {total_books} books, {total_highlights} highlights")
            print(f"Output saved to: {args.out}")

        except Exception as e:  # pragma: no cover - CLI feedback path
            print(f"Error: {e}")
            raise SystemExit(1) from e

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
