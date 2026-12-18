"""Offline checks for workflows that agents and readers can run without an account."""

import json
import os
import sys
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

import main

PAPER = Path(__file__).parent / "fixtures" / "field-notes.pdf"


def cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["kindle-highlights", *map(str, args)])
    main.main()


def test_summary_keeps_content_private(tmp_path, monkeypatch, capsys):
    export = tmp_path / "sample.json"
    book = {
        "asin": "B000000001",
        "title": "Private",
        "highlights": [{"id": "a", "text": "Personal"}],
    }
    original = json.dumps({"books": [book]})
    export.write_text(original)
    cli(monkeypatch, "summary", export)
    result = capsys.readouterr()
    assert json.loads(result.out) == {"books": 1, "highlights": 1}
    assert not result.err
    assert export.read_text() == original

    export.write_text(json.dumps({"books": [book, book]}))
    with pytest.raises(SystemExit) as error:
        cli(monkeypatch, "summary", export)
    assert error.value.code == 2
    result = capsys.readouterr()
    assert not result.out
    assert not any(value in result.err for value in ("Personal", "Private", "B000000001"))


def test_reflow_end_to_end(tmp_path, monkeypatch, capsys):
    pytest.importorskip("pdfplumber")
    epub = tmp_path / "Reading Copy.epub"
    cli(
        monkeypatch,
        "reflow",
        PAPER,
        "--title",
        "Field & Stream",
        "--author",
        "A. Writer",
        "--json",
        "--output",
        epub,
    )
    assert json.loads(capsys.readouterr().out) == {
        "output": str(epub),
        "pages": 2,
        "figures": 1,
        "citation_groups_changed": 0,
        "headings": 3,
    }
    if os.name == "posix":
        assert epub.stat().st_mode & 0o077 == 0
    with ZipFile(epub) as book:
        assert b"Field &amp; Stream" in book.read("content.opf")
        body = ElementTree.fromstring(book.read("book.xhtml"))
        text = "".join(body.itertext())
        assert "FIELD NOTES" not in text and "1 of 2" not in text
        assert "I turned to the next page" in text
        assert text.index("first crossing") < text.index("Figure 1.") < text.index("walk home")
        for image in body.findall(".//{*}img"):
            assert book.read(image.attrib["src"]).startswith(b"\x89PNG")
        ids = {node.get("id") for node in body.iter()}
        nav = ElementTree.fromstring(book.read("nav.xhtml"))
        links = nav.findall(".//{*}a")
        assert len(links) == 4
        for link in links:
            name, anchor = link.attrib["href"].split("#")
            assert name == "book.xhtml" and anchor in ids
    cli(monkeypatch, "prepare-kindle", epub, "--no-open")
    assert "sendtokindle" in capsys.readouterr().out


def test_trim_excludes_unused_figure_and_keeps_selected_line(tmp_path, monkeypatch):
    pytest.importorskip("pdfplumber")
    epub = tmp_path / "trim.epub"
    cli(
        monkeypatch,
        "reflow",
        PAPER,
        "-o",
        epub,
        "--last-page",
        1,
        "--start-at",
        "A last pair of wings flashed silver over the water. I turned to the",
    )
    with ZipFile(epub) as book:
        assert "figure1.png" not in book.namelist()
        assert b"A last pair of wings" in book.read("book.xhtml")
        assert b"walk home" not in book.read("book.xhtml")


@pytest.mark.parametrize(
    "flags",
    [
        ["--first-page", "0"],
        ["--last-page", "3"],
        ["--first-page", "2", "--last-page", "1"],
        ["--start-at", "missing heading"],
    ],
)
def test_bad_selection_leaves_no_epub(tmp_path, monkeypatch, flags, capsys):
    pytest.importorskip("pdfplumber")
    epub = tmp_path / "invalid.epub"
    with pytest.raises(SystemExit) as error:
        cli(monkeypatch, "reflow", PAPER, "-o", epub, "--json", *flags)
    assert error.value.code == 2
    assert not capsys.readouterr().out
    assert not epub.exists()


def test_bad_download_is_actionable(tmp_path, monkeypatch, capsys):
    pytest.importorskip("pdfplumber")
    pdf = tmp_path / "error.pdf"
    pdf.write_text("<html>Download unavailable</html>")
    with pytest.raises(SystemExit) as error:
        cli(monkeypatch, "reflow", pdf)
    assert error.value.code == 2
    assert "Could not read" in capsys.readouterr().err
    assert not pdf.with_suffix(".epub").exists()


def test_search_only_returns_matching_fields(monkeypatch, capsys):
    fixture = PAPER.with_name("reading.json")
    cli(monkeypatch, "search", "RIVER", "--export", fixture)
    response = json.loads(capsys.readouterr().out)
    first, second = response["results"]
    assert first["page"] == 1 and "river" in first["text"] and "note" not in first
    assert second["location"] == 42 and "river" in second["note"] and "text" not in second
    cli(monkeypatch, "search", "river", "--export", fixture, "--limit", "1")
    assert json.loads(capsys.readouterr().out) == {"total": 2, "results": [first]}
    cli(monkeypatch, "search", "drew  a MARK", "--export", fixture)
    assert json.loads(capsys.readouterr().out)["total"] == 1
    cli(monkeypatch, "search", ".*", "--export", fixture)
    assert json.loads(capsys.readouterr().out) == {"total": 0, "results": []}


@pytest.mark.parametrize("query,limit", [("", 1), ("  ", 1), ("abc", 0), ("abc", 101)])
def test_search_rejects_unbounded_results(monkeypatch, query, limit):
    with pytest.raises(SystemExit) as error:
        cli(
            monkeypatch,
            "search",
            query,
            "--limit",
            limit,
            "--export",
            PAPER.with_name("reading.json"),
        )
    assert error.value.code == 2


@pytest.mark.parametrize("mode", ["notes", "hide"])
def test_reading_modes(tmp_path, monkeypatch, capsys, mode):
    pytest.importorskip("pdfplumber")
    epub = tmp_path / "copy.epub"
    cli(
        monkeypatch, "reflow", PAPER, "-o", epub, "--citations", mode, "--omit-references", "--json"
    )
    assert json.loads(capsys.readouterr().out)["citation_groups_changed"] == 2
    with ZipFile(epub) as book:
        body = book.read("book.xhtml")
        assert b"River Channels" not in body
        assert (b"Reed, 2017" in body) == (mode == "notes")
        assert b"old map." in body if mode == "hide" else b'epub:type="noteref"' in body
