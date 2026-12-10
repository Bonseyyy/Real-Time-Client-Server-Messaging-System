"""
build_pdf.py: render docs/design_document.md into docs/design_document.pdf (Member 4).

    pip install reportlab
    python docs/build_pdf.py

Understands the small Markdown subset used by the design document: # / ## headings,
paragraphs, "* " bullets, pipe tables, ![caption](image.png), **bold** and `code`.
"""
import os
import re
import sys

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "design_document.md")
OUT = os.path.join(HERE, "design_document.pdf")

# A Unicode TTF font so ✓, →, × render (the built-in Helvetica lacks them).
FONT, BOLD, MONO = "Helvetica", "Helvetica-Bold", "Courier"
for regular, bold in (("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", None),
                      ("/Library/Fonts/Arial Unicode.ttf", None),
                      ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                       "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")):
    if os.path.exists(regular):
        pdfmetrics.registerFont(TTFont("Body", regular))
        bold_face = "Helvetica-Bold"          # Arial Unicode has no bold face
        if bold and os.path.exists(bold):
            pdfmetrics.registerFont(TTFont("BodyBold", bold)); bold_face = "BodyBold"
        pdfmetrics.registerFontFamily("Body", normal="Body", bold=bold_face, italic="Body", boldItalic=bold_face)
        FONT, BOLD = "Body", bold_face
        break

ss = getSampleStyleSheet()
BASE = ParagraphStyle("base", parent=ss["Normal"], fontName=FONT, fontSize=8.6, leading=11.2, spaceAfter=3)
TITLE = ParagraphStyle("title", parent=BASE, fontName=BOLD, fontSize=15, leading=18, spaceAfter=2)
SUB = ParagraphStyle("sub", parent=BASE, textColor=colors.HexColor("#555555"), spaceAfter=6)
H2 = ParagraphStyle("h2", parent=BASE, fontName=BOLD, fontSize=10.5, leading=13, spaceBefore=6, spaceAfter=3,
                    textColor=colors.HexColor("#1d3f8f"), keepWithNext=1)
CELL = ParagraphStyle("cell", parent=BASE, fontSize=7.6, leading=9.4, spaceAfter=0)
CAPTION = ParagraphStyle("cap", parent=BASE, fontSize=7.4, alignment=TA_CENTER, textColor=colors.HexColor("#555555"))


def inline(text):
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![*\w])\*(\w[^*]*?)\*(?![*\w])", r"<i>\1</i>", text)
    text = re.sub(r"`(.+?)`", rf'<font face="{MONO}" size="7.6">\1</font>', text)
    return text


def table(rows):
    data = [[Paragraph(("<b>%s</b>" if i == 0 else "%s") % inline(c), CELL) for c in r] for i, r in enumerate(rows)]
    ncol = len(rows[0])
    width = 180 * mm
    first = 0.30 if ncol > 2 else 0.4
    widths = [width * first] + [width * (1 - first) / (ncol - 1)] * (ncol - 1)
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eefb")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c4cbd8")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return [t, Spacer(1, 5)]


def build():
    lines = open(SRC, encoding="utf-8").read().splitlines()
    story, para, bullets, rows = [], [], [], []

    def flush():
        nonlocal para, bullets, rows
        if para:
            story.append(Paragraph(inline(" ".join(para)), BASE)); para = []
        if bullets:
            story.append(ListFlowable([ListItem(Paragraph(inline(b), BASE), leftIndent=10) for b in bullets],
                                      bulletType="bullet", start="•", leftIndent=10, bulletFontSize=7))
            bullets = []
        if rows:
            story.extend(table(rows)); rows = []

    first_para = True
    for line in lines:
        s = line.strip()
        if not s:
            flush(); continue
        if s.startswith("# "):
            flush(); story.append(Paragraph(inline(s[2:]), TITLE)); continue
        if s.startswith("## "):
            flush(); story.append(Paragraph(inline(s[3:]), H2)); continue
        m = re.match(r"!\[(.*)\]\((.*)\)", s)
        if m:
            flush()
            path = os.path.normpath(os.path.join(HERE, m.group(2)))
            if os.path.exists(path):
                img = Image(path)
                scale = (165 * mm) / img.imageWidth
                img.drawWidth, img.drawHeight = img.imageWidth * scale, img.imageHeight * scale
                story.extend([img, Paragraph(inline(m.group(1)), CAPTION)])
            continue
        if s.startswith("|"):
            if para or bullets:
                flush()
            cells = [c.strip() for c in s.strip("|").split("|")]
            if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                rows.append(cells)
            continue
        if s.startswith("* "):
            if para or rows:
                flush()
            bullets.append(s[2:]); continue
        if bullets and line.startswith("  "):
            bullets[-1] += " " + s; continue
        if first_para and story and len(story) == 1:
            story.append(Paragraph(inline(s), SUB)); first_para = False; continue
        para.append(s)
    flush()

    # keep every section heading on the same page as the block that follows it
    glued = []
    for item in story:
        if glued and isinstance(glued[-1], Paragraph) and glued[-1].style is H2:
            glued[-1] = KeepTogether([glued[-1], item])
        else:
            glued.append(item)
    story = glued

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(FONT, 7)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawRightString(A4[0] - 15 * mm, 9 * mm, f"Page {doc.page}")
        canvas.drawString(15 * mm, 9 * mm, "CSEN 503 · Real-Time Client-Server Messaging System")
        canvas.restoreState()

    doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=13 * mm, bottomMargin=15 * mm,
                            title="Real-Time Messaging System: Design Document")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print("wrote", OUT)


if __name__ == "__main__":
    if not os.path.exists(SRC):
        sys.exit("missing " + SRC)
    build()
