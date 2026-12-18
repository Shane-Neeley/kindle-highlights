from xml.etree import ElementTree
from zipfile import ZIP_STORED, ZipFile

import pytest

from reflow import paragraphs, write_epub


def test_reflow_crosses_pages_and_respects_indent():
    pages = [
        [(80, 10, 250, 12, "1. Opening", False), (110, 10, 400, 10, "Text wraps", False)],
        [
            (80, 10, 400, 10, "on the next page.", False),
            (94, 30, 400, 10, "New paragraph.", False),
            (108, 30, 400, 10, "Another paragraph.", False),
        ],
    ]
    assert paragraphs(pages) == [
        ("h2", "1. Opening"),
        ("p", "Text wraps on the next page."),
        ("p", "New paragraph."),
        ("p", "Another paragraph."),
    ]


def test_reflow_joins_numbered_item():
    assert paragraphs(
        [[(80, 10, 400, 10, "1) A multi-", False), (94, 30, 400, 10, "line list item", False)]]
    ) == [("p", "1) A multi-line list item")]


def test_epub_xml_navigation_and_no_overwrite(tmp_path):
    path = tmp_path / "book.epub"
    args = path, "A & B", "Writer", "Source", [("h2", "Part <1>"), ("p", "2 < 3")], {}
    write_epub(*args)
    with ZipFile(path) as book:
        assert book.infolist()[0].filename == "mimetype"
        assert book.infolist()[0].compress_type == ZIP_STORED
        for name in book.namelist()[1:]:
            ElementTree.fromstring(book.read(name))
        assert b"book.xhtml#s0" in book.read("nav.xhtml")
        assert b'id="s0"' in book.read("book.xhtml")
        assert b"2 &lt; 3" in book.read("book.xhtml")
    with pytest.raises(FileExistsError):
        write_epub(*args)


def test_empty_document():
    with pytest.raises(ValueError, match="No body text"):
        paragraphs([[]])
