# Kindle Highlights

**Let your AI agent turn PDFs into Kindle books and find that one line you highlighted years ago.**

[Try the demo](#try-it-without-an-amazon-account) · [Read a paper](#read-a-paper-on-kindle) · [Find a passage](#find-a-passage) · [Agent skill](.agents/skills/kindle-highlights/SKILL.md)

## Ask your agent

Open this repo in your coding agent. If it doesn’t discover `$kindle-highlights`, point it to [SKILL.md](.agents/skills/kindle-highlights/SKILL.md). Try either prompt.

> Make this paper readable on my Kindle. Move the author–year citations into tappable notes, keep the bibliography, and check the figures.

> Which book did I highlight “the river” in? Search my local export and show me the passage and page number.

You can also run every step from the terminal. Conversion and search work locally. Your agent sees the matches it requests, so use `summary` when you only need counts.

## Try it without an Amazon account

With [uv](https://docs.astral.sh/uv/) and Python 3.13 or newer, run

```bash
git clone https://github.com/Shane-Neeley/kindle-highlights.git
cd kindle-highlights
uv run --locked --extra reflow python scripts/demo.py
```

The demo finds “river” in a highlight from *Field Notes at Dusk* and a note from *The Morning Walk*. Then it converts a [two-page PDF](tests/fixtures/field-notes.pdf) and prints the path to the EPUB.

**Try the result.** Open the EPUB in a reader, bump up the font size, and follow a numbered citation in *The walk home*. Tap the note number to jump back. The demo uses fictional data and needs no browser or sign-in.

## Read a paper on Kindle

Start with a **single-column English PDF with selectable text**. This command creates `paper.epub` beside the original. You can change the type size on Kindle and swipe to turn pages without zooming.

```bash
uv run --locked --extra reflow kindle-highlights reflow "paper.pdf" --citations notes
```

With `--citations notes`, a long interruption like “(Lake & Bell, 1985; Reed, 2017)” becomes one linked number. The full citation is a tap away. Leave off the flag to keep citations inline.

<details>
<summary><strong>Customize the reading copy</strong> · citations, page ranges, title and author</summary>

| Goal | Option |
| --- | --- |
| Set the library title and author | `--title "Paper (Reading Edition)" --author "A. Writer"` |
| Compare editions | `-o "another.epub"` chooses a new file. Existing files are never overwritten. |
| Hide recognized citation groups | `--citations hide` removes them from the reading copy. |
| Omit the bibliography | `--omit-references` skips from the first standalone References or Bibliography heading to the next detected major heading or the end. |
| Test a few pages | `--first-page 2 --last-page 5` includes both endpoints. |
| Skip front matter | `--start-at "Abstract"` begins at that exact line on the first selected page. Use `--source "DOI and license"` to retain attribution. |
| Preserve headers and footers | `--keep-margins` keeps recurring text and page numbers. |
| Get the output path and counts | `--json` prints a machine-readable result. |

</details>

<details>
<summary><strong>Check the conversion</strong> · layout, figures and citation limits</summary>

The converter checks ZIP and XML integrity and includes large raster figures. It leaves body type and spacing to the reader, following [Amazon’s reflowable text guidance](https://kdp.amazon.com/en_US/help/topic/GH4DRT75GWWAGBTU).

Compare the reading copy with the PDF at page breaks, figures, captions and appendices. Scans need OCR. Multiple columns, tables, equations, vector drawings and inline emphasis can be lost or misordered.

Citation detection is approximate. Years in phrases like “Smith (2020)”, bracketed numbers and explanatory asides generally stay in place. Check names and dates if you hide citations. Keep the original for quotations and verification.

</details>

<details>
<summary><strong>Send the EPUB to Kindle</strong> · review, upload and sync</summary>

```bash
uv run --locked kindle-highlights prepare-kindle "paper.epub"
```

This checks the file header, opens [Send to Kindle](https://www.amazon.com/sendtokindle) and selects the file in Finder on macOS. Use `--no-open` for instructions only. The CLI never uploads files.

1. Check **Recently sent files** for duplicates, then drop the EPUB onto the page.
2. Expand the row to edit the title and author. Enable **Add to your library** and click **Send**.
3. Wait for **In library**, then sync your Kindle. Open the new edition and use **Aa** to change text size.

</details>

## Find a passage

Remember a few words? Try them against the [sample notebook](tests/fixtures/reading.json).

```bash
uv run --locked kindle-highlights search "river" --export tests/fixtures/reading.json
```

Each match includes the book title, ASIN and available page or location. Search ignores case and extra whitespace. It returns the total count and up to five matches as JSON. Use `--limit 10` for more. Notes appear only when they match.

<details>
<summary><strong>Search your own books</strong> · first export and sign-in</summary>

For your first export, install Chromium and sign in yourself in the browser window. The scraper reads [Amazon Kindle Notebook](https://read.amazon.com/notebook) and saves highlights, colors, notes and available locations.

```bash
uv run --locked playwright install chromium
uv run --locked kindle-highlights scrape --auth interactive --out data/highlights.json
uv run --locked kindle-highlights summary data/highlights.json
uv run --locked kindle-highlights search "a phrase you remember"
```

Search defaults to `data/highlights.json`. Point `--export` at another file if needed. Keep your export, search results and saved session in `playwright/.auth/user.json` private.

</details>

<details>
<summary><strong>Refresh or resume an export</strong> · saved sessions and single books</summary>

The scraper saves progress after each book. For a refresh, write to a new file and compare coverage with your previous export before replacing it.

```bash
uv run --locked kindle-highlights scrape --headless --auth session --out data/candidate.json
uv run --locked kindle-highlights summary data/candidate.json
```

- **Refresh** revisits every current book by default. Use `--asin B00X57B4JG` for a single book.
- **Resume** an interrupted export with `--resume` and the same `--out` path. This skips books already saved, including any recent edits to them.
- **Troubleshoot sign-in** with the [authentication guide](docs/AUTHENTICATION.md). It covers browser setup, passkeys, 2FA and optional credential settings. Amazon may reject automated browsers.

</details>

<details>
<summary><strong>Missing highlights?</strong> · export limits and personal documents</summary>

Check whether the passage appears in [Kindle Notebook](https://read.amazon.com/notebook). Amazon can limit exports or change the page layout. Counts alone cannot establish completeness.

Personal documents sent to Kindle may be absent from the web notebook. Keep a private copy of the device’s `My Clippings.txt` or export the notebook from the Kindle app. This tool doesn’t import those files.

</details>

## For developers

<details>
<summary><strong>Local API and Docker</strong></summary>

```bash
uv run --locked uvicorn app:app --host 127.0.0.1 --port 8000 --app-dir src
```

| Endpoint | Result |
| --- | --- |
| `GET /health` | Service status and export path |
| `GET /books` | Cached export |
| `GET /highlights` | Highlights with book metadata |
| `POST /scrape` | Launch a browser and update the export. Set `fresh` to `false` to resume. |

`HIGHLIGHTS_PATH` defaults to `data/highlights.json`. Read endpoints expose private data. Keep the API on loopback. To enable scraping, set `KINDLE_SCRAPE_API_TOKEN` and send `Authorization: Bearer <token>`. Read [SECURITY.md](SECURITY.md) before deployment.

For Docker, configure a private `.env` file and run

```bash
docker build -t kindle-highlights .
docker run --rm -p 127.0.0.1:8000:8000 --env-file .env \
  -v "$PWD/data:/app/data" -v "$PWD/playwright:/app/playwright" kindle-highlights
```

The mounts persist exports and browser sessions on the host.

</details>

<details>
<summary><strong>Tests, packaging and contributions</strong></summary>

```bash
uv run --locked --extra reflow pytest -q
node --test tests/publish-highlights.test.cjs
uv run --locked ruff check
ty check src tests
uv build --wheel
```

The [automated checks](https://github.com/Shane-Neeley/kindle-highlights/actions/workflows/checks.yml) run offline tests and the demo from a clean wheel installation. See [AGENTS.md](AGENTS.md) for contribution guidelines. Use fictional fixtures and keep personal files out of commits.

The [maintainer’s weekly workflow](docs/WEEKLY.md) describes a separate signed-in Chrome capture and site-specific publishing setup. Local use needs neither.

</details>

[MIT license](LICENSE)
