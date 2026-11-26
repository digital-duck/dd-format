# dd-format

Abstraction layer for formatting documents: markdown to HTML, PDF and DOCX, and HTML to PDF.

```python
from dd_format import markdown_to_html, markdown_to_pdf, markdown_to_docx, html_to_pdf

markdown_to_html(md, "page.html", theme="light")               # headings with anchors, lists, tables, links, ```mermaid diagrams (browser-drawn)
markdown_to_pdf(md, "doc.pdf")                                 # engine="fpdf" (default, plain text) | "chromium" (tables, Mermaid, CJK) | "pandoc" (XeLaTeX)
html_to_pdf("deck.html")                                       # headless Chromium/Chrome, the page's own print stylesheet decides
```

```
dd-format notes.md --format html --theme light --max-width 64rem
dd-format notes.md --format pdf --engine chromium
dd-format deck.html                                            # an HTML page -> PDF
```

Modules: `md_html` (the converter), `html_pdf` (Chromium), `pandoc_pdf` (pandoc + XeLaTeX; needs `pandoc` and `texlive-xetex`), `pdf_writer` (fpdf2 and the engine switch), `docx_writer`.

## Changelog

- **0.2.0**: one rich converter for all HTML output (anchors, tables, links, Mermaid with ELK, print stylesheet, dark theme on screen only); `markdown_to_pdf(engine=)`;
  `html_to_pdf`; `pandoc_pdf.markdown_to_pdf_pandoc`. These moved here from `graf util md2html | html2pdf | md2pdf`, which now call dd-format. The HTML of 0.1.0 had
  no ids, no tables and no links, so a heading is now `<h1 id="...">`.
