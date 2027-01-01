"""Render the course template's hierarchy and typography from verified report text."""
from pathlib import Path
import re
import sys
from xml.sax.saxutils import escape
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.cache/pdf-runtime'))
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER,TA_JUSTIFY
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,KeepTogether,PageBreak,Preformatted
from reportlab.graphics.shapes import Drawing,Rect,String,Line,Polygon
from PIL import Image as PILImage

OUT=ROOT/'submission'
NAME='SX2608024-郑艺聪-05-Software-Engineering'
BODY=ROOT/'docs/TECHNICAL_REPORT_BODY.md'


def main():
    pdfmetrics.registerFont(TTFont('Song','C:/Windows/Fonts/simsun.ttc',subfontIndex=0))
    pdfmetrics.registerFont(TTFont('Hei','C:/Windows/Fonts/simhei.ttf'))
    pdfmetrics.registerFontFamily('Song',normal='Song',bold='Hei',italic='Song',boldItalic='Hei')
    styles={
      'body':ParagraphStyle('body',fontName='Song',fontSize=11,leading=18,firstLineIndent=22,spaceAfter=7,wordWrap='CJK',alignment=TA_JUSTIFY),
      'abstract':ParagraphStyle('abstract',fontName='Song',fontSize=10.5,leading=17,spaceAfter=9,wordWrap='CJK'),
      'h1':ParagraphStyle('h1',fontName='Hei',fontSize=13.5,leading=21,spaceBefore=15,spaceAfter=8,keepWithNext=True),
      'h2':ParagraphStyle('h2',fontName='Song',fontSize=12,leading=19,spaceBefore=10,spaceAfter=6,keepWithNext=True),
      'h3':ParagraphStyle('h3',fontName='Song',fontSize=11.5,leading=18,spaceBefore=8,spaceAfter=6,keepWithNext=True),
      'caption':ParagraphStyle('caption',fontName='Song',fontSize=9.5,leading=14,alignment=TA_CENTER,spaceBefore=5,spaceAfter=10,wordWrap='CJK'),
      'cell':ParagraphStyle('cell',fontName='Song',fontSize=9,leading=13,wordWrap='CJK'),
      'reference':ParagraphStyle('reference',fontName='Song',fontSize=9,leading=14,spaceAfter=7,wordWrap='CJK'),
      'code':ParagraphStyle('code',fontName='Song',fontSize=9,leading=13,leftIndent=12,spaceBefore=5,spaceAfter=9),
      'title':ParagraphStyle('title',fontName='Hei',fontSize=19,leading=28,alignment=TA_CENTER),
      'subtitle':ParagraphStyle('subtitle',fontName='Song',fontSize=15,leading=25,alignment=TA_CENTER),
      'author':ParagraphStyle('author',fontName='Song',fontSize=11,leading=18,alignment=TA_CENTER)}
    def p(text,style='body'): return Paragraph(escape(text),styles[style])
    story=[Spacer(1,32)]
    seal=Image(str(OUT/'SX2608024-assets/template-seal.png'),width=76,height=76)
    title=Paragraph('《大模型原理与技术》写作报告',styles['title'])
    sub=Paragraph('第05部分：智能软件工程',styles['subtitle'])
    header=Table([[seal,[title,Spacer(1,5),sub]]],colWidths=[85,425])
    header.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),0)]))
    story += [header,Spacer(1,16),p('面向PDE数值方法的AI软件开发助手','author'),Spacer(1,12),
              p('郑艺聪，SX2608024','author'),p('南京航空航天大学 数学学院','author'),
              p('邮箱：SX2608024@nuaa.edu.com　手机：18503990728','author'),p('首版 2026.12.11　第五次迭代 v0.8','author'),Spacer(1,20)]
    body=BODY.read_text(encoding='utf-8')
    mdheader='# 《大模型原理与技术》写作报告\n\n第05部分：智能软件工程\n\n**面向PDE数值方法的AI软件开发助手**\n\n郑艺聪，SX2608024\n\n南京航空航天大学 数学学院\n\n邮箱：SX2608024@nuaa.edu.com　手机：18503990728\n\n首版 2026.12.11　第五次迭代 v0.8\n\n'
    (OUT/(NAME+'.md')).write_text(mdheader+body,encoding='utf-8')
    lines=body.splitlines(); i=0; references=False; caption=None
    while i<len(lines):
        line=lines[i].strip()
        if not line: i+=1; continue
        if line=='## 摘要':
            i+=1
            while not lines[i].strip(): i+=1
            story.append(Paragraph('<b>摘　要：</b>'+escape(lines[i]),styles['abstract'])); i+=1; continue
        if line.startswith('关键词：'): story.append(p(line,'abstract')); i+=1; continue
        if line.startswith('## '):
            title=line[3:]; references=title=='参考文献'
            if title=='参考文献': story.append(PageBreak())
            story.append(p(title,'h1')); i+=1; continue
        if line.startswith('### '):
            if line.startswith(('### 4.4 ', '### 4.5 ', '### 4.6 ', '### 4.7 ', '### 4.8 ')): story.append(PageBreak())
            story.append(p(line[4:],'h2')); i+=1; continue
        if line.startswith('#### '):
            if line.startswith(('#### 4.3.', '#### 4.7.2 ')): story.append(PageBreak())
            story.append(p(line[5:],'h3')); i+=1; continue
        if line.startswith('```'):
            kind=line[3:]; i+=1; code=[]
            while i<len(lines) and not lines[i].startswith('```'):
                code.append(lines[i]); i+=1
            i+=1
            if kind=='mermaid':
                d=Drawing(510,100)
                labels=['需求与规格','模型生成','执行与验证','报告与证据']
                for j,label in enumerate(labels):
                    x=4+j*128
                    d.add(Rect(x,42,116,36,strokeWidth=.7,fillColor=None))
                    d.add(String(x+58,56,label,fontName='Song',fontSize=10,textAnchor='middle'))
                    if j<3:
                        d.add(Line(x+116,60,x+128,60,strokeWidth=.7))
                        d.add(Polygon([x+128,60,x+123,63,x+123,57],fillColor=None))
                d.add(Line(318,42,318,16,strokeWidth=.7));d.add(Line(318,16,190,16,strokeWidth=.7));d.add(Line(190,16,190,42,strokeWidth=.7))
                d.add(String(250,3,'可见失败诊断与反馈，保留探针仅计分',fontName='Song',fontSize=9,textAnchor='middle'))
                story.append(d)
            else: story.append(Preformatted('\n'.join(code),styles['code']))
            continue
        if line.startswith('图2.1'): story.append(p(line,'caption')); i+=1; continue
        if re.match(r'表\d',line): caption=line; i+=1; continue
        if line.startswith('|'):
            rows=[]
            while i<len(lines) and lines[i].strip().startswith('|'):
                cells=[s.strip() for s in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r'[:\- ]+',s) for s in cells): rows.append(cells)
                i+=1
            width={3:[118,206,188],6:[155,70,70,80,64,73]}.get(len(rows[0]),[512/len(rows[0])]*len(rows[0]))
            data=[[Paragraph(escape(s),styles['cell']) for s in row] for row in rows]
            table=Table(data,colWidths=width,repeatRows=1,hAlign='CENTER')
            table.setStyle(TableStyle([('LINEABOVE',(0,0),(-1,0),.9,'black'),('LINEBELOW',(0,0),(-1,0),.5,'black'),('LINEBELOW',(0,-1),(-1,-1),.9,'black'),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
            if caption: story.append(KeepTogether([p(caption,'caption'),table])); caption=None
            else: story.append(table)
            story.append(Spacer(1,10)); continue
        if line.startswith('!['):
            images=[]
            while i<len(lines):
                candidate=lines[i].strip()
                if not candidate: i+=1; continue
                match=re.fullmatch(r'!\[(.*?)\]\((.*?)\)',candidate)
                if not match: break
                images.append(match.groups()); i+=1
            for j,(label,path) in enumerate(images):
                if j>0 and j%2==0: story.append(PageBreak())
                file=OUT/path
                with PILImage.open(file) as image: w,h=image.size
                width = 492 if path.endswith('poisson-v06.png') or '/v08-' in path else 380
                image=Image(str(file),width=width,height=width*h/w)
                story.append(KeepTogether([image,p(label,'caption')]))
            continue
        style='reference' if references else 'body'
        story.append(p(line,style)); i+=1
    def footer(canvas,doc):
        canvas.saveState(); canvas.setFont('Song',9)
        if doc.page==1: canvas.drawCentredString(306,23,str(doc.page))
        else: canvas.drawRightString(562,768,str(doc.page))
        canvas.restoreState()
    pdf=OUT/(NAME+'.pdf')
    doc=SimpleDocTemplate(str(pdf),pagesize=(612,792),leftMargin=49,rightMargin=49,topMargin=43,bottomMargin=42,
                          title='面向PDE数值方法的AI软件开发助手',author='郑艺聪',subject='大模型原理与技术：方向05阶段技术报告')
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    print(pdf)


if __name__=='__main__': main()
