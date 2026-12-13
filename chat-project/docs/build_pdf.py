"""Build both A4 PDFs from the small Markdown subset used in docs/."""
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

HERE = Path(__file__).resolve().parent
W, H = A4
M = 42
WIDTH = W - 2*M
INK, TEAL, GRAY = "#142E48", "#006F68", "#455D73"


def render(name, target, label):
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
