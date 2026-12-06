#!/usr/bin/env python3
"""Build the illustrated manuals from reviewed text and disposable-lab screenshots.
Requires reportlab and Pillow. python3 build.py --output-dir /path/to/outputs
"""
import argparse,json,re
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph,Table,TableStyle,Image,Spacer
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from PIL import Image as PILImage

ROOT=Path(__file__).resolve().parent
W,H=A4; M=44; CW=W-2*M
NAVY=colors.HexColor('#142d49'); BLUE=colors.HexColor('#1677ed'); MUTED=colors.HexColor('#5f7184'); LIGHT=colors.HexColor('#edf4fc')
for name,file in [('Body','DejaVuSans.ttf'),('Bold','DejaVuSans-Bold.ttf'),('Mono','DejaVuSansMono.ttf')]:
 pdfmetrics.registerFont(TTFont(name,'/usr/share/fonts/truetype/dejavu/'+file))
pdfmetrics.registerFontFamily('Body',normal='Body',bold='Bold',italic='Body',boldItalic='Bold')
def style(name='body',size=10.1):
 return ParagraphStyle(name,fontName='Body',fontSize=size,leading=size*1.42,textColor=NAVY,spaceAfter=7)
def para(text,size=10.1,bold=False,color=None):
 s=style(size=size)
 if bold:s.fontName='Bold'
 if color:s.textColor=color
 return Paragraph(escape(text).replace('\n','<br/>'),s)
def flows(page,imgmax):
 result=[para(page['lead'],11),Spacer(1,5)]
 if page.get('image'):
  path=ROOT/'screens'/(page['image']+'.jpg'); iw,ih=PILImage.open(path).size
  factor=min(CW/iw,imgmax/ih)
  result.extend([Image(str(path),iw*factor,ih*factor,hAlign='CENTER'),Spacer(1,5),para(page.get('caption','Disposable lab screenshot.'),8.3,color=MUTED),Spacer(1,5)])
 if page.get('table'):
  rows=[[para(c,8.8,bold=i==0,color=colors.white if i==0 else NAVY) for c in r] for i,r in enumerate(page['table'])]
  t=Table(rows,colWidths=[CW*.31,CW*.69],hAlign='LEFT')
  t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('ROWBACKGROUNDS',(0,1),(-1,-1),[LIGHT,colors.white]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),9),('RIGHTPADDING',(0,0),(-1,-1),9),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),5),('LINEBELOW',(0,0),(-1,-1),.3,colors.HexColor('#d9e3ef'))]))
  result.extend([t,Spacer(1,10)])
 for i,text in enumerate(page.get('steps',[]),1):
  result.append(para(f'{i:02d}  '+text))
 if page.get('code'):
  p=para(page['code'],8.2);p.style.fontName='Mono';p.style.leading=12
  box=Table([[p]],colWidths=[CW]);box.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),LIGHT),('BOX',(0,0),(-1,-1),.5,colors.HexColor('#cbddee')),('LEFTPADDING',(0,0),(-1,-1),12),('RIGHTPADDING',(0,0),(-1,-1),12),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10)]))
  result.extend([Spacer(1,4),box,Spacer(1,8)])
 if page.get('note'):
  result.extend([Spacer(1,3),para('KEEP IN MIND',8.1,True,BLUE),para(page['note'],9.2,color=MUTED)])
 return result

def height(items):return sum(f.wrap(CW,10000)[1]+getattr(f,'spaceAfter',0) for f in items)
def drawitems(c,items,y):
 for f in items:
  w,h=f.wrap(CW,10000)
  x=M+(CW-w)/2 if isinstance(f,Image) else M
  f.drawOn(c,x,y-h);y-=h+getattr(f,'spaceAfter',0)
 return y

def footer(c,m,p,total):
 c.setStrokeColor(colors.HexColor('#d5e1ec'));c.line(M,40,W-M,40)
 c.setFont('Body',7.7);c.setFillColor(MUTED);c.drawString(M,26,'MassPanel  |  Beta operator guides  |  6 December 2026')
 c.drawRightString(W-M,26,f'{p} / {total}')
 c.linkURL('https://github.com/demassimo/masspanel',(M,20,M+170,36),relative=0)

def build(m,out):
 path=out/(m['slug']+'.pdf');c=canvas.Canvas(str(path),pagesize=A4,pageCompression=1)
 c.setTitle('MassPanel - '+m['title']);c.setAuthor('MassPanel documentation');c.setSubject('Illustrated beta guide with real disposable-lab screenshots')
 total=len(m['pages'])+2
 c.setFillColor(NAVY);c.rect(0,H-268,W,268,fill=1,stroke=0)
 c.setFillColor(colors.HexColor('#6db4ff'));c.setFont('Bold',12);c.drawString(M,H-65,'MASSPANEL / ILLUSTRATED MANUAL')
 title=para(m['title'],31,True,colors.white);tw,th=title.wrap(CW,150);title.drawOn(c,M,H-106-th)
 c.setFont('Body',12);c.setFillColor(colors.white);c.drawString(M,H-210,m['subtitle'])
 p=ROOT/'screens'/(m['cover']+'.jpg');iw,ih=PILImage.open(p).size;scale=min(CW/iw,270/ih)
 c.drawImage(str(p),M+(CW-iw*scale)/2,H-300-ih*scale,width=iw*scale,height=ih*scale)
 drawitems(c,[para('Edition 1  /  6 December 2026',10.5,True),para('Real software screenshots. Synthetic accounts. Clear steps and current beta limitations.',11),para('Ubuntu 24.04 native beta. Other operating systems remain planning targets until full-stack acceptance passes.',10,color=MUTED)],H-600)
 footer(c,m,1,total);c.showPage()
 c.bookmarkPage('contents');c.addOutlineEntry('Contents','contents',0)
 c.setFillColor(BLUE);c.setFont('Bold',10);c.drawString(M,H-48,'START HERE')
 c.setFillColor(NAVY);c.setFont('Bold',24);c.drawString(M,H-83,'Contents')
 y=H-119
 for i,p in enumerate(m['pages']):
  c.setFont('Body',9.2 if len(m['pages'])>20 else 10.5);c.setFillColor(NAVY)
  c.drawString(M,y,f'{i+1:02d}   '+p['title']);c.drawRightString(W-M,y,str(i+3));c.linkRect('',f'chapter-{i}',(M,y-4,W-M,y+12),relative=0,thickness=0)
  y-=22 if len(m['pages'])>20 else 30
 footer(c,m,2,total);c.showPage()
 for i,p in enumerate(m['pages']):
  c.bookmarkPage(f'chapter-{i}');c.addOutlineEntry(p['title'],f'chapter-{i}',0)
  c.setFillColor(BLUE);c.setFont('Bold',9);c.drawString(M,H-42,f'{i+1:02d} / '+m['title'].upper())
  title=para(p['title'],22,True);w,h=title.wrap(CW,100);title.drawOn(c,M,H-61-h);y=H-72-h
  available=y-55
  for imgmax in (260,235,210,185,160):
   items=flows(p,imgmax)
   if height(items)<=available:break
  if height(items)>available:raise RuntimeError(f'Page overflow: {p["title"]}: {height(items):.1f}>{available:.1f}')
  end=drawitems(c,items,y)
  assert end>=55,(p['title'],end)
  footer(c,m,i+3,total);c.showPage()
 c.save()
 # Searchable, editable Markdown companion using the same reviewed text.
 md=['# MassPanel: '+m['title'],'','Edition 1, 6 December 2026. Beta candidate documentation.','']
 for p in m['pages']:
  md+=['## '+p['title'],'',p['lead'],'']
  if p.get('image'):md+=['!['+p.get('caption','Lab screenshot')+'](screens/'+p['image']+'.jpg)','','*'+p.get('caption','Lab screenshot')+'*','']
  if p.get('table'):
   md+=['| '+' | '.join(p['table'][0])+' |','| --- | --- |']+['| '+' | '.join(r)+' |' for r in p['table'][1:]]+['']
  md += [str(i+1)+'. '+s for i,s in enumerate(p.get('steps',[]))]+['']
  if p.get('code'):md+=['```text',p['code'],'```','']
  if p.get('note'):md+=['> '+p['note'],'']
 (ROOT/(m['slug']+'.md')).write_text('\n'.join(md))
 print(path,total)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--output-dir',required=True,type=Path);args=parser.parse_args();args.output_dir.mkdir(parents=True,exist_ok=True)
 for m in json.loads((ROOT/'manuals.json').read_text()):build(m,args.output_dir)
