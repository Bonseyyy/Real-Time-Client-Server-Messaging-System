"""Build both A4 PDFs from the small Markdown subset used in docs/."""
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph

HERE = Path(__file__).resolve().parent
W, H = A4
M = 42
WIDTH = W - 2*M
INK, TEAL, GRAY = "#142E48", "#006F68", "#455D73"


def design_report(target):
    fonts = Path("C:/Windows/Fonts")
    body, bold = "Helvetica", "Helvetica-Bold"
    if all((fonts / f"{f}.ttf").exists() for f in ("calibri", "calibrib")):
        body, bold = "calibri", "calibrib"
        for font in (body, bold):
            pdfmetrics.registerFont(TTFont(font, str(fonts / f"{font}.ttf")))

    pages = (HERE / "design_document.md").read_text(encoding="utf-8-sig").strip().split("\n---\n")
    c = Canvas(str(target), pagesize=A4)
    c.setTitle("Real-time chat on a local network | CSEN 503")
    margin = 49
    right = W - margin
    width = right - margin
    ink, accent, muted = "#252422", "#8C402B", "#595651"

    def label(x, y, value, font=body, color=ink, align_right=False, size=11):
        c.setFont(font, size)
        c.setFillColor(HexColor(color))
        draw = c.drawRightString if align_right else c.drawString
        draw(x, y, value)

    def rule(y):
        c.setStrokeColor(HexColor("#BFB9B0"))
        c.setLineWidth(.55)
        c.line(margin, y, right, y)

    for number, page in enumerate(pages, 1):
        title, *lines = page.splitlines()
        label(margin, H-58, title[2:], bold, ink, size=12)
        y = H-68
        in_table = False
        for line in lines:
            if line.startswith("|---"):
                continue
            if line.startswith("|"):
                cells = [s.strip() for s in line.strip("|").split("|")]
                parts = {3: (.21,.37,.42), 4: (.28,.24,.24,.24),
                         5: (.14,.17,.26,.17,.26)}[len(cells)]
                if not in_table:
                    rule(y)
                x = margin
                for i, (cell, part) in enumerate(zip(cells, parts)):
                    numeric = number == 3 and i > 0
                    font = body if in_table else bold
                    assert c.stringWidth(cell, font, 11) <= width*part-8, cell
                    label(x+width*part-4 if numeric else x+4, y-13, cell, font, ink, numeric)
                    x += width*part
                y -= 20
                if not in_table:
                    rule(y)
                in_table = True
                continue
            if in_table:
                rule(y)
                y -= 8
                in_table = False
            if line.startswith("## "):
                if number == 1 and line == "## Connecting the phones":
                    mid = W / 2
                    y -= 28
                    label(margin, y, "Phone A", bold)
                    label(mid-31, y, "Laptop server", bold)
                    label(right, y, "Phone B", bold, align_right=True)
                    for left, end, protocol in [(margin+54, mid-47, "WebSocket"),
                                                (mid+47, right-54, "REST + SSE")]:
                        label((left+end-c.stringWidth(protocol, body, 11))/2,
                              y+6, protocol, body, accent)
                        c.setStrokeColor(HexColor(accent))
                        c.setLineWidth(.85)
                        c.line(left, y-2, end, y-2)
                        for x, dx in [(left, 5), (end, -5)]:
                            for dy in (-3, 3):
                                c.line(x, y-2, x+dx, y-2+dy)
                    y -= 20
                y -= 20
                label(margin, y, line[3:], bold, accent, size=12)
                y -= 6
            elif line:
                pad = 14 if line.startswith("- ") else 0
                if pad:
                    label(margin+2, y-11, "•", body, accent)
                style = ParagraphStyle("text", fontName=body, fontSize=12,
                                       leading=14.6, textColor=HexColor(ink))
                p = Paragraph(escape(line.removeprefix("- ")), style)
                y -= p.wrap(width-pad, H)[1]
                p.drawOn(c, margin+pad, y)
                y -= 5
        assert y >= 52, f"Page {number} exceeds the text area"
        label(right, 29, str(number), body, muted, True)
        c.showPage()
    c.save()


def render(name, target, label):
    if name == "design_document":
        return design_report(target)
    pages = (HERE / (name+".md")).read_text(encoding="utf8").strip().split("\n---\n")
    target.parent.mkdir(parents=True, exist_ok=True)
    c = Canvas(str(target), pagesize=A4)
    c.setTitle(label + " | CSEN 503")

    def line(x, y, text, color=INK, bold=False, size=11):
        c.setFillColor(HexColor(color))
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(x, y, text)

    def box(x, y, width, height, color):
        c.setFillColor(HexColor(color))
        c.rect(x, y, width, height, fill=1, stroke=0)

    for number, page in enumerate(pages, 1):
        lines = page.splitlines()
        box(M, H-37, 23, 5, TEAL)
        line(M+32, H-39, "CSEN 503    /    WINTER 2026", TEAL, True)
        line(W-M-126, H-39, label.upper(), GRAY, True)
        box(M, H-83, WIDTH, 30, INK)
        line(M+12, H-72, lines[0][2:].upper(), "#FFFFFF", True, 12)
        y = H-96
        for item in lines[1:]:
            if item.startswith("## "):
                y -= 21
                line(M, y, item[3:], TEAL, True, 12)
                y -= 8
            elif item.startswith("|"):
                if item.startswith("|---"):
                    continue
                cells = [v.strip() for v in item.strip("|").split("|")]
                header = not table
                table += 1
                fractions = {3:[.24,.37,.39], 4:[.28,.24,.24,.24], 5:[.16,.21,.21,.21,.21]}
                x = M
                y -= 21
                box(M,y,WIDTH,21, "#D3EAE7" if header else ("#F0F4F8" if table%2==0 else "#FAFBFC"))
                for cell, part in zip(cells, fractions[len(cells)]):
                    line(x+7,y+6,cell,INK,header)
                    assert c.stringWidth(cell, c._fontname, 11) < WIDTH*part-10, cell
                    x += WIDTH*part
                continue
            elif item:
                bullet = item.startswith("- ")
                pad = 15 if bullet else 0
                if bullet:
                    box(M+1,y-8,5,5,TEAL)
                style = ParagraphStyle("body", fontName="Helvetica", fontSize=11,
                                       leading=13.3, textColor=HexColor(INK if bullet else GRAY))
                para = Paragraph(escape(item[2:] if bullet else item), style)
                y -= para.wrap(WIDTH-pad, H)[1]
                para.drawOn(c,M+pad,y)
                y -= 5
            table = 0
        print(name,number,round(y))
        assert y >= 52
        box(M,43,WIDTH,1,"#BCD0D9")
        line(M,25,"LAN CHAT     /     13 DEC 2026",GRAY,True)
        line(W-M-46,25,f"{number:02}  /  {len(pages):02}", TEAL, True)
        c.showPage()
    c.save()


if __name__ == "__main__":
    render("design_document", HERE / "design_document.pdf", "Design report")
    render("member_summary", HERE.parent / "output/pdf/member_summary.pdf", "Revision summary")
