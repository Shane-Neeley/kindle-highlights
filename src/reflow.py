"""Build a private, reflowable EPUB from a single-column, text-based PDF."""

import argparse
import re
import uuid
from collections import Counter
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile


def margin_key(text):
    return re.sub(r"\d+", "#", text.strip())


def extract(pdf, first_page):
    """Collect lines and inline figures, excluding recurring running matter."""
    pages = []
    margins = Counter()
    images = {}
    for page in pdf.pages[first_page - 1 :]:
        rows = []
        edges = set()
        for line in page.extract_text_lines():
            text = line["text"].strip()
            if not text:
                continue
            size = Counter(round(c["size"], 1) for c in line["chars"]).most_common(1)[0][0]
            edge = line["top"] < page.height * 0.08 or line["bottom"] > page.height * 0.94
            if edge:
                edges.add(margin_key(text))
            rows.append((line["top"], line["x0"], line["x1"], size, text, edge))
        if not rows:
            raise ValueError(f"Page {page.page_number} has no text. Check for scans or run OCR.")
        margins.update(edges)
        for img in page.images:
            if img["width"] < page.width * 0.25 or img["height"] < 40:
                continue
            name = f"figure{len(images) + 1}.png"
            bbox = tuple(img[k] for k in ("x0", "top", "x1", "bottom"))
            images[name] = page.crop(bbox).to_image(resolution=180).original
            rows.append((img["top"], img["x0"], img["x1"], 0, name, False))
        pages.append(sorted(rows))
        page.close()
    for rows in pages:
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
    return pages, images


def paragraphs(pages):
    lines = [row for page in pages for row in page if row[3]]
    if not lines:
        raise ValueError("No body text found. Check the first page and text layer.")
    left = Counter(round(row[1]) for row in lines).most_common(1)[0][0]
    right = sorted(row[2] for row in lines)[int(len(lines) * 0.9)]
    body = Counter(row[3] for row in lines).most_common(1)[0][0]
    blocks = []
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


def write_epub(path, title, author, source, blocks, images):
    uid = uuid.uuid4().urn
    timestamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    title, author = escape(title), escape(author)
    body = [f'<h1 id="start">{title}</h1>', f"<p>{author}</p>", f"<p>{escape(source)}</p>"]
    toc = [f'<li><a href="book.xhtml#start">{title}</a></li>']
    for index, (tag, value) in enumerate(blocks):
        value = escape(value)
        if tag == "img":
            body.append(f'<img src="{value}" alt="Figure {value[6:-4]}"/>')
        elif tag in {"h2", "h3"}:
            body.append(f'<{tag} id="s{index}">{value}</{tag}>')
            toc.append(f'<li><a href="book.xhtml#s{index}">{value}</a></li>')
        else:
            body.append(f"<p>{value}</p>")
    css = """h1 { font-size:1.35em } h2 { font-size:1.2em } h3 { font-size:1.1em } h1,h2,h3 { text-align:left; page-break-after:avoid }
    h2 { page-break-before:always }
    p { margin:0 0 .65em; overflow-wrap:anywhere }
    img { width:100%; height:auto }
    li { margin-bottom:.5em }"""

    def xhtml(content):
        return f"""<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en"
        xmlns:epub="http://www.idpf.org/2007/ops"><head><title>{title}</title>
        <style type="text/css">{css}</style></head><body>{content}</body></html>"""

    manifest = "".join(
        f'<item id="i{i}" href="{name}" media-type="image/png"/>' for i, name in enumerate(images)
    )
    with path.open("xb") as handle, ZipFile(handle, "w", ZIP_DEFLATED) as book:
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
        <dc:creator>{author}</dc:creator><dc:language>en</dc:language>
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
            with book.open(name, "w") as stream:
                image.save(stream, format="PNG")


def main():
    import pdfplumber

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--title", required=True)
    parser.add_argument("--author", required=True)
    parser.add_argument("--source", default="")
    parser.add_argument(
        "--first-page", type=int, default=1, help="First PDF page to include (1-based)"
    )
    parser.add_argument(
        "--start-at", help="Skip front matter up to this exact line, inclusive of the line"
    )
    args = parser.parse_args()
    output = args.pdf.with_suffix(".epub")
    if output.exists():
        parser.error(f"Refusing to overwrite {output}")
    with pdfplumber.open(args.pdf) as pdf:
        if not 1 <= args.first_page <= len(pdf.pages):
            parser.error("First page is outside the PDF")
        pages, images = extract(pdf, args.first_page)
    if args.start_at:
        first = next((i for i, row in enumerate(pages[0]) if row[4] == args.start_at), None)
        if first is None:
            parser.error("Start line missing on the selected first page")
        pages[0] = pages[0][first:]
    blocks = paragraphs(pages)
    write_epub(output, args.title, args.author, args.source, blocks, images)
    print(f"{output} ({len(pages)} pages, {len(images)} figures). Review before sending.")


if __name__ == "__main__":
    main()
