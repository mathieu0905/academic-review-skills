"""Editable systems figure. Requires python-pptx >= 1.0."""
from pathlib import Path
from pptx import Presentation
from pptx.util import Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE as S, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.xmlchemy import OxmlElement
from pptx.enum.dml import MSO_LINE_DASH_STYLE
import argparse
parser=argparse.ArgumentParser()
parser.add_argument('output',type=Path)
out=parser.parse_args().output
if out.exists(): raise FileExistsError(out)
out.parent.mkdir(parents=True,exist_ok=True)
p=Presentation()
def u(v):return Pt(v*.72)
p.slide_width,p.slide_height=u(900),u(225)
slide=p.slides.add_slide(p.slide_layouts[6])
ink='162934'; green='087962'; blue='DDF2FC'; light='EBF5F3'; gray='AAB9C0'; orange='C44C12'; white='FFFFFF'
rgb=RGBColor.from_string
def group(name):
 global g
 g=slide.shapes.add_group_shape();g.name=name
def shape(x,y,w,h,fill=white,edge=ink,kind=S.ROUNDED_RECTANGLE,lw=1.8):
 a=g.shapes.add_shape(kind,u(x),u(y),u(w),u(h))
 if kind==S.ROUNDED_RECTANGLE:a.adjustments[0]=min(.18,6/min(w,h))
 a.fill.solid();a.fill.fore_color.rgb=rgb(fill)
 if edge:a.line.color.rgb=rgb(edge);a.line.width=u(lw)
 else:a.line.fill.background()
 a.shadow.inherit=False
 return a
def text(x,y,w,h,s,size=18,color=ink,bold=True):
 a=g.shapes.add_textbox(u(x),u(y),u(w),u(h));a.name=s.replace('\n',' ')
 t=a.text_frame;t.auto_size=None;t.word_wrap=False;t.vertical_anchor=MSO_ANCHOR.MIDDLE
 t.margin_left=t.margin_right=t.margin_top=t.margin_bottom=0
 t.text=s
 for q in t.paragraphs:
  q.alignment=PP_ALIGN.CENTER;q.space_after=q.space_before=0
  q.font.name='Arial';q.font.size=u(size);q.font.bold=bold;q.font.color.rgb=rgb(color)
def line(*pts,c=ink,arrow=True,dash=False,lw=2):
 for i,((x,y),(X,Y)) in enumerate(zip(pts,pts[1:])):
  a=g.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,u(x),u(y),u(X),u(Y))
  a.line.color.rgb=rgb(c);a.line.width=u(lw)
  if dash:a.line.dash_style=MSO_LINE_DASH_STYLE.DASH
  if arrow and i==len(pts)-2:
   e=OxmlElement('a:tailEnd');e.set('type','triangle');a.line._get_or_add_ln().append(e)
def dot(x,y,r,fill,edge=None):shape(x-r,y-r,2*r,2*r,fill,edge,S.OVAL)
def box(name,x,y,w,h,s,fill=blue,size=18):
 group(name);shape(x,y,w,h,fill);text(x,y,w,h,s,size)
# Replace the example below with source-grounded nodes and routes.
group('Input and output paths')
for x in (153,394,656):
 line((x,76),(x+47,76))
line((87,45),(87,14),(548,14),(548,45))
group('Repair path')
line((548,107),(548,186),(297,186),(297,107),c=orange)
text(305,150,235,30,'Missing list item',19,orange)
box('Source',21,45,132,62,'Reference UI',light)
box('Editor',200,45,194,62,'Generate page')
box('Comparison',441,45,215,62,'Compare widgets')
box('Output',703,45,175,62,'Verified page',light)
text(655,37,48,26,'Pass',15,green)
for ref in slide._element.xpath('.//a:effectRef'):
 ref.set('idx','0')
for el in slide._element.xpath('.//p:spPr'):
 if not el.xpath('./a:effectLst'):
  el.append(OxmlElement('a:effectLst'))
p.save(out)
print(len(Presentation(out).slides[0].shapes),'groups')
