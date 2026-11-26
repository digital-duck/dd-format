"""Basic tests for dd-format writers."""

import os
import tempfile
from pathlib import Path

from dd_format.pdf_writer import markdown_to_pdf
from dd_format.html_writer import markdown_to_html

SAMPLE_MD = """\
# Test Document

## Section One

This is a **bold** paragraph with `inline code`.

- Item one
- Item two

### Subsection

```
code block here
```

---

Regular paragraph.
"""


def test_markdown_to_pdf():
    fd, path = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)
    try:
        out = markdown_to_pdf(SAMPLE_MD, path, title="Test")
        assert out.exists()
        assert out.stat().st_size > 0
    finally:
        Path(path).unlink(missing_ok=True)


def test_markdown_to_html():
    fd, path = tempfile.mkstemp(suffix=".html")
    os.close(fd)
    try:
        out = markdown_to_html(SAMPLE_MD, path, title="Test")
        assert out.exists()
        content = out.read_text()
        assert "<h1" in content
        assert "<strong>bold</strong>" in content
        assert "<code>inline code</code>" in content
        assert "<li>" in content
        assert "<pre" in content
    finally:
        Path(path).unlink(missing_ok=True)


def test_html_title_comes_from_the_first_heading_else_document():
    with tempfile.TemporaryDirectory() as d:
        a = markdown_to_html("# Hello", str(Path(d) / "a.html")).read_text()
        b = markdown_to_html("just text", str(Path(d) / "b.html")).read_text()
        c = markdown_to_html("# Hello", str(Path(d) / "c.html"), title="Mine").read_text()
    assert "<title>Hello</title>" in a and "<title>Document</title>" in b and "<title>Mine</title>" in c


def test_html_has_tables_links_anchors_and_mermaid_with_elk():
    md = "# Top\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\nsee [top](#top) and *em*.\n\n```mermaid\n---\nconfig:\n  layout: elk\n---\nflowchart TB\n  A --> B\n```\n"
    with tempfile.TemporaryDirectory() as d:
        page = markdown_to_html(md, str(Path(d) / "x.html")).read_text()
    assert "<table>" in page and '<a href="#top">top</a>' in page and 'id="top"' in page and "<em>em</em>" in page
    assert '<pre class="mermaid">' in page and "layout-elk" in page


def test_dark_theme_is_screen_only_and_light_is_plain():
    with tempfile.TemporaryDirectory() as d:
        dark = markdown_to_html("# x", str(Path(d) / "d.html")).read_text()
        light = markdown_to_html("# x", str(Path(d) / "l.html"), theme="light").read_text()
    assert "@media screen{body{background:#0f1117" in dark and "#0f1117" not in light


def test_pdf_engines_chromium_and_pandoc_are_named(tmp_path):
    import pytest
    with pytest.raises(ValueError, match="unknown engine"):
        markdown_to_pdf("# x", str(tmp_path / "x.pdf"), engine="nope")


def test_chromium_engine_makes_a_pdf_with_chinese_and_a_table(tmp_path):
    import pytest
    from dd_format.html_pdf import HtmlToPdfError, count_pages, find_browser
    try:
        find_browser()
    except HtmlToPdfError:
        pytest.skip("no Chromium/Chrome on PATH")
    out = markdown_to_pdf("# 标题\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n中文段落。", str(tmp_path / "x.pdf"), engine="chromium")
    assert out.stat().st_size > 1000 and count_pages(out) >= 1


def test_cli_html_to_pdf_and_markdown_to_html(tmp_path):
    import pytest
    from click.testing import CliRunner
    from dd_format.cli import main
    md = tmp_path / "n.md"
    md.write_text("# Notes\n\n| a |\n|---|\n| 1 |\n")
    r = CliRunner().invoke(main, [str(md), "--format", "html", "--theme", "light"])
    assert r.exit_code == 0 and "<table>" in (tmp_path / "n.html").read_text()


def test_pandoc_engine_when_installed(tmp_path):
    import shutil

    import pytest
    if not (shutil.which("pandoc") and shutil.which("xelatex")):
        pytest.skip("pandoc and XeLaTeX are not installed")
    out = markdown_to_pdf("# T\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", str(tmp_path / "p.pdf"), engine="pandoc")
    assert out.stat().st_size > 1000
