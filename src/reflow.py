"""Build a private, reflowable EPUB from a single-column, text-based PDF."""

import argparse
import json
import os
import re
import uuid
from collections import Counter
from datetime import UTC, datetime
from html import escape
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from kindle_citations import render_paragraph

if TYPE_CHECKING:
    from pdfplumber.pdf import PDF

type Row = tuple[float, float, float, float, str, bool]
type Block = tuple[str, str]


def clean(text: str) -> str:
    """PDF font mappings sometimes emit control codes forbidden by XML 1.0."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", text).strip()


def margin_key(text: str) -> str:
    return re.sub(r"\b(?:page )?\d+(?: of \d+)?$", "#", text.strip(), flags=re.I)


def extract(
    pdf: "PDF", first_page: int, last_page: int | None = None, *, keep_margins: bool = False
) -> tuple[list[list[Row]], dict[str, bytes]]:
    """Collect lines and inline figures, excluding recurring running matter."""
    pages: list[list[Row]] = []
    margins = Counter()
    images = {}
    for page in pdf.pages[first_page - 1 : last_page]:
        rows: list[Row] = []
        edges = set()
        mid = page.bbox[0] + page.width / 2
        split_lines = 0
        body_lines = 0
        for line in page.extract_text_lines():
            text = clean(line["text"])
            if not text:
                continue
            size = Counter(round(c["size"], 1) for c in line["chars"]).most_common(1)[0][0]
            edge = line["top"] < page.height * 0.08 or line["bottom"] > page.height * 0.94
            if edge:
                edges.add(margin_key(text))
            elif line["x0"] < mid < line["x1"]:
                body_lines += 1
                if all(
                    c["x1"] <= mid - 6 or c["x0"] >= mid + 6
                    for c in line["chars"]
                    if c["text"].strip()
                ):
                    split_lines += 1
            rows.append((line["top"], line["x0"], line["x1"], size, text, edge))
        if split_lines >= 4 and split_lines >= body_lines * 0.6:
            raise ValueError(
                f"Page {page.page_number} appears to have columns or a table. Use a single-column source."
            )
        if not rows and (page.images or page.curves):
            raise ValueError(f"Page {page.page_number} has no text. Check for scans or run OCR.")
        margins.update(edges)
        for img in page.images:
            if img["width"] < page.width * 0.25 or img["height"] < 40:
                continue
            name = f"figure{len(images) + 1}.png"
            bbox = tuple(img[k] for k in ("x0", "top", "x1", "bottom"))
            png = BytesIO()
            page.crop(bbox, strict=False).to_image(resolution=180).original.save(png, format="PNG")
            images[name] = png.getvalue()
            rows.append((img["top"], img["x0"], img["x1"], 0, name, False))
        pages.append(sorted(rows))
        page.close()
    for number, rows in enumerate(pages, first_page):
        if keep_margins:
            continue
        rows[:] = [
            row
            for row in rows
            if not (
                row[-1]
                and (
                    margins[margin_key(row[4])] >= max(2, len(pages) / 2)
                    or re.fullmatch(r"\d+(?: (?:of|/) \d+)?", row[4])
                )
            )
        ]
        if rows and not any(row[3] for row in rows):
            raise ValueError(
                f"Page {number} has only images after removing margins. Check for scans or run OCR."
            )
    return pages, images


def paragraphs(pages: list[list[Row]]) -> list[Block]:
    lines = [row for page in pages for row in page if row[3]]
    if not lines:
        raise ValueError("No body text found. Check the first page and text layer.")
    left = Counter(round(row[1]) for row in lines).most_common(1)[0][0]
    right = sorted(row[2] for row in lines)[int(len(lines) * 0.9)]
    body = Counter(row[3] for row in lines).most_common(1)[0][0]
    blocks: list[Block] = []
    references = False
    previous_end = 0
    previous_x = left
    for page in pages:
        previous_y = None
        for y, x, end, size, text, _ in page:
            if not size:
                blocks.append(("img", text))
                continue
            if text.lower() in {"references", "bibliography"}:
                references = True
            heading = text.lower() in {"abstract", "references", "bibliography"} or (
                size > body * 1.12 and len(text) < 140
            )
            sub = end < right - body and re.match(r"^\d+\.\d+(?:\.\d+)*\.?\s+[A-Z]", text)
            gap = previous_y is not None and y - previous_y > size * 1.75
            quote_line = abs(x - previous_x) < 2 and x > left + body and previous_end < right - body
            start = (
                not blocks
                or blocks[-1][0] != "p"
                or gap
                or previous_end < right - body * 1.6 - (x - left if quote_line else 0)
                or (
                    x > left + body
                    and not quote_line
                    and not re.match(r"^(•|[0-9]+\))", blocks[-1][1])
                )
                or re.match(r"^[0-9]+\) ", text)
                or text.startswith(("•", "Figure ", "Keywords:"))
                or (references and re.match(r"^[A-Z][^,]{1,40}, .{0,12}[A-Z]\.", text))
            )
            if start and not gap and blocks and blocks[-1][0] == "p":
                # A short line can break in the middle of a long parenthetical.
                previous = blocks[-1][1]
                if previous.count("(") > previous.count(")") and ")" in text.split("(")[0]:
                    start = False
            if heading and blocks and blocks[-1][0] == "h2" and not gap and previous_y is not None:
                blocks[-1] = ("h2", blocks[-1][1] + " " + text)
            elif heading or sub:
                blocks.append(("h3" if sub else "h2", text))
            elif start:
                blocks.append(("p", text))
            else:
                prev = blocks[-1][1]
                space = "" if prev.endswith(("-", "\u00ad", "/")) else " "
                blocks[-1] = ("p", prev.removesuffix("\u00ad") + space + text)
            previous_y, previous_end, previous_x = y, end, x
    return blocks


def is_bibliography(block: Block) -> bool:
    tag, value = block
    return tag == "h2" and value.casefold() in {"references", "bibliography"}


def omit_bibliography(blocks: list[Block]) -> list[Block]:
    start = next((i for i, block in enumerate(blocks) if is_bibliography(block)), None)
    if start is None or not start:
        raise ValueError("No standalone References or Bibliography heading after body text")
    end = next((i for i in range(start + 1, len(blocks)) if blocks[i][0] == "h2"), len(blocks))
    return blocks[:start] + blocks[end:]


def write_epub(
    path: Path,
    title: str,
    author: str,
    source: str,
    blocks: list[Block],
    images: dict[str, bytes],
    *,
    citation_mode: str = "keep",
    omitted: bool = False,
) -> int:
    uid = uuid.uuid4().urn
    timestamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    title, author, source = (escape(clean(s)) for s in (title, author, source))
    if not title:
        raise ValueError("Please supply a nonempty title")
    creator = f"<dc:creator>{author}</dc:creator>" if author else ""
    body = [f'<h1 id="start">{title}</h1>']
    body.extend(f"<p>{line}</p>" for line in (author, source) if line)
    toc = [f'<li><a href="book.xhtml#start">{title}</a></li>']
    citations: list[str] = []
    in_references = False
    if omitted:
        body.append("<p>Bibliography omitted from this reading copy.</p>")
    if citation_mode == "hide":
        body.append("<p>Some author–year citations are hidden in this reading copy.</p>")
    for index, (tag, value) in enumerate(blocks):
        if tag == "h2":
            in_references = is_bibliography((tag, value))
        if tag == "p":
            text = render_paragraph(value, "keep" if in_references else citation_mode, citations)
            if text:
                body.append(f"<p>{text}</p>")
            continue
        value = escape(value)
        if tag == "img":
            body.append(f'<img src="{value}" alt="Figure {value[6:-4]}"/>')
        elif tag in {"h2", "h3"}:
            body.append(f'<{tag} id="s{index}">{value}</{tag}>')
            toc.append(f'<li><a href="book.xhtml#s{index}">{value}</a></li>')
    if citations and citation_mode == "notes":
        toc.append('<li><a href="book.xhtml#citations">Citation notes</a></li>')
        body.append('<section epub:type="endnotes"><h2 id="citations">Citation notes</h2>')
        for n, citation in enumerate(citations, 1):
            body.append(
                f'<aside epub:type="endnote" id="note{n}"><p><a href="#ref{n}">{n}</a> {escape(citation)}</p></aside>'
            )
        body.append("</section>")
    css = """h1 { font-size:1.35em } h2 { font-size:1.2em } h3 { font-size:1.1em } h1,h2,h3 { text-align:left; page-break-after:avoid }
    h2 { page-break-before:always }
    p { margin:0 0 .65em; overflow-wrap:anywhere }
    img { width:100%; height:auto }
    li { margin-bottom:.5em }"""

    def xhtml(content: str) -> str:
        return f"""<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en"
        xmlns:epub="http://www.idpf.org/2007/ops"><head><title>{title}</title>
        <style type="text/css">{css}</style></head><body>{content}</body></html>"""

    manifest = "".join(
        f'<item id="i{i}" href="{name}" media-type="image/png"/>' for i, name in enumerate(images)
    )
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as book:
        book.writestr("mimetype", "application/epub+zip", ZIP_STORED)
        book.writestr(
            "META-INF/container.xml",
            """<container version="1.0"
        xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>
        <rootfile full-path="content.opf" media-type="application/oebps-package+xml"/>
        </rootfiles></container>""",
        )
        book.writestr(
            "content.opf",
            f"""<package xmlns="http://www.idpf.org/2007/opf"
        version="3.0" unique-identifier="uid">
        <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
        <dc:identifier id="uid">{uid}</dc:identifier><dc:title>{title}</dc:title>
        {creator}<dc:language>en</dc:language>
        <meta property="dcterms:modified">{timestamp}</meta></metadata>
        <manifest><item id="nav" properties="nav" href="nav.xhtml" media-type="application/xhtml+xml"/>
        <item id="book" href="book.xhtml" media-type="application/xhtml+xml"/>{manifest}</manifest>
        <spine><itemref idref="book"/><itemref idref="nav"/></spine></package>""",
        )
        book.writestr("book.xhtml", xhtml("\n".join(body)))
        book.writestr(
            "nav.xhtml",
            xhtml('<nav epub:type="toc"><h1>Contents</h1><ol>' + "".join(toc) + "</ol></nav>"),
        )
        for name, image in images.items():
            book.writestr(name, image, ZIP_STORED)

    # Check generated XML and ZIP integrity before claiming the destination.
    with ZipFile(buffer) as archive:
        if archive.testzip():
            raise ValueError("Failed EPUB integrity check")
        for name in archive.namelist():
            if name.endswith((".xml", ".opf", ".xhtml")):
                ElementTree.fromstring(archive.read(name))
    with open(path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as handle:
        handle.write(buffer.getbuffer())
    return len(citations)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("pdf", type=Path)
    parser.add_argument("-o", "--output", type=Path, help="New EPUB path (default: next to PDF)")
    parser.add_argument("--title", help="Book title (default: PDF filename without extension)")
    parser.add_argument("--author", default="", help="Book author")
    parser.add_argument(
        "--citations",
        choices=("keep", "notes", "hide"),
        default="keep",
        help="Keep author–year groups inline, move to linked notes, or hide",
    )
    parser.add_argument(
        "--omit-references",
        action="store_true",
        help="Omit the References or Bibliography section through the next major heading",
    )
    parser.add_argument("--source", default="", help="Visible attribution, DOI or license")
    parser.add_argument(
        "--first-page", type=int, default=1, help="First PDF page to include (1-based)"
    )
    parser.add_argument("--last-page", type=int, help="Last PDF page to include (inclusive)")
    parser.add_argument("--start-at", help="Begin at this exact line on the first selected page")
    parser.add_argument(
        "--keep-margins",
        action="store_true",
        help="Keep recurring headers, footers and page numbers",
    )
    parser.add_argument(
        "--json", action="store_true", help="Print the output path and counts as JSON"
    )


def run(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    try:
        import pdfplumber
        from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException
    except ImportError:
        parser.error(
            "PDF support requires the reflow extra. Run uv run --extra reflow kindle-highlights reflow ..."
        )

    pdf_path = args.pdf.expanduser()
    output = args.output.expanduser() if args.output else pdf_path.with_suffix(".epub")
    if pdf_path.suffix.lower() != ".pdf" or not pdf_path.is_file():
        parser.error("Choose an existing local PDF")
    if output.suffix.lower() != ".epub" or not output.parent.is_dir():
        parser.error("Choose an .epub output in an existing directory")
    if output.exists():
        parser.error(f"Refusing to overwrite {output}")
    try:
        with pdfplumber.open(pdf_path) as pdf:
            last = len(pdf.pages) if args.last_page is None else args.last_page
            if not 1 <= args.first_page <= last <= len(pdf.pages):
                parser.error(f"Choose an inclusive page range within 1–{len(pdf.pages)}")
            pages, images = extract(pdf, args.first_page, last, keep_margins=args.keep_margins)
        if args.start_at:
            first = next(
                (i for i, row in enumerate(pages[0]) if row[3] and row[4] == args.start_at), None
            )
            if first is None:
                parser.error("Start line missing on the selected first page")
            pages[0] = pages[0][first:]
        blocks = paragraphs(pages)
        if args.omit_references:
            blocks = omit_bibliography(blocks)
        images = {value: images[value] for tag, value in blocks if tag == "img"}
        count = write_epub(
            output,
            args.title or pdf_path.stem,
            args.author,
            args.source,
            blocks,
            images,
            citation_mode=args.citations,
            omitted=args.omit_references,
        )
    except (MalformedPDFException, PdfminerException):
        parser.error("Could not read the PDF. Check for encryption or a damaged download.")
    except (OSError, ValueError, ElementTree.ParseError) as exc:
        parser.error(str(exc))

    if args.json:
        print(
            json.dumps(
                {
                    "output": str(output),
                    "pages": len(pages),
                    "figures": len(images),
                    "citation_groups_changed": count,
                    "headings": sum(tag in {"h2", "h3"} for tag, _ in blocks),
                }
            )
        )
    else:
        print(
            f"{output} ({len(pages)} pages, {len(images)} figures, {count} citation groups changed). Review before sending."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_arguments(parser)
    run(parser, parser.parse_args())


if __name__ == "__main__":
    main()
