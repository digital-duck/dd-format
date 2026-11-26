"""Convert markdown text to a self-contained HTML file (the converter itself is `dd_format.md_html`)."""

from __future__ import annotations

from pathlib import Path

from dd_format.md_html import convert


def markdown_to_html(md_text: str, output_path: str, title: str = "", theme: str = "dark", max_width: str = "52rem") -> Path:
    """Convert markdown to a self-contained HTML page and write it to `output_path`.

    Supports headings (with GitHub-style anchors, so a `[title](#anchor)` contents list works), paragraphs, nested bullet and numbered lists,
    tables, fenced code blocks, block quotes, links, bold / italic / code spans, rules, and ```` ```mermaid ```` diagrams (drawn in the browser
    by Mermaid 11 from a CDN, with the ELK layout loaded when a diagram asks for it; offline the diagram source stays readable).

    Parameters
    ----------
    md_text : str
        Markdown-formatted text.
    output_path : str
        Destination file path.
    title : str, optional
        HTML ``<title>`` value (default: the first ``#`` heading, else "document").
    theme : str
        ``"dark"`` (default; on screen only, printing is always light) or ``"light"``.
    max_width : str
        Page text width, any CSS length (e.g. ``"64rem"``, ``"1200px"``, ``"none"``).

    Returns
    -------
    Path
        The output file path.
    """
    p = Path(output_path)
    p.write_text(convert(md_text, title, max_width, theme), encoding="utf-8")
    return p
