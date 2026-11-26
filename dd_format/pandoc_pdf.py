"""Markdown -> PDF through pandoc and XeLaTeX: Unicode (CJK too), box-drawing characters, local images, a table of contents, and tables with
real grid lines whose column widths follow their content.

Needs `pandoc` and a XeLaTeX install (e.g. `apt install pandoc texlive-xetex`) and the fonts you name. Moved here from `graf util md2pdf`.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Callable


class PandocError(RuntimeError):
    """pandoc or XeLaTeX is missing, or the conversion failed."""


def _noop(*_a, **_k) -> None:
    """The default progress sink: say nothing."""


def markdown_to_pdf_pandoc(md_file, output=None, *, font: str = "DejaVu Serif", mono_font: str = "DejaVu Sans Mono", font_size: str = "11pt",
                           margin: str = "0.75in", toc: bool = True, toc_depth: int = 2, h_lines: bool = True, v_lines: bool = True,
                           log: Callable[..., None] = _noop) -> Path:
    """Convert a Markdown file to a PDF with pandoc + XeLaTeX and return the PDF's path (default: next to the input, same stem).

    `h_lines` / `v_lines` draw grid lines between table rows / columns. `log` receives progress lines (and pandoc's warnings)."""
    md_path = Path(md_file).resolve()
    if not md_path.exists():
        raise PandocError(f"File not found: {md_path}")

    if output:
        out_path = Path(output).resolve()
    else:
        out_path = md_path.with_suffix(".pdf")

    log(f"Input:  {md_path}")
    log(f"Output: {out_path}")

    # Lua filter: reassign table column widths from actual content length.
    # Pandoc's default uses separator-dash counts (|:---:| = 5 dashes → ~45%
    # for a 3-column table) which ignores content — short columns bloat,
    # long-text columns overflow. This filter measures each column's content
    # two ways: total text length (for proportional distribution) and the
    # longest single unbreakable "word" (for a hard minimum) — a column
    # holding short terms like "ChromaDB" or "case_profile.json" has a tiny
    # total length but still needs enough width to fit that one token,
    # otherwise LaTeX can't hyphenate it and it overflows into the next
    # column instead of wrapping. Widths are clamped 4%-60%, then
    # renormalised so the sum <= 0.98.
    #
    # FULL_WIDTH_CHARS estimates how many characters fit across the full
    # table width, derived from this document's margin/font-size, so the
    # word-length minimum converts to a width fraction. The estimate is
    # deliberately conservative (fewer chars per line than a typical serif
    # font would fit) so narrow columns get a bit more room rather than less.
    try:
        _margin_in = float(margin.rstrip("in")) if margin.endswith("in") else \
            float(margin.rstrip("cm")) / 2.54
    except ValueError:
        _margin_in = 0.75
    try:
        _font_pt = float(font_size.rstrip("pt"))
    except ValueError:
        _font_pt = 11.0
    _text_width_in = max(3.0, 8.5 - 2 * _margin_in)
    _chars_per_inch = 120.0 / _font_pt
    _full_width_chars = max(40, round(_text_width_in * _chars_per_inch))
    # Column widths are computed as fractions of \linewidth, but LaTeX also
    # spends 2*tabcolsep of real width on EVERY column for its own left/right
    # cell padding -- overhead the width algorithm must budget for or a
    # many-column table silently overflows past the page's right margin.
    # Reducing tabcolsep (default 6pt) claws back some of that budget too.
    _tabcolsep_pt = 3.0
    _tabcolsep_in = _tabcolsep_pt / 72.27

    _LUA_AUTO_TABLE_WIDTHS = """\
local FULL_WIDTH_CHARS = __FULL_WIDTH_CHARS__
local TEXT_WIDTH_IN = __TEXT_WIDTH_IN__
local TABCOLSEP_IN = __TABCOLSEP_IN__
local GRID_H = __GRID_H__
local GRID_V = __GRID_V__

-- blocks is a plain Lua list of Block elements (Cell.content on new-AST
-- pandoc, or a table cell directly on pre-1.22 pandoc). stringify only
-- accepts a single AST element, not a bare list, so process block by block.
-- Returns total text length and the length of the longest whitespace-
-- delimited token (an approximation of what LaTeX cannot hyphenate/wrap).
local function col_stats(blocks)
  local total = 0
  local longest_word = 0
  for _, block in ipairs(blocks) do
    local text = pandoc.utils.stringify(block)
    total = total + #text
    for word in text:gmatch("%S+") do
      if #word > longest_word then longest_word = #word end
    end
  end
  return total, longest_word
end

local function compute_widths(n, totlen, maxword)
  -- Every column costs 2*tabcolsep of real width beyond its p{} content box
  -- (its own left+right cell padding), so the fraction-of-\linewidth budget
  -- has to shrink as column count grows, or wide tables overflow the page
  -- margin regardless of how well the per-column widths below are chosen.
  local overhead_frac = (2 * n * TABCOLSEP_IN) / TEXT_WIDTH_IN
  local budget = math.max(0.5, 0.98 - overhead_frac)

  local total = 0
  for i = 1, n do total = total + totlen[i] end
  if total == 0 then total = 1 end

  -- minw is a hard floor: the width the column's single longest unbreakable
  -- word needs. desired is what content volume would like to have. Below,
  -- if the desireds don't all fit, only the slack ABOVE each column's floor
  -- gets squeezed -- never the floor itself. A uniform scale-down here would
  -- shrink already-minimal columns below their word-fit width, and since
  -- LaTeX can't hyphenate a word it doesn't wrap it -- it silently overflows
  -- the column box into whatever sits to the right instead of erroring.
  local minw, desired = {}, {}
  for i = 1, n do
    local content_frac = totlen[i] / total
    local word_frac = (maxword[i] + 2) / FULL_WIDTH_CHARS
    minw[i] = math.max(0.04, math.min(0.60, word_frac))
    desired[i] = math.max(minw[i], math.min(0.60, content_frac))
  end

  local sum_desired = 0
  for i = 1, n do sum_desired = sum_desired + desired[i] end
  if sum_desired <= budget then
    return desired
  end

  local sum_min = 0
  for i = 1, n do sum_min = sum_min + minw[i] end
  if sum_min >= budget then
    -- Even every column's bare minimum doesn't fit the budget -- last
    -- resort: scale the floors themselves (rare; many long-word columns).
    local scale = budget / sum_min
    local widths = {}
    for i = 1, n do widths[i] = minw[i] * scale end
    return widths
  end

  local slack_total = sum_desired - sum_min
  local shrink_ratio = (sum_desired - budget) / slack_total
  local widths = {}
  for i = 1, n do
    widths[i] = desired[i] - (desired[i] - minw[i]) * shrink_ratio
  end
  return widths
end

-- Renders a table as a raw LaTeX longtable with explicit \\hline / "|" grid
-- lines, since pandoc's own booktabs-style output only ever draws a rule
-- above the header, below the header, and at the very end -- there is no
-- built-in way to ask pandoc for a line after every body row or for vertical
-- column rules. pandoc.write() isn't available in this pandoc's Lua API
-- (pandoc-types 1.20 / pandoc 2.9), so cell content is converted to LaTeX by
-- hand, covering the inline styles markdown tables actually use.
local function align_cmd(a)
  if a == "AlignRight" then return "\\\\raggedleft\\\\arraybackslash"
  elseif a == "AlignCenter" then return "\\\\centering\\\\arraybackslash"
  else return "\\\\raggedright\\\\arraybackslash" end
end

local function escape_latex(s)
  s = s:gsub("\\\\", "\\\\textbackslash{}")
  s = s:gsub("([%%$#&_{}])", "\\\\%1")
  s = s:gsub("~", "\\\\textasciitilde{}")
  s = s:gsub("%^", "\\\\textasciicircum{}")
  return s
end

local function inlines_to_latex(inlines)
  local parts = {}
  for _, il in ipairs(inlines) do
    local t = il.t
    if t == "Str" then
      table.insert(parts, escape_latex(il.text))
    elseif t == "Space" or t == "SoftBreak" then
      table.insert(parts, " ")
    elseif t == "LineBreak" then
      table.insert(parts, "\\\\\\\\ ")
    elseif t == "Emph" then
      table.insert(parts, "\\\\emph{" .. inlines_to_latex(il.content) .. "}")
    elseif t == "Strong" then
      table.insert(parts, "\\\\textbf{" .. inlines_to_latex(il.content) .. "}")
    elseif t == "Code" then
      table.insert(parts, "\\\\texttt{" .. escape_latex(il.text) .. "}")
    elseif t == "Math" then
      table.insert(parts, "$" .. il.text .. "$")
    elseif t == "Link" then
      table.insert(parts, "\\\\href{" .. il.target[1] .. "}{" .. inlines_to_latex(il.content) .. "}")
    elseif il.content then
      table.insert(parts, inlines_to_latex(il.content))
    else
      local ok, s = pcall(pandoc.utils.stringify, il)
      table.insert(parts, ok and escape_latex(s) or "")
    end
  end
  return table.concat(parts)
end

local function blocks_to_latex(blocks)
  local parts = {}
  for _, b in ipairs(blocks) do
    if b.t == "Para" or b.t == "Plain" then
      table.insert(parts, inlines_to_latex(b.content))
    else
      local ok, s = pcall(pandoc.utils.stringify, b)
      table.insert(parts, ok and escape_latex(s) or "")
    end
  end
  return table.concat(parts, " \\\\newline{} ")
end

local function cell_to_latex(blocks)
  local ok, latex = pcall(blocks_to_latex, blocks)
  if not ok or not latex then return "" end
  return latex
end

local function render_grid_table(n, aligns, widths, header_cells, body_rows, caption_inlines)
  local vbar = GRID_V and "|" or ""
  local hline = GRID_H and "\\\\hline" or ""

  local colspec_parts = {vbar}
  for i = 1, n do
    table.insert(colspec_parts,
      string.format(">{%s}p{%.4f\\\\linewidth}", align_cmd(aligns[i]), widths[i]))
    table.insert(colspec_parts, vbar)
  end

  local lines = {}
  table.insert(lines, "\\\\begin{longtable}{" .. table.concat(colspec_parts) .. "}")

  if caption_inlines and #caption_inlines > 0 then
    local cap = cell_to_latex({pandoc.Para(caption_inlines)})
    if cap ~= "" then
      table.insert(lines, "\\\\caption{" .. cap .. "}\\\\\\\\")
    end
  end

  if hline ~= "" then table.insert(lines, hline) end

  if header_cells and #header_cells > 0 then
    local hdr = {}
    for i, cell in ipairs(header_cells) do
      table.insert(hdr, "\\\\textbf{" .. cell_to_latex(cell) .. "}")
    end
    table.insert(lines, table.concat(hdr, " & ") .. " \\\\\\\\")
    if hline ~= "" then table.insert(lines, hline) end
    table.insert(lines, "\\\\endhead")
  end

  for _, row in ipairs(body_rows) do
    local cells = {}
    for i, cell in ipairs(row) do
      if i <= n then table.insert(cells, cell_to_latex(cell)) end
    end
    table.insert(lines, table.concat(cells, " & ") .. " \\\\\\\\")
    if hline ~= "" then table.insert(lines, hline) end
  end

  table.insert(lines, "\\\\end{longtable}")
  return pandoc.RawBlock("latex", table.concat(lines, "\\n"))
end

-- pandoc >= 2.10 (pandoc-types >= 1.22): Table has colspecs/head/bodies.
-- pandoc < 2.10 (pandoc-types < 1.22, e.g. 2.9.x): Table has widths/headers/rows,
-- and each cell is a plain list of Blocks rather than a Cell object.
function Table(t)
  if t.colspecs then
    local n = #t.colspecs
    if n == 0 then return t end

    local totlen, maxword = {}, {}
    for i = 1, n do totlen[i], maxword[i] = 4, 0 end

    for _, row in ipairs(t.head.rows) do
      for i, cell in ipairs(row.cells) do
        if i <= n then
          local tl, mw = col_stats(cell.content)
          if tl > totlen[i] then totlen[i] = tl end
          if mw > maxword[i] then maxword[i] = mw end
        end
      end
    end

    for _, body in ipairs(t.bodies) do
      for _, row in ipairs(body.body) do
        for i, cell in ipairs(row.cells) do
          if i <= n then
            local tl, mw = col_stats(cell.content)
            if tl > totlen[i] then totlen[i] = tl end
            if mw > maxword[i] then maxword[i] = mw end
          end
        end
      end
    end

    local widths = compute_widths(n, totlen, maxword)
    for i = 1, n do t.colspecs[i][2] = widths[i] end

    if not (GRID_H or GRID_V) then return t end

    local aligns = {}
    for i = 1, n do aligns[i] = tostring(t.colspecs[i][1]) end

    local header_cells = {}
    if t.head.rows[1] then
      for i, cell in ipairs(t.head.rows[1].cells) do
        if i <= n then header_cells[i] = cell.content end
      end
    end

    local body_rows = {}
    for _, body in ipairs(t.bodies) do
      for _, row in ipairs(body.body) do
        local cells = {}
        for i, cell in ipairs(row.cells) do
          if i <= n then cells[i] = cell.content end
        end
        table.insert(body_rows, cells)
      end
    end

    return render_grid_table(n, aligns, widths, header_cells, body_rows, nil)
  end

  -- Old-style Table (pandoc-types < 1.22)
  local n = #t.headers
  if n == 0 and t.rows[1] then n = #t.rows[1] end
  if n == 0 then return t end

  local totlen, maxword = {}, {}
  for i = 1, n do totlen[i], maxword[i] = 4, 0 end

  for i, cell in ipairs(t.headers) do
    if i <= n then
      local tl, mw = col_stats(cell)
      if tl > totlen[i] then totlen[i] = tl end
      if mw > maxword[i] then maxword[i] = mw end
    end
  end

  for _, row in ipairs(t.rows) do
    for i, cell in ipairs(row) do
      if i <= n then
        local tl, mw = col_stats(cell)
        if tl > totlen[i] then totlen[i] = tl end
        if mw > maxword[i] then maxword[i] = mw end
      end
    end
  end

  t.widths = compute_widths(n, totlen, maxword)

  if not (GRID_H or GRID_V) then return t end

  return render_grid_table(n, t.aligns, t.widths, t.headers, t.rows, t.caption)
end
""".replace("__FULL_WIDTH_CHARS__", str(_full_width_chars)) \
   .replace("__TEXT_WIDTH_IN__", str(_text_width_in)) \
   .replace("__TABCOLSEP_IN__", str(_tabcolsep_in)) \
   .replace("__GRID_H__", "true" if h_lines else "false") \
   .replace("__GRID_V__", "true" if v_lines else "false")

    cmd = [
        "pandoc", str(md_path),
        "--pdf-engine=xelatex",
        "--resource-path=.",
        f"-V", f"mainfont={font}",
        f"-V", "sansfont=DejaVu Sans",
        f"-V", f"monofont={mono_font}",
        f"-V", "monofontoptions=Scale=0.88",
        f"-V", f"geometry=margin={margin}",
        f"-V", f"fontsize={font_size}",
        f"-V", "colorlinks=true",
        f"-V", "linkcolor=NavyBlue",
        f"-V", "urlcolor=NavyBlue",
        f"-V", "toccolor=black",
        f"-V", "linestretch=1.15",
        "--standalone",
        "-f", "markdown+smart",
        "-o", str(out_path),
    ]
    if toc:
        cmd += ["--toc", f"--toc-depth={toc_depth}"]
    # \tabcolsep is trimmed for every table (not just grid ones) since it
    # trades directly against the column-width budget the lua filter above
    # computes -- the default 6pt costs a many-column table real inches of
    # page width it never gets to spend on content.
    _header_includes = f"\\setlength{{\\tabcolsep}}{{{_tabcolsep_pt:g}pt}}"
    if h_lines or v_lines:
        # Grid-line tables are emitted as raw `longtable` LaTeX by the lua
        # filter below, which bypasses pandoc's own table detection (the
        # $tables$ template variable), so the packages it needs must be
        # pulled in explicitly here.
        _header_includes += "\\usepackage{longtable}\\usepackage{array}"
    cmd += ["-V", f"header-includes={_header_includes}"]

    lua_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".lua", delete=False) as lf:
            lf.write(_LUA_AUTO_TABLE_WIDTHS)
            lua_path = lf.name
        cmd += [f"--lua-filter={lua_path}"]

        result = subprocess.run(
            cmd,
            cwd=str(md_path.parent),   # resolve relative image paths correctly
            check=True,
            capture_output=True,
            text=True,
        )
        if result.stderr.strip():
            log(result.stderr.strip())
        log(f"Done: {out_path}")
    except FileNotFoundError:
        raise PandocError(
            "pandoc not found. Install with: sudo apt install pandoc texlive-xetex"
        )
    except subprocess.CalledProcessError as e:
        log(e.stderr)
        raise PandocError("pandoc conversion failed (see errors above).")
    finally:
        import os
        if lua_path:
            try:
                os.unlink(lua_path)
            except Exception:
                pass
    return out_path
