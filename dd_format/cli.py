"""dd-format CLI: convert markdown files to PDF, DOCX, or HTML, and HTML pages to PDF."""

from __future__ import annotations

import sys
from pathlib import Path

import click


@click.command()
@click.argument("source", type=click.Path(exists=True))
@click.option(
    "--format",
    "out_fmt",
    type=click.Choice(["pdf", "html", "docx"]),
    default="pdf",
    show_default=True,
    help="Output format.",
)
@click.option(
    "--out",
    default="",
    help="Output file path (default: <source>.<format>).",
)
@click.option(
    "--title",
    default="",
    help="Document title.",
)
@click.option(
    "--engine",
    type=click.Choice(["fpdf", "chromium", "pandoc"]),
    default="fpdf",
    show_default=True,
    help="PDF engine: fpdf (plain text, no extra tools), chromium (tables, Mermaid, CJK), pandoc (XeLaTeX: CJK, table grid lines).",
)
@click.option("--theme", type=click.Choice(["dark", "light"]), default="dark", show_default=True, help="HTML theme (printing is always light).")
@click.option("--max-width", default="52rem", show_default=True, help="HTML page text width, any CSS length (e.g. 64rem, 1200px, none).")
def main(source: str, out_fmt: str, out: str, title: str, engine: str, theme: str, max_width: str) -> None:
    """Convert a markdown file to PDF, DOCX, or HTML; an .html SOURCE is printed to PDF with Chromium.

    \b
    Examples:
      dd-format notes.md
      dd-format notes.md --format html --out notes.html --theme light
      dd-format notes.md --format pdf --engine chromium      # tables, Mermaid diagrams, Chinese
      dd-format notes.md --format docx --title "My Notes"
      dd-format deck.html                                    # an HTML page -> PDF
    """
    src = Path(source)
    if src.suffix.lower() in (".html", ".htm"):
        from dd_format.html_pdf import HtmlToPdfError, count_pages, html_to_pdf
        try:
            pdf = html_to_pdf(src, Path(out) if out else None)
        except HtmlToPdfError as exc:
            click.echo(f"Error: {exc}", err=True)
            sys.exit(1)
        click.echo(f"Written: {pdf}  ({count_pages(pdf)} pages)")
        return
    md_text = src.read_text(encoding="utf-8")

    if not out:
        out = str(src.with_suffix(f".{out_fmt}"))

    if out_fmt == "pdf":
        from dd_format.pdf_writer import markdown_to_pdf
        markdown_to_pdf(md_text, out, title=title, engine=engine)
    elif out_fmt == "html":
        from dd_format.html_writer import markdown_to_html
        markdown_to_html(md_text, out, title=title, theme=theme, max_width=max_width)
    elif out_fmt == "docx":
        try:
            from dd_format.docx_writer import markdown_to_docx
        except ImportError:
            click.echo(
                "Error: python-docx is required for DOCX output.\n"
                "Install it with: pip install dd-format[docx]",
                err=True,
            )
            sys.exit(1)
        markdown_to_docx(md_text, out, title=title)

    click.echo(f"Written: {out}")


if __name__ == "__main__":
    main()
