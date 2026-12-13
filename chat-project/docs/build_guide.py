"""Rebuild the study guide with ReportLab using Windows Calibri fonts."""
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph

here = Path(__file__).resolve().parent
out = here.parent / 'output/pdf/chat_project_guide.pdf'
out.parent.mkdir(exist_ok=True, parents=True)
for font, stem in [('C','calibri'), ('B','calibrib'), ('M','consola')]:
    pdfmetrics.registerFont(TTFont(font, 'C:/Windows/Fonts/'+stem+'.ttf'))
W,H=A4
L=40
D=W-2*L
ink='#122C46'
teal='#00756E'
blue='#3459A2'
muted='#486079'
light='#E6F4F1'
c=Canvas(str(out),pagesize=A4)
c.setTitle('LAN Chat | How the project works and why')
c.setAuthor('CSEN 503 | Project study guide')


def box(x,y,w,h,col):
    c.setFillColor(HexColor(col))
    c.rect(x,H-y-h,w,h,fill=1,stroke=0)


def text(x,y,s,size=11,font='B',color=ink,right=False):
    c.setFillColor(HexColor(color))
    c.setFont(font,size)
    (c.drawRightString if right else c.drawString)(x,H-y,s)


def paragraph(s,w,size=12,font='C',color=ink):
    p=Paragraph(escape(s),ParagraphStyle('p',fontName=font,fontSize=size,
                textColor=HexColor(color),leading=size*1.20))
    p.wrap(w,900)
    return p


def block(lines,scale,draw):
    y=131
    first=True
    mode=''
    for row in lines:
        kind=row[0]
        if kind=='#':
            y+=6*scale
            if draw:
                text(L,y+13*scale,row[1:],15*scale,'B',teal)
            y+=21*scale
        elif kind=='|':
            cells=row[1:].split('|')
            head=mode!='|'
            if head:
                widths={2:[.28,.72],3:[.24,.38,.38],5:[.22,.20,.18,.20,.20]}[len(cells)]
                if cells[0] in ['Pages','Time','Stage','Step']:
                    widths=[.17,.415,.415]
                if cells[0]=='Action':
                    widths=[.18,.40,.42]
                idx=0
            ps=[paragraph(s,frac*D-14,11.45*scale,'B' if head or not j else 'C',
                   '#FFFFFF' if head else ink) for j,(frac,s) in enumerate(zip(widths,cells))]
            h=max(p.height for p in ps)+10*scale
            if draw:
                box(L,y,D,h,ink if head else ('#EFF3F8' if idx%2 else '#F8FAFC'))
                x=L
                for frac,p in zip(widths,ps):
                    p.drawOn(c,x+7,H-y-p.height-5*scale)
                    x+=frac*D
            y+=h
            idx+=1
        elif kind=='>':
            h=15*scale
            if draw:
                box(L,y,D,h+.3,ink)
                assert c.stringWidth(row[1:],'M',10.7*scale)<D-18
                text(L+9,y+11.5*scale,row[1:],10.7*scale,'M','#FFFFFF')
            y+=h
        elif kind=='@':
            if draw:
                for i,label in enumerate(row[1:].split('|')):
                    x=L+i*134
                    box(x,y,113,37,light if i!=2 else teal)
                    text(x+10,y+23,label,12,'B',ink if i!=2 else '#FFFFFF')
                    if i<3:
                        text(x+116,y+24,'>',15,'B',teal)
            y+=45
        elif kind=='%':
            label,a,b=row[1:].split('|')
            if mode!='%':
                if draw:
                    text(L,y+11,'Mean delivery (ms)',11*scale,'B',muted)
                    text(L+176,y+11,'Direct to one',11*scale,'B',blue)
                    text(L+304,y+11,'Group to three',11*scale,'B',teal)
                y+=17*scale
            if draw:
                text(L,y+16*scale,label,11.5*scale)
                for j,(num,col) in enumerate([(a,blue),(b,teal)]):
                    w=float(num)*4.7
                    box(L+102,y+j*13*scale,w,10*scale,col)
                    text(L+109+w,y+(9+j*13)*scale,num,10.6*scale,'B',col)
            y+=30*scale
        else:
            if mode in ('|','>','%'):
                y+=8*scale
            special=kind=='!'
            pad=13 if special else 0
            p=paragraph(row[1:] if special else row,D-pad*2,
                        (13.7 if first else 12.15)*scale,'B' if special else 'C',muted if first else ink)
            if special:
                y+=4
                if draw:
                    box(L,y,D,p.height+18,light)
                    box(L,y,3,p.height+18,teal)
                y+=9
            if draw:
                p.drawOn(c,L+pad,H-y-p.height)
            y+=p.height+(9 if special else 0)+8*scale
            first=False
        mode=kind
    return y


pages=(here/'project_guide.txt').read_text(encoding='utf8').strip().split('\n~\n')
for n,page in enumerate(pages,1):
    meta,*rows=page.splitlines()
    section,title,ref=meta.split('|')
    c.bookmarkPage(str(n))
    c.addOutlineEntry(title,str(n))
    box(L,28,26,5,teal)
    text(L+34,35,'LAN CHAT    /    CSEN 503',11,'B',ink)
    text(W-L,35,section.upper(),11,'B',teal,True)
    text(L,80,title,min(29,29*D/pdfmetrics.stringWidth(title,'B',29)))
    text(L,104,ref,10.7,'C',muted)
    box(L,116,D,1,'#CADBE2')
    scale=1.11
    while block(rows,scale,False)>783:
        scale-=.01
    end=block(rows,scale,True)
    print(n,round(scale,2),round(end))
    box(L,796,D,1,'#CADBE2')
    text(L,815,'PROJECT STUDY GUIDE     /     WINTER 2026',10,'B',muted)
    text(W-L,815,f'{n:02}    /    {len(pages):02}',11,'B',teal,True)
    c.showPage()
c.save()
