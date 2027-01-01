"""The fixed lesson as ONE offline web page: no JavaScript and no outside files. Made to read well in NVDA."""
import base64
from html import escape

from app.models import Block, Report
from app.pipeline.page_image import cut_out

STYLE = """body{max-width:42rem;margin:2rem auto;padding:0 1rem;font:1.15rem/1.8 sans-serif;color:#111;background:#fff}
h1,h2{line-height:1.4}figure{margin:2rem 0;padding:1rem;border:1px solid #777}img{max-width:100%;height:auto}
table{border-collapse:collapse}td{border:1px solid #777;padding:.3rem .6rem}
.note{padding:.5rem 1rem;border:2px solid #111;font-weight:bold}footer{margin-top:3rem;border-top:1px solid #777;font-size:1rem}"""

# The contract has no block type for headings, so they are recognised by how they look on the page.
HEADING_WORDS = 10
HEADING_HEIGHT = 0.05         # one printed line
PAGE_EDGE = (0.04, 0.9)       # above and below this are page headers and page numbers
NOT_A_HEADING_END = ".?!:;,।॥"


def lesson_html(report: Report, page_image: bytes) -> str:
    descriptions = {fix.block_id: fix.description.text for fix in report.fixes}
    blocks = sorted(report.blocks, key=lambda block: block.order)
    parts = []
    for place, block in enumerate(blocks):
        if block.type == "figure":
            parts.append(_figure(block, descriptions.get(block.id) or block.existing_alt, page_image))
        elif block.type == "table":
            parts.append(_table(block))
        elif _is_heading(block, blocks[place - 1] if place else None):
            parts.append(f"<h2>{escape(block.content.text.strip())}</h2>")
        else:
            parts.append(_lines(block))
    title = escape(report.source.title)
    title_language = ' lang="en"' if report.source.title.isascii() else ""
    sample = '<p class="note" lang="en">Sample data. This is not a real result.</p>\n' if report.is_sample else ""
    newline = "\n"
    return f"""<!DOCTYPE html>
<html lang="{escape(report.language)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{STYLE}</style>
</head>
<body>
<main>
{sample}<h1{title_language}>{title}</h1>
{newline.join(parts)}
</main>
<footer lang="en">
{_credit(report)}
</footer>
</body>
</html>
"""


def _figure(block: Block, description: str | None, page_image: bytes) -> str:
    picture = base64.b64encode(cut_out(page_image, block.box)).decode("ascii")
    words_id = f"description-{escape(block.id)}"
    linked = f' aria-describedby="{words_id}"' if description else ""
    words = f'\n<p id="{words_id}">{escape(description)}</p>' if description else ""
    return (f'<figure>\n<img src="data:image/png;base64,{picture}" alt="{escape(block.content.text)}"{linked}>'
            f"{words}\n</figure>")


def _table(block: Block) -> str:
    """The Reader copies a table row by row. Only if every row has the same number of cells is it a real table."""
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in block.content.text.splitlines() if line.strip()]
    if len(rows) < 2 or len(rows[0]) < 2 or len({len(row) for row in rows}) > 1:
        return _lines(block)
    return "<table>\n" + "\n".join(
        "<tr>" + "".join(f"<td>{escape(cell)}</td>" for cell in row) + "</tr>" for row in rows) + "\n</table>"


def _lines(block: Block) -> str:
    return "\n".join(f"<p>{escape(line.strip())}</p>" for line in block.content.text.splitlines() if line.strip())


def _is_heading(block: Block, before: Block | None) -> bool:
    """A short single line that does not end like a sentence. Right after a figure it is more likely a caption."""
    text = block.content.text.strip()
    _, top, _, bottom = block.box
    return (block.type == "text" and "\n" not in text and len(text.split()) <= HEADING_WORDS
            and any(letter.isalpha() for letter in text) and text[-1] not in NOT_A_HEADING_END
            and bottom - top <= HEADING_HEIGHT and top >= PAGE_EDGE[0] and bottom <= PAGE_EDGE[1]
            and not (before and before.type == "figure"))


def _credit(report: Report) -> str:
    source = report.source
    facts = [source.title, f"PDF page {source.page}", source.credit, source.licence, source.url]
    lines = [f"<p>Source: {escape('. '.join(fact for fact in facts if fact))}</p>"]
    if report.fixes:
        lines.append("<p>Changed by HeardRight: descriptions were added to the figures.</p>")
    if any(fix.state == "proposed" for fix in report.fixes):
        lines.append("<p>AI wrote the figure descriptions. A teacher has not approved all of them yet.</p>")
    return "\n".join(lines)
