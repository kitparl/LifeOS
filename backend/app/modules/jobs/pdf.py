"""A plain one-column PDF from the Markdown of a resume or cover letter. Real text, so application systems can read it."""

import re
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from app.core.exceptions import BadRequestError

_INK = colors.HexColor("#1f2933")
_LINE = colors.HexColor("#9aa5b1")
_LINK = "#0b5cad"
# The built-in PDF fonts have no glyph for these.
_REPLACEMENTS = str.maketrans({"₹": "Rs ", "→": "->", "←": "<-", "−": "-", "‑": "-", "●": "•", "▪": "•", "\t": " "})

_HEADING = re.compile(r"(#{1,6})\s+(.+?)\s*#*$")
_ITEM = re.compile(r"(\s*)([-*+•]|\d{1,3}[.)])\s+(.+)")
_RULE = re.compile(r"\s*([-*_])(\s*\1){2,}\s*$")
# [label](address), a plain web address, one without https:// such as github.com/me, or an email address.
_LINKS = re.compile(
    r"\[(?P<label>[^\]]+)\]\((?P<target>[^\s()]+(?:\([^\s()]*\)[^\s()]*)*)\)"
    r"|<?(?P<url>https?://[^\s<>|]*[^\s<>|.,;:!?)\]*_])>?"
    r"|(?<![\w@./-])(?P<bare>www\.[\w-]+\.[^\s<>|]*[\w/]|(?:[\w-]+\.)+(?:com|org|net|io|dev|app|in|me|ai|co)/[^\s<>|]*[\w/])"
    r"|(?<![\w.+-])(?P<email>[\w.+-]+@[\w-]+(?:\.[\w-]+)+)"
)
_SAFE_TARGET = re.compile(r"(?:https?://|mailto:|tel:)", re.IGNORECASE)
_TABLE_LINE = re.compile(r"\s*\|(.*)\|\s*$")
_TABLE_RULE = re.compile(r"[\s|:-]+$")
_STYLES = (
    (re.compile(r"`([^`]+)`"), r'<font face="Courier">\1</font>'),
    (re.compile(r"\*\*(.+?)\*\*|(?<!\w)__(.+?)__(?!\w)"), r"<b>\1\2</b>"),
    (re.compile(r"\*(?!\s)([^*]+?)\*|(?<!\w)_(?!\s)([^_]+?)_(?!\w)"), r"<i>\1\2</i>"),
)

_BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14, textColor=_INK, spaceAfter=5)
_HEADINGS = {
    level: ParagraphStyle(
        f"h{level}",
        parent=_BODY,
        fontName="Helvetica-Bold",
        fontSize=size,
        leading=size * 1.25,
        spaceBefore=before,
        spaceAfter=3,
        keepWithNext=1,
    )
    for level, size, before in ((1, 18, 0), (2, 12.5, 9), (3, 10.5, 5))
}


def _printable(text: str) -> str:
    """Symbols without a glyph, such as emoji, are left out. Losing letters would ruin a name, so that is refused."""
    text = text.translate(_REPLACEMENTS)
    text = text.replace("\0", "")
    printable = text.encode("cp1252", "ignore").decode("cp1252")
    if sum(map(str.isalpha, text)) != sum(map(str.isalpha, printable)):
        raise BadRequestError("This text has letters that the PDF font cannot show. Upload a finished PDF instead.")
    return printable


def _styled(text: str) -> str:
    markup = escape(text)
    for pattern, replacement in _STYLES:
        markup = pattern.sub(replacement, markup)
    return markup


def _inline(text: str) -> str:
    """Links are set aside while the other marks are applied, so **[Project](address)** keeps both."""
    links: list[str] = []

    def keep(match: re.Match[str]) -> str:
        label = match["label"] or match["url"] or match["bare"] or match["email"]
        target = match["target"] or match["url"] or (f"mailto:{label}" if match["email"] else f"https://{label}")
        if not _SAFE_TARGET.match(target):
            target = f"https://{target}"
        shown = _styled(label) if match["label"] else escape(label)
        links.append(f'<a href="{escape(target, {chr(34): "&quot;"})}" color="{_LINK}">{shown}</a>')
        return f"\0{len(links) - 1}\0"

    return re.sub(r"\0(\d+)\0", lambda match: links[int(match[1])], _styled(_LINKS.sub(keep, text)))


def _paragraph(lines: list[str], style: ParagraphStyle, bullet: str | None = None) -> Paragraph:
    try:
        return Paragraph("<br/>".join(map(_inline, lines)), style, bulletText=bullet)
    except ValueError:  # Overlapping marks, such as **a *b** c*, are shown as written.
        return Paragraph("<br/>".join(map(escape, lines)), style, bulletText=bullet)


def _item(match: re.Match[str]) -> Paragraph:
    indent = 14 + 12 * min(len(match[1]) // 2, 3)
    style = ParagraphStyle("item", parent=_BODY, leftIndent=indent, bulletIndent=indent - 12, spaceAfter=2)
    return _paragraph([match[3]], style, match[2] if match[2][0].isdigit() else "•")


def _blocks(text: str) -> list[Flowable]:
    story: list[Flowable] = []
    lines: list[str] = []

    def flush() -> None:
        if lines:
            story.append(_paragraph(lines, _BODY))
            lines.clear()

    for line in text.splitlines():
        if not line.strip():
            flush()
        elif _RULE.match(line):
            flush()
            story.append(HRFlowable(width="100%", thickness=0.6, color=_LINE, spaceBefore=3, spaceAfter=6))
        elif heading := _HEADING.match(line):
            flush()
            story.append(_paragraph([heading[2]], _HEADINGS[min(len(heading[1]), 3)]))
        elif item := _ITEM.match(line):
            flush()
            story.append(_item(item))
        elif table := _TABLE_LINE.match(line):
            if not _TABLE_RULE.match(table[1]):
                lines.append("  |  ".join(cell.strip() for cell in table[1].split("|")))
        else:
            lines.append(line.strip().removeprefix("> "))
    flush()
    return story


def document_pdf(title: str, text: str) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, title=title, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm
    )
    document.build(_blocks(_printable(text)) or [Spacer(1, 1)])
    return buffer.getvalue()
