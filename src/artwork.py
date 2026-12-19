"""Publication-ready Chinese charts and two-panel tables. ReportLab draws native vectors."""
from pathlib import Path
from io import BytesIO
import json, os, math
import numpy as np
import pandas as pd
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
import pymupdf
from prepare import DIAG, ROOT, SRC

OUT=ROOT/'output'
TAB=OUT/'tables'
FIG=OUT/'figures'
PDF=OUT/'pdf'
REF=ROOT/'data/reference'
for i in [TAB,FIG,PDF]:i.mkdir(exist_ok=True,parents=True)
C='#172A3B'; GREY='#506475'; MUTED='#667786'; RULE='#C1CED3'; LINE='#DFE6E8'
BLUE='#006D70'; RUST='#A34F29'; PALE='#ECF5F4'; FAINT='#F2F5F6'; PAPER='#FFFFFF'
DARK='#161B1D'; DOT='#888E90'
F='Body'; B='Strong'; S='Serif'; SB='SerifStrong'; NUM='Digits'; NB='DigitsBold'

PORTABLE = os.environ.get('PORTABLE_FONTS') == '1' or not Path('/System/Library/Fonts/Supplemental/Songti.ttc').is_file()
def register_fonts():
    mac=Path('/System/Library/Fonts')
    if PORTABLE:
        # An embedded TrueType fallback is available on all platforms via PyMuPDF.
        # Read it in memory, without installing system fonts or opening URLs.
        from matplotlib import get_data_path
        f=pymupdf.Font('china-s').buffer
        for name in (F,B,S,SB):
            pm.registerFont(TTFont(name,BytesIO(f)))
        for name,bold in [(NUM,False),(NB,True)]:
            latin=Path(get_data_path())/'fonts/ttf'/('STIXGeneralBol.ttf' if bold else 'STIXGeneral.ttf')
            pm.registerFont(TTFont(name,str(latin)))
        return
    alternatives={
        F:('STHeiti Light.ttc',1),B:('STHeiti Medium.ttc',1),
        S:('Supplemental/Songti.ttc',6),SB:('Supplemental/Songti.ttc',1)}
    for name,(system,idx) in alternatives.items():
        face=TTFont(name,str(mac/system),subfontIndex=idx)
        pm.registerFont(face)
    for name,bold in [(NUM,False),(NB,True)]:
        pm.registerFont(TTFont(name,str(mac/'Supplemental'/('Times New Roman'+(' Bold' if bold else '')+'.ttf'))))
register_fonts()

def data():
    class Series: pass
    d=Series()
    d.q=pd.read_csv(TAB/'figure1_points.csv')
    d.l=pd.read_csv(TAB/'figure1_curves.csv')
    d.ref=pd.read_csv(REF/'table1.csv').set_index('col')
    d.stats=json.loads((TAB/'summary.json').read_text())
    d.cases=pd.read_csv(DIAG/'cases.csv')
    d.fixed=d.cases.query('case=="base" and rule=="fixed"').set_index('col')
    d.auto=d.cases.query('case=="base" and rule=="mserd"').set_index('col')
    d.third=d.cases.query('col==3 and rule=="fixed"').set_index('case')
    d.mom=pd.read_csv(DIAG/'moments.csv').set_index('case')
    d.paired=pd.read_csv(DIAG/'denominator_paired.csv')
    assert d.stats['denominator']=='tradable' and d.fixed.den.eq('tradable').all()
    d.loo=pd.read_csv(DIAG/'omit_one_period.csv')
    return d

def nfmt(v,d=4):
    return f'{v:.{d}f}'.replace('-', '−')
def stars(z):
    return '***' if abs(z)>=2.575829304 else '**' if abs(z)>=1.959963985 else '*' if abs(z)>=1.644853627 else ''

def start(size,title):
    buf=BytesIO()
    c=canvas.Canvas(buf,pagesize=size,pageCompression=1,invariant=1)
    c.setTitle(title)
    c.setAuthor('金融论文复现项目')
    c.setCreator('Python · ReportLab')
    c.W,c.H=size
    c.setLineJoin(1);c.setLineCap(0)
    return buf,c

def hcolor(co):return HexColor(co)
def measure(t,font,size):return pm.stringWidth(str(t),font,size)
def txt(c,x,y,s,size=10,font=F,color=C,where='left',maxw=None):
    t=str(s)
    if PORTABLE and font not in (NUM,NB):t=t.replace('−','-')
    w=measure(t,font,size)
    if maxw is not None and w>maxw+.1:
        if w>maxw*1.13: raise ValueError(f'Text overflow ({w:.1f} > {maxw:.1f}) {t}')
        size*=maxw/w;w=maxw
    if where=='center':x-=w/2
    if where=='right':x-=w
    if x<-.05 or x+w>c.W+.05 or y<0 or y>c.H:raise ValueError(f'Off page {t}, {(x,y,w)}')
    c.setFont(font,size);c.setFillColor(hcolor(color));c.drawString(x,c.H-y,t)
    if os.getenv('SAVE_CHARS'): USED.update(t)
    return w
USED=set()

def line(c,x1,y1,x2,y2,color=RULE,lw=.5,dash=None):
    c.setStrokeColor(hcolor(color)); c.setLineWidth(lw)
    if dash is not None: c.setDash(dash)
    c.line(x1,c.H-y1,x2,c.H-y2)
    if dash is not None: c.setDash()
def box(c,x,y,w,h,bg):
    c.setFillColor(hcolor(bg));c.rect(x,c.H-y-h,w,h,stroke=0,fill=1)
def dot(c,x,y,r,col,open_=False):
    c.setStrokeColor(hcolor(col));c.setLineWidth(.85)
    c.setFillColor(hcolor(PAPER if open_ else col))
    c.circle(x,c.H-y,r,stroke=int(open_),fill=1)
def curve(c,xs,ys,color,lw=1.1):
    path=c.beginPath()
    path.moveTo(xs[0],c.H-ys[0])
    for x,y in zip(xs[1:],ys[1:]):path.lineTo(x,c.H-y)
    c.setStrokeColor(hcolor(color));c.setLineWidth(lw)
    c.drawPath(path,stroke=1,fill=0)
def link(c,x,y,text,url,size=9,font=F,color=BLUE):
    w=txt(c,x,y,text,size,font,color)
    c.linkURL(url,(x,c.H-y-3,x+w,c.H-y+size+1),relative=0,thickness=0)
    return w

def axis(c,x,y,w,h,d,keys=('base',),scale=1):
    """All coordinates are from the top left. The figure mirrors x=300-rank."""
    comp=len(keys)>1
    orig=keys[0]=='paper'
    X0=x+56*scale;X1=x+w-15*scale;Y0=y+7*scale;Y1=y+h-36*scale
    if comp and 'total' in keys:low,high,ticks=.78,3.05,[1,1.5,2,2.5,3]
    elif comp:low,high,ticks=1.10,3.04,[1.2,1.6,2,2.4,2.8]
    elif orig: low,high,ticks=1.46,3.045,[1.5,2,2.5,3]
    elif keys[0]=='base':low,high,ticks=1.14,2.055,[1.2,1.4,1.6,1.8,2]
    else:low,high,ticks=1.93,3.48,[2,2.5,3,3.4]
    X=lambda v:X0+(v+103)/206*(X1-X0)
    Y=lambda v:Y1-(v-low)/(high-low)*(Y1-Y0)
    for v in ticks:
        line(c,X0,Y(v),X1,Y(v),LINE,.45*scale,[2.1*scale,3*scale])
        line(c,X0-3.1*scale,Y(v),X0,Y(v),DARK,.5*scale)
        txt(c,X0-6*scale,Y(v)+3.5*scale,f'{v:g}',10*scale,NUM,DARK,'right')
    for v in [-100,-50,0,50,100]:
        if v:line(c,X(v),Y0,X(v),Y1,'#E8ECED',.42*scale,[2.1*scale,3*scale])
        line(c,X(v),Y1,X(v),Y1+3.1*scale,DARK,.5*scale)
        txt(c,X(v),Y1+14*scale,str(v).replace('-','−'),10*scale,NUM,DARK,'center')
    line(c,X0,Y0,X0,Y1,DARK,.65*scale);line(c,X0,Y1,X1,Y1,DARK,.65*scale)
    line(c,X(0),Y0,X(0),Y1,'#333E41',.8*scale,[5.6*scale,3.8*scale])
    for k in keys:
        color=RUST if k=='paper' else GREY if k=='total' else BLUE
        dotcolor=color if comp else DOT
        pointname='paper_y' if k=='paper' else k
        pxs='paper_x' if k=='paper' else 'x'
        for xx,yy in zip(d.q[pxs],d.q[pointname]):
            assert low<yy<high
            dot(c,X(xx),Y(yy),2.15*scale,dotcolor,open_=comp and k=='paper')
        for _,z in d.l.groupby('side'):
            assert low<=z[k].min() and z[k].max()<=high
            if k=='total':c.setDash([3.8,2.6])
            curve(c,X(z.x.to_numpy()),Y(z[k].to_numpy()),color if comp else DARK,1.1*scale)
            if k=='total':c.setDash()
    txt(c,(X0+X1)/2,Y1+31*scale,'市值排名与断点的距离',11*scale,S,DARK,'center')
    c.saveState()
    c.translate(x+15*scale,c.H-(Y0+Y1)/2); c.rotate(90)
    c.setFont(S,10.8*scale);c.setFillColor(hcolor(DARK));t='指数基金持股占比（%）'
    c.drawCentredString(0,0,t)
    USED.update(t)
    c.restoreState()

def estimate(c,x,y,v,z,size=11,color=C,wide=False):
    txt(c,x,y,nfmt(v),size,NB if wide else NUM,color,'center')
    text=stars(z)
    if text:
        txt(c,x+measure(nfmt(v),NB if wide else NUM,size)/2+1,y-3.5,text,size*.64,NB,color)

def journal_table(c,x,y,w,d,row=18,fs=10.6):
    """Match panel order, labels and stars. Only the reconstructed estimates are shown."""
    xs=[x+w*i for i in [.15,.408,.643,.874]]
    def cells(v,dy,font=F,col=DARK,sz=fs):
        for k,s in enumerate(v):txt(c,xs[k],dy,s,sz,font,col,'center')
    for panel in ['A','B']:
        line(c,x,y,x+w,y,DARK,.85)
        label='CSI300' if panel=='A' else 'Holding%'
        txt(c,xs[0],y+row*1.15,'Panel '+panel,fs+1,NB,DARK,'center')
        for i in range(1,4):
            txt(c,xs[i],y+row*.74,label,fs+.2,NB,DARK,'center')
            txt(c,xs[i],y+row*1.62,f'（{i}）',fs-.3,S,DARK,'center')
        y+=row*1.96
        line(c,x,y,x+w,y,DARK,.48)
        txt(c,xs[0],y+row*.87,'T' if panel=='A' else 'CSI300',fs+.5,NUM,DARK,'center')
        for i in range(1,4):
            v=d.fixed.loc[i,panel];z=d.fixed.loc[i,panel+'_z']
            estimate(c,xs[i],y+row*.87,v,z,fs+.5,DARK)
            txt(c,xs[i],y+row*1.83,'('+nfmt(z)+')',fs,NUM,DARK,'center')
        y+=row*2.12
        for lab,items in [('带宽',[f'{v:.3f}' for v in d.fixed.h]),
                          ('控制变量',['No','Yes','Yes']),('时间固定效应',['No','No','Yes']),
                          ('样本量',['3000']*3)]:
            txt(c,xs[0],y+.75*row,lab,fs,S,DARK,'center')
            for i,val in enumerate(items):txt(c,xs[i+1],y+.75*row,val,fs+.15,NUM,DARK,'center')
            y+=row
        y+=row*.22
    line(c,x,y,x+w,y,DARK,.85)
    return y

def export_image(buf,c,name,dpi=300):
    c.showPage();c.save()
    with pymupdf.open(stream=buf.getvalue(),filetype='pdf') as doc:
        pg=doc[0]
        pg.get_pixmap(dpi=dpi,alpha=False).save(str(FIG/(name+'.png')))
        # Preserve typesetting and paths without requiring locally installed fonts.
        (FIG/(name+'.svg')).write_text(pg.get_svg_image(text_as_path=True),encoding='utf-8')
    print('Wrote',name,flush=True)

def make_images(d):
    for key,fn,tag in [
        ('base','figure1','公开数据复算'),
        ('paper','figure1_published','原图数字化重绘'),
        ('repeat_base','figure1_class_audit','份额重复计入实验')]:
        title='图 1    纳入沪深 300 对指数基金持有比例的影响'
        buf,c=start((578,329),title+' · '+tag)
        axis(c,13,9,547,259,d,(key,),scale=1.11)
        txt(c,289,293,title,13,SB,DARK,'center')
        foot={
          'base':'分母为报告期末流通 A 股股数。2013 年 12 月至 2020 年 12 月，共 15 期。每点 150 条观测，两侧分别拟合三次曲线。',
          'paper':'原图数字化重绘    /    据《金融研究》2026 年第 2 期第 194 页读图，仅供核对，不代表独立实证结果。',
          'repeat_base':'诊断试验    /    分母为流通 A 股股数，同一组合按关联份额代码重复计入，不能解释为实际持股比例。'}[key]
        txt(c,289,315,foot,8.2,F,RUST if key!='base' else GREY,'center',546)
        export_image(buf,c,fn)
    buf,c=start((578,384),'图 1 · 公开数据与原图对照')
    txt(c,26,30,'图 1    公开数据与论文图形对照',15,B)
    for tag,color,open_,x in [('流通 A 股口径',BLUE,False,31),('原图数字化',RUST,True,170)]:
        line(c,x,53,x+18,53,color,1.1);dot(c,x+9,53,2.5,color,open_)
        txt(c,x+25,56,tag,9,F,color)
    axis(c,15,68,540,262,d,('paper','base'),1.06)
    line(c,26,343,552,343)
    txt(c,26,363,'两侧拟合值之差（左减右）',9.5,F,GREY)
    txt(c,181,363,f"公开数据  {d.stats['jump']:.4f} 个百分点",9.5,B,BLUE)
    txt(c,377,363,f"原图约  {d.stats['paper_jump']:.3f} 个百分点",9.5,B,RUST)
    export_image(buf,c,'figure1_comparison')
    buf,c=start((578,416),'图 1 · 同一批股票的两种持股分母')
    txt(c,26,30,'图 1    固定同一批股票，只改变持股分母',14.8,B)
    txt(c,551,30,'3,000 条观测    /    15 期',8.6,F,GREY,'right')
    for tag,color,x in [('流通 A 股股本',BLUE,31),('公司总股本',GREY,192),('原图数字化读数',RUST,350)]:
        line(c,x,53,x+21,53,color,1.2,[3.8,2.6] if color==GREY else None)
        dot(c,x+10.5,53,2.35,color,open_=color==RUST)
        txt(c,x+27,56,tag,9.3,F,color)
    axis(c,15,68,540,262,d,('paper','total','base'),1.06)
    line(c,26,342,552,342)
    txt(c,26,363,'断点落差（百分点）',9.6,F,GREY)
    txt(c,146,363,f'流通 A 股  {d.mom.loc["base","jump"]:.4f}',9.8,B,BLUE)
    txt(c,287,363,f'总股本  {d.mom.loc["total","jump"]:.4f}',9.8,B,GREY)
    txt(c,412,363,f'原图约  {d.stats["paper_jump"]:.3f}',9.8,B,RUST)
    txt(c,26,382,'落差为两侧拟合值之差（左减右）。两次复算保持股票、持股数、排名与拟合方法相同。',8.5,F,GREY)
    txt(c,26,399,'流通 A 股股本取报告期末的已上市流通股数。原图来自申宇等（2026）第 194 页，仅作对照。',8.5,F,GREY)
    export_image(buf,c,'figure1_denominators')
    title='表 1    指数断点对上市公司指数基金持股比例的影响'
    buf,c=start((552,438),title)
    txt(c,276,30,title,13.4,SB,DARK,'center')
    txt(c,276,49,'流通 A 股口径   /   使用论文公布的分列带宽',9,F,GREY,'center')
    y=journal_table(c,31,64,490,d,row=19.0,fs=11)
    txt(c,31,y+21,'注    括号内为企业聚类 z 值。*、**、*** 分别表示在 10%、5% 和 1% 水平上显著。',8.8,S,GREY)
    txt(c,31,y+39,'三列带宽内的正权重观测数依次为 1,215、1,485、1,335。Panel B 的系数以百分点计。',8.8,S,GREY)
    export_image(buf,c,'table1')
    latex_table(d)

def latex_table(d):
    bs=chr(92)
    s=[bs+'begin{tabular}{lccc}',bs+'toprule']
    def row(*values):s.append(' & '.join(map(str,values))+' '+bs+bs)
    for k,title,var in [('A','CSI300','T'),('B','Holding'+bs+'%','CSI300')]:
        if k=='B':s.append(bs+'midrule')
        row('Panel '+k,*([title]*3));row('', '(1)','(2)','(3)');s.append(bs+'midrule')
        row(var,*[f'{v:.4f}'+('$^{'+stars(z)+'}$' if stars(z) else '') for v,z in
                  zip(d.fixed[k],d.fixed[k+'_z'])])
        row('',*[f'({v:.4f})' for v in d.fixed[k+'_z']])
        row('带宽',*[f'{v:.3f}' for v in d.fixed.h])
        row('控制变量','No','Yes','Yes')
        row('时间固定效应','No','No','Yes')
        row('样本量',3000,3000,3000)
    s.extend([bs+'bottomrule',bs+'end{tabular}'])
    (TAB/'table1.tex').write_text('% 分母为报告期末流通 A 股股本，使用原文带宽。请在导言区加载 ctex 和 booktabs。\n'+'\n'.join(s)+'\n')

if __name__=='__main__':
    make_images(data())
    if os.getenv('SAVE_CHARS'):(ROOT/'tmp/chars1.txt').write_text(''.join(sorted(USED)))
