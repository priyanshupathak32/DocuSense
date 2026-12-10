from app.extraction import _extract_rtf, extract_text


def test_plain_text_is_returned_unchanged(tmp_path):
    f = tmp_path / "note.txt"
    f.write_text("hello world", encoding="utf-8")
    assert extract_text(str(f), "note.txt") == "hello world"


def test_rtf_disguised_as_txt_is_stripped(tmp_path):
    f = tmp_path / "note.txt"
    f.write_text(r"{\rtf1\ansi{\fonttbl{\f0 Arial;}}\f0 Hello world\par}", encoding="utf-8")
    out = extract_text(str(f), "note.txt")
    assert "Hello" in out and "world" in out
    assert "rtf1" not in out and "\\" not in out


def test_extract_rtf_collapses_whitespace():
    assert _extract_rtf(r"{\rtf1{\fonttbl{\f0 Arial;}}\f0 a   b}") == "a b"
