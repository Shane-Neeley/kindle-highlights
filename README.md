# Kindle Highlights

[![Checks](https://github.com/Shane-Neeley/kindle-highlights/actions/workflows/checks.yml/badge.svg)](https://github.com/Shane-Neeley/kindle-highlights/actions/workflows/checks.yml)

**Find the passage you remember. Read the paper you keep putting off.**

- [Search your highlights](#find-a-passage) and notes from a local JSON export, with the book and page or location attached.
- [Turn a PDF into a Kindle book](#read-a-paper-on-kindle) with adjustable type, a linked contents page and optional citation notes.
- [Use a coding agent](#use-a-coding-agent) to run either workflow from this checkout. The CLI works on its own too.

![The same fictional page at the same width. The PDF fits the whole page while the EPUB wraps larger text and keeps the chart inline.](docs/reflow-preview.png)

*Browser preview of the [sample PDF](tests/fixtures/field-notes.pdf) and its EPUB at a larger text size. The sample uses fictional data.*

## Try both without an Amazon account

With [uv](https://docs.astral.sh/uv/) and Python 3.13 or newer, run

```bash
git clone https://github.com/Shane-Neeley/kindle-highlights.git
cd kindle-highlights
uv run --locked --extra reflow python scripts/demo.py
```

The demo searches a [sample notebook](tests/fixtures/reading.json) for “river” and prints the path to a temporary EPUB. Open it in an EPUB reader. Try increasing the font size, then follow a numbered citation on the second section and tap the note number to return. The demo needs no browser installation, login or upload. The first run downloads dependencies.

## Find a passage

Already have an export? Run these commands against it. The first prints counts only. The second prints matching text or notes, so keep its output private.

```bash
uv run --locked kindle-highlights summary tests/fixtures/reading.json
uv run --locked kindle-highlights search "river" --export tests/fixtures/reading.json
```

Search matches literal phrases across books, ignoring case and differences in whitespace. JSON results contain the total match count and up to five matching highlights, each with its book, ASIN and available page or location. A private note appears only when the note matches. Use `--limit 10` for more. Omit `--export` to search `data/highlights.json`.

### Export your own highlights

Install Chromium for this step. Complete sign-in yourself in the visible browser.

```bash
uv run --locked playwright install chromium
uv run --locked kindle-highlights scrape --auth interactive --out data/highlights.json
uv run --locked kindle-highlights summary data/highlights.json
```

The scraper reads [Amazon Kindle Notebook](https://read.amazon.com/notebook). It saves colors, notes and available page or location data. The browser session is stored in `playwright/.auth/user.json`. Keep both files private. See [authentication](docs/AUTHENTICATION.md) for session reuse and Linux dependencies. Amazon can reject automated browsers, change markup or limit exports. A local count alone cannot prove every annotation was available.

If you already have a good export, use a new output file for a refresh and compare counts before replacing it. Personal documents sent to Kindle may be missing from the web notebook. Keep any device clippings or app exports separately. This tool does not import those files.

## Read a paper on Kindle

A zoomed PDF can pan sideways when you swipe. A reflowable EPUB lets the reader set the type size and turn pages normally. Start with a **single-column English PDF with selectable text**.

```bash
uv run --locked --extra reflow kindle-highlights reflow "paper.pdf" \
  --title "Paper (Reading Edition)" --author "A. Writer" --citations notes
```

Open `paper.epub` next to the original. The converter checks the ZIP and XML before writing and refuses to overwrite an existing file. Use `-o "another.epub"` to compare editions. The original PDF stays intact.

| Goal | Option |
| --- | --- |
| Keep the original inline citations | Default, or `--citations keep` |
| Read without long interruptions | `--citations notes` moves recognized groups such as “(Reed, 2017; Lake & Bell, 1985)” to linked endnotes with return links |
| Hide those groups from the reading copy | `--citations hide` |
| Skip the bibliography separately | `--omit-references` drops the first standalone References or Bibliography section until the next detected major heading or the end |
| Test a short extract | `--first-page 2 --last-page 5` uses inclusive PDF page numbers |
| Skip front matter | `--start-at "Abstract"` starts at that exact line on the first selected page. Preserve attribution with `--source "DOI and license"` |
| Keep repeated headers and footers | `--keep-margins` |
| Get the path and conversion counts as JSON | `--json` |

**Review the copy before sending.** Citation matching is heuristic. Bare years such as “Smith (2020)”, bracketed numbers and mixed explanatory asides generally stay in place. Check dates and names, especially with `hide`. Check for appendices after the references. Section boundaries, paragraphs and running margins are inferred. Scans need OCR. Columns, math, tables, vector drawings and inline emphasis may be lost or misordered. Use the source for quotations and verification.

The converter includes large raster figures and leaves body type and spacing to the reader, following [Amazon’s reflowable text guidance](https://kdp.amazon.com/en_US/help/topic/GH4DRT75GWWAGBTU). Check the contents, page joins, figures and captions at two font sizes.

### Send the reviewed edition

```bash
uv run --locked kindle-highlights prepare-kindle "paper.epub"
```

This checks the file header, opens [Send to Kindle](https://www.amazon.com/sendtokindle) and selects the file in Finder on macOS. Use `--no-open` for instructions only. The CLI never uploads a document.

1. Check **Recently sent files** for duplicates. Drop the EPUB onto the page.
2. Expand the row to edit title and author. Enable **Add to your library** and click **Send**.
3. Wait for **In library**, then sync the Kindle. Open the new edition and use **Aa** to change text size.

## Use a coding agent

Open this repo in a client that discovers [the Kindle Highlights skill](.agents/skills/kindle-highlights/SKILL.md), or point your agent to that file. Try these prompts.

> Use $kindle-highlights to turn my paper.pdf into a reflowable EPUB with linked citation notes. Check the figures and give me the local file.

> Use $kindle-highlights to search the sample notebook for “river”. Show the book and page or location for each match.

> Check the counts in my local highlights export. Don’t print the passages or sign into Amazon.

Conversion and local search need no account access. Searching private files exposes matched content to the calling agent. Use `summary` for counts alone. Live scraping needs an authenticated session. The [maintainer’s weekly workflow](docs/WEEKLY.md) uses a separate signed-in Chrome capture and site-specific publishing setup. Neither is required for local use.

## More export options


**Scrape all books:**

```bash
uv run kindle-highlights scrape
```

Every current book is refreshed by default so edited or deleted annotations
are reflected in the export.

**Scrape specific book:**

```bash
uv run kindle-highlights scrape --asin B00X57B4JG
```

**Custom output location:**

```bash
uv run kindle-highlights scrape --out data/candidate.json
```

**Resume an interrupted initial export:**

```bash
uv run kindle-highlights scrape --resume
```

`--resume` skips ASINs already in the output. It is fast, but does not detect
changed highlights in those books.

**Unattended run using a saved session or optional credentials:**

```bash
uv run kindle-highlights scrape --headless
```

### Service API

Run the FastAPI service locally (reload for development):

```bash
uv run uvicorn app:app --host 127.0.0.1 --port 8000 --app-dir src --reload
```

Endpoints:

- `GET /health` — service heartbeat + output path
- `GET /books` — cached export payload
- `GET /highlights` — flattened highlight list with book metadata
- `POST /scrape` — trigger a full refresh; set `fresh` to `false` only to resume
  an interrupted export

`HIGHLIGHTS_PATH` (optional) overrides where the API reads/writes the export file (default `data/highlights.json`).

`POST /scrape` is disabled unless `KINDLE_SCRAPE_API_TOKEN` is configured.
Send it as `Authorization: Bearer <token>`. This endpoint launches a browser
and modifies local data, so never expose it anonymously. The read endpoints
can also reveal personal notes; keep the service on loopback or protect it at
your reverse proxy.

### Docker

Build and run the service in a container:

```bash
docker build -t kindle-highlights .
docker run --rm -p 127.0.0.1:8000:8000 --env-file .env \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/playwright:/app/playwright \
  kindle-highlights
```

Mounting `data/` persists exports, and mounting `playwright/` keeps the cached Amazon auth state (`.auth/user.json`) between runs. Set `KINDLE_SCRAPE_API_TOKEN` in `.env` before using `POST /scrape`.

## Output Format

```json
{
  "run": {
    "timestamp": "2025-11-22T12:34:56Z"
  },
  "books": [
    {
      "asin": "B00X57B4JG",
      "title": "Why Greatness Cannot Be Planned",
      "author": "Kenneth O. Stanley; Joel Lehman",
      "cover_url": "https://...",
      "highlights": [
        {
          "id": "highlight-abc123",
          "color": "yellow",
          "text": "The highlight text...",
          "page": 42,
          "location": 283,
          "note": "Optional note..."
        }
      ]
    }
  ]
}
```

## How It Works

1. **Authenticate** - Reuses local session state or opens an interactive Playwright browser
2. **Discover** - Scrolls through library to find all annotated books
3. **Extract** - For each book, loads and scrolls annotations to get all highlights
4. **Parse** - BeautifulSoup extracts structured data from HTML
5. **Save** - Progressively saves each book to JSON (enables resume)

## Refresh and Resume

By default, scraping refreshes the full current library. This is necessary
because Kindle highlights can change after the first export.

```bash
# Interrupted during a large initial export? Skip completed ASINs
uv run kindle-highlights scrape --resume

# Explicit spelling for the default full refresh
uv run kindle-highlights scrape --fresh
```

Progress is saved after every book using atomic file replacement, so a crash
cannot leave a partially written JSON document.

## Testing

```bash
# Run test suite
uv run --locked --extra reflow pytest tests/ -v
node --test tests/publish-highlights.test.cjs

# Run specific tests
uv run pytest tests/test_parser.py -v
```

## Quality Checks

```bash
# Format with Ruff
uv run ruff format

# Lint (pycodestyle/pyflakes/async rules/etc.)
uv run ruff check src tests

# Static analysis (Ty)
ty check src tests

# Packaging smoke test
uv build
```

Install `pre-commit` once (`uv tool install pre-commit`) and Ty’s CLI (`uv tool install ty`), then enable the hooks:

```bash
pre-commit install
pre-commit run --all-files
```

Ty is currently in early access; see https://docs.astral.sh/ty/ for the latest usage notes.
This repository is public. Please keep personal work artifacts (notes, scratch output, etc.) inside `docs/scratchpad/` so they stay out of version control; the directory is gitignored for that purpose.

## Troubleshooting

| Issue                                                       | Solution                                                                                         |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| **Saved login fails**                                       | Run the default visible mode and sign in again; delete `playwright/.auth/user.json` only if needed |
| **2FA/passkey required**                                    | Complete it in the visible browser; the resulting session is saved locally                       |
| **Headless login fails**                                    | Refresh the session interactively first, or configure optional `.env` credentials                 |
| **Missing highlights**                                      | Some books have Amazon export limits (scraper will warn)                                         |
| **Browser executable missing (Playwright install message)** | Run `uv run playwright install --with-deps chromium` to download Chromium, then retry the scrape |
| **General browser issues**                                  | Reinstall: `uv run playwright install --with-deps chromium`                                      |

## Project Structure

```
src/
├── reflow.py    # PDF text and figures to EPUB 3
├── kindle_citations.py  # Optional linked citation notes
├── refresh.py   # Inventory validation and incremental merge
├── parser.py    # HTML parsing with BeautifulSoup
├── scraper.py   # Browser automation with Playwright
├── main.py      # CLI interface (argparse)
└── app.py       # FastAPI app for HTTP access
tests/
├── test_parser.py  # Unit tests
└── test_api.py     # FastAPI route tests
Dockerfile          # Containerized service runner
```

## Configuration

### Environment Variables

- `AMAZON_EMAIL` (optional) - Email for unattended credential authentication
- `AMAZON_PASSWORD` (optional) - Password for unattended credential authentication
- `AMAZON_TOTP_SECRET` (optional) - Base32 TOTP secret for unattended 2FA
- `HIGHLIGHTS_PATH` (optional) - Override where the API reads/writes the export JSON
- `KINDLE_SCRAPE_API_TOKEN` (required for `POST /scrape`) - Long random bearer token

### Choosing an authentication method

Interactive sign-in is the default and supports Amazon’s current
authentication UI without storing account credentials. Use credential/TOTP
automation only when a human cannot refresh the saved session. See
[docs/AUTHENTICATION.md](docs/AUTHENTICATION.md).

## Limitations

- **Export limits** - Amazon may restrict highlights for some books
- **Session cookies** - Stored locally in `playwright/.auth/user.json` (gitignored, mode `0600`)
- **Rate limiting** - Uses 2-second delays to be respectful to Amazon's servers

## License

See LICENSE file for details.

## Contributing

- Read `AGENTS.md` for repository-wide coding standards, commit expectations, and security reminders before opening a PR.
- Run `uv run --locked --extra reflow pytest -v`, `uv run ruff check`, and `ty check src tests` plus at least one dry scrape (`uv run kindle-highlights scrape --headful` when debugging selectors) to validate DOM changes.
- Sanitize or delete `data/highlights.json` when sharing logs; never include `.env` or Playwright auth files in commits.
- Read [SECURITY.md](SECURITY.md) before deploying the service API.
- Keep the `pre-commit` hooks enabled so Ruff and Ty run automatically before each commit.

## Acknowledgments

Built with [Playwright](https://playwright.dev/) and [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/).
