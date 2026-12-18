"""Try the installed CLI on synthetic inputs without a browser or an account."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def cli(*args: str | Path) -> dict:
    result = subprocess.run(
        [sys.executable, "-m", "main", *args], stdout=subprocess.PIPE, text=True
    )
    if result.returncode:
        raise SystemExit(result.returncode)
    return json.loads(result.stdout)


def main() -> None:
    export = FIXTURES / "reading.json"
    counts = cli("summary", export)
    found = cli("search", "river", "--export", export)
    output = Path(tempfile.mkdtemp(prefix="kindle-demo-")) / "Field Notes at Dusk.epub"
    book = cli(
        "reflow",
        FIXTURES / "field-notes.pdf",
        "--title",
        "Field Notes at Dusk",
        "--author",
        "Example Writer",
        "--citations",
        "notes",
        "-o",
        output,
        "--json",
    )
    print(f"Sample notebook · {counts['books']} books · {counts['highlights']} highlights")
    for hit in found["results"]:
        where = f"page {hit['page']}" if "page" in hit else f"location {hit['location']}"
        kind = "note" if "note" in hit else "text"
        print(f"  {hit['title']}, {where} ({kind}) — {hit[kind]}")
    print(
        f"Converted {book['pages']} PDF pages · {book['figures']} figure · "
        f"{book['citation_groups_changed']} linked citation groups"
    )
    print(f"Open in an EPUB reader: {output}")


if __name__ == "__main__":
    main()
