"""Convert markdown text to a PDF file using fpdf2."""

from __future__ import annotations

from pathlib import Path


def markdown_to_pdf(md_text: str, output_path: str, title: str = "", engine: str = "fpdf") -> Path:
    """Write *md_text* to a PDF at *output_path*.

    ``engine`` picks how:

    - ``"fpdf"`` (default): fpdf2, no other tools; plain text only (Latin-1 font: no CJK, tables or diagrams).
    - ``"chromium"``: markdown -> HTML (tables, links, Mermaid diagrams, CJK) -> headless Chromium/Chrome.
    - ``"pandoc"``: pandoc + XeLaTeX (CJK, table grid lines, contents); see `dd_format.pandoc_pdf` for its options.

    The rest of this docstring is about the ``"fpdf"`` engine.

    Supports: headings (# / ## / ###), bullet lists (- / *),
    fenced code blocks, and plain paragraphs.

    Parameters
    ----------
    md_text : str
        Markdown-formatted text.
    output_path : str
        Destination file path.
    title : str, optional
        Document title rendered at the top.

    Returns
    -------
    Path
        The output file path.
    """
    if engine != "fpdf":
        return _other_engine(md_text, output_path, title, engine)
    from fpdf import FPDF  # type: ignore

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)

    if title:
        pdf.set_font("Helvetica", "B", 18)
        pdf.cell(0, 12, title, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

    in_code_block = False

    def _write_block(text: str, h: float = 6) -> None:
        """Write a multi_cell block, resetting x to left margin afterward."""
        pdf.set_x(pdf.l_margin)
        w = pdf.w - pdf.l_margin - pdf.r_margin
        pdf.multi_cell(w, h, text)

    for line in md_text.split("\n"):
        stripped = line.strip()

        # Fenced code blocks
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            pdf.set_font("Courier", size=9)
            _write_block(line, 5)
            pdf.set_font("Helvetica", size=11)
            continue

        if not stripped:
            pdf.ln(4)
            continue

        # Headings
        if stripped.startswith("### "):
            pdf.set_font("Helvetica", "B", 13)
            pdf.cell(0, 8, stripped[4:], new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", size=11)
        elif stripped.startswith("## "):
            pdf.set_font("Helvetica", "B", 15)
            pdf.cell(0, 10, stripped[3:], new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", size=11)
        elif stripped.startswith("# "):
            pdf.set_font("Helvetica", "B", 17)
            pdf.cell(0, 12, stripped[2:], new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", size=11)
        elif stripped.startswith("- ") or stripped.startswith("* "):
            _write_block(f"    - {stripped[2:]}")
        else:
            _write_block(stripped)

    out = Path(output_path)
    pdf.output(str(out))
    return out


def _other_engine(md_text: str, output_path: str, title: str, engine: str) -> Path:
    import tempfile

    if engine == "chromium":
        from dd_format.html_pdf import html_to_pdf
        from dd_format.md_html import convert

        from dd_format.html_pdf import HtmlToPdfError

        html = convert(md_text, title, "none", "light")
        last: Exception | None = None
        # A snap-packaged browser reads only visible folders under $HOME, not /tmp: try the system temp folder first, then the home folder.
        for make in (lambda: tempfile.TemporaryDirectory(), lambda: tempfile.TemporaryDirectory(prefix="dd-format-", dir=Path.home())):
            with make() as tmp:
                page = Path(tmp) / "page.html"
                page.write_text(html, encoding="utf-8")
                try:
                    return html_to_pdf(page, Path(output_path), wait_ms=15000)
                except HtmlToPdfError as e:
                    last = e
        raise last
    if engine == "pandoc":
        from dd_format.pandoc_pdf import markdown_to_pdf_pandoc

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "doc.md"
            src.write_text((f"# {title}\n\n" if title else "") + md_text, encoding="utf-8")
            return markdown_to_pdf_pandoc(src, output_path)
    raise ValueError(f"unknown engine {engine!r}: choose fpdf, chromium or pandoc")
