from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from kindle_citations import render_paragraph
from reflow import omit_bibliography, write_epub


@pytest.mark.parametrize(
    "entry",
    [
        "Reed, 2017",
        "Lake & Bell, 1985; Reed, 2017",
        "see also van Loon et al., 1992, 1994b",
        "Lee, D’Arcy, & Pérez-Sánchez, 2018, pp. 22–25",
        "du Pré & du Pré, 1998, p. 37",
    ],
)
def test_optional_reading_modes(entry):
    text = f"An observation ({entry})."
    notes = []
    assert render_paragraph(text, "hide", notes) == "An observation."
    assert notes == [entry]
    assert render_paragraph(text, "keep", []) == text.replace("&", "&amp;")


@pytest.mark.parametrize(
    "entry",
    [
        "2017",
        "October, 2020",
        "Figure 2",
        "N = 2000",
        "reported by Lee, 2021",
        "r = .06; Lee, 2018",
        "see explanation (Bell, 1992)",
        "2, 3, 4",
        "Smith, 2020, with exceptions",
    ],
)
def test_ambiguous_asides_stay_in_prose(entry):
    text = f"Example ({entry})."
    assert render_paragraph(text, "hide", []) == text


def test_notes_have_backlinks_and_bibliography_is_untouched(tmp_path):
    output = tmp_path / "notes.epub"
    blocks = [
        ("p", "A < B (Reed, 2017). Another (Lake & Bell, 1985)."),
        ("h2", "References"),
        ("p", "Keep (Reed, 2017)."),
        ("h2", "Appendix"),
        ("p", "More material."),
    ]
    assert write_epub(output, "Example", "", "", blocks, {}, citation_mode="notes") == 2
    with ZipFile(output) as archive:
        doc = ElementTree.fromstring(archive.read("book.xhtml"))
        links = {a.attrib["href"] for a in doc.findall(".//{*}a")}
        assert links == {"#ref1", "#ref2", "#note1", "#note2"}
        assert links <= {"#" + el.attrib["id"] for el in doc.iter() if "id" in el.attrib}
        assert "Keep (Reed, 2017)." in "".join(doc.itertext())
        assert b"Lake &amp; Bell" in archive.read("book.xhtml")
    assert omit_bibliography(blocks) == [blocks[0], *blocks[3:]]
    with pytest.raises(ValueError, match="standalone"):
        omit_bibliography([("p", "References to a previous paper.")])
