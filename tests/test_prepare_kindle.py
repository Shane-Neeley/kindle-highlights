import sys
from unittest.mock import patch

import pytest

import main


@pytest.mark.parametrize(
    ("name", "data"),
    [("Test Paper.PDF", b"%PDF-1.7"), ("book.epub", b"PK\x03\x04mimetypeapplication/epub+zip")],
)
def test_prepare(tmp_path, monkeypatch, capsys, name, data):
    path = tmp_path / name
    path.write_bytes(data)
    argv = ["kindle-highlights", "prepare-kindle", str(path)]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(sys, "platform", "darwin")
    with patch("main.webbrowser.open") as browser, patch("main.subprocess.run") as reveal:
        main.main()
        browser.assert_called_once_with("https://www.amazon.com/sendtokindle")
        reveal.assert_called_once_with(["/usr/bin/open", "-R", str(path)], check=False)
        argv.append("--no-open")
        main.main()
        assert browser.call_count == reveal.call_count == 1
    assert "Processing" in capsys.readouterr().out
    assert path.read_bytes() == data


@pytest.mark.parametrize("name", ["missing.pdf", "error.pdf", "empty.epub", "book.exe"])
def test_reject_invalid(tmp_path, monkeypatch, name):
    path = tmp_path / name
    if name != "missing.pdf":
        path.write_bytes(b"" if name == "empty.epub" else b"<html>Access denied</html>")
    monkeypatch.setattr(sys, "argv", ["kindle-highlights", "prepare-kindle", str(path)])
    with patch("main.webbrowser.open") as browser, pytest.raises(SystemExit) as exc:
        main.main()
    assert exc.value.code == 2
    browser.assert_not_called()
