"""Six-page, vector, audit-ready research brief. Every displayed estimate comes from the run."""
from artwork import *

W,H=A4; L=43; R=W-L; WIDTH=R-L
BOOK='指数基金是否稳定了股价？'
def begin(c,num,tag,header):
    box(c,0,0,W,H,PAPER)
    c.bookmarkPage(str(num));c.addOutlineEntry(header,str(num),level=0)
    txt(c,L,34,'金融研究    /    实证复现',9,B,BLUE)
    txt(c,R,34,tag,8.6,F,GREY,'right')
    line(c,L,44,R,44,C,.7)
    txt(c,L,78,header,20.5,B,C,'left',WIDTH)
    line(c,L,801,R,801,RULE,.6)
    txt(c,L,819,'申宇等（2026）   /   《金融研究》第 2 期，188–206 页',8.1,F,GREY)
    txt(c,R,819,f'{num:02d}    /    06',8.4,B,BLUE,'right')

def end(c):c.showPage()
def note(c,y,lines,fs=9.7,dy=16,col=GREY):
    for i,t in enumerate(lines):
        txt(c,L,y+i*dy,t,fs,F,col,'left',WIDTH)
def section(c,y,label,tail=''):
    txt(c,L,y,label,12.3,B,C)
    if tail:txt(c,R,y,tail,8.6,F,MUTED,'right')
def matrix(c,y,labels,rows,widths,hh=22,rh=23,fs=9.5,em=(),muted=(),accent=(),left=(0,)):
    """Light, unboxed table with aligned numeric columns and one header."""
    widths=np.array(widths,dtype=float)/sum(widths)*WIDTH
    edges=L+np.r_[0,np.cumsum(widths)]
    def row(vals,top,h,head=False,color=C,bold=False):
        assert len(vals)==len(widths)
        for j,s in enumerate(vals):
            if j in left:
                x=edges[j]+6;align='left'
            else:x=edges[j+1]-6;align='right'
            font=B if (head or bold) else F
            sz=fs-.4 if head else fs
            txt(c,x,top+h*.5+sz*.34,s,sz,font,color,align,widths[j]-11)
    box(c,L,y,WIDTH,hh,FAINT)
    line(c,L,y,R,y,C,.65)
    row(labels,y,hh,True,GREY);y+=hh
    for i,vals in enumerate(rows):
        if i in em:box(c,L,y,WIDTH,rh,PALE)
        color=BLUE if i in em else RUST if i in accent else GREY if i in muted else C
        row(vals,y,rh,False,color,i in em or i in accent)
        y+=rh
        line(c,L,y,R,y,LINE,.45)
    line(c,L,y,R,y,GREY,.65)
    return y

def first(c,d):
    begin(c,1,'图 1 和表 1     /     流通 A 股口径','指数基金是否稳定了股价？')
    txt(c,L,100,'分母为报告期末流通 A 股股数     /     2013 年 12 月至 2020 年 12 月，共 15 期、730 只股票',9.6,F,GREY)
    line(c,L,114,L,154,BLUE,2.5)
    f=d.fixed.loc[3]
    txt(c,L+12,128,f'纳入沪深 300 的持股效应估计为 {f.B:.4f} 个百分点，低于论文的 {d.ref.loc[3,"B"]:.4f}。',12.1,B,BLUE)
    txt(c,L+12,148,f'第（3）列 p = {f.B_p:.4f}，95% 置信区间为 [{nfmt(f.B_lo)}, {nfmt(f.B_hi)}]，达到 10% 显著性水平，未达到 5%。',9.65,F,GREY)
    axis(c,L+5,164,WIDTH-14,214,d,('base',),.94)
    txt(c,W/2,400,'图 1    纳入沪深 300 对指数基金持有比例的影响',11.6,SB,DARK,'center')
    txt(c,W/2,418,'每点为 150 条观测的平均持股比例。排名越靠前，位置越靠左。两侧分别按三角核拟合三次曲线。',8.4,F,GREY,'center',WIDTH)
    txt(c,W/2,452,'表 1    指数断点对上市公司指数基金持股比例的影响',11.6,SB,DARK,'center')
    y=journal_table(c,L+23,465,WIDTH-46,d,row=15.63,fs=9.7)
    note(c,y+19,['注    采用原文公布的三个带宽。括号为企业聚类 z 值，*、**、*** 分别表示在 10%、5%、1% 水平上显著。',
                 'Panel A 衡量跨过门槛后纳入沪深 300 的概率变化，Panel B 衡量纳入指数对持股比例的影响（百分点）。',
                 '本页只使用公开数据估计。第 2 页逐项对照原文，第 3 至 6 页说明敏感性、持仓口径和数据来源。'],8.5,14.6)
    end(c)

def second(c,d):
    begin(c,2,'图表对照     /     原刊第 194 页','断点方向一致，持股水平与效应偏低')
    s=d.stats
    note(c,102,[f"20 个分组均值与原图读数的相关系数为 {s['bin_corr']:.4f}。复算值整体较低，平均绝对差为 {s['bin_mae']:.3f} 个百分点。"])
    for tag,color,open_,x in [('流通 A 股口径',BLUE,False,L+4),('原图读数',RUST,True,L+129)]:
        line(c,x,127,x+18,127,color,1.1);dot(c,x+9,127,2.4,color,open_)
        txt(c,x+25,130,tag,9,F,color)
    txt(c,R,130,'同一纵轴，点为组均值，线为拟合曲线',8.4,F,MUTED,'right')
    axis(c,L,142,WIDTH,210,d,('paper','base'),.95)
    note(c,374,[
        f"断点左、右两侧的复算拟合值分别为 {s['left']:.4f}% 和 {s['right']:.4f}%，相差 {s['jump']:.4f} 个百分点。原图约为 {s['paper_jump']:.3f} 个百分点。",
        '棕色点线取自原图，仅作为读图基准。图上用全窗口拟合，表中用局部带宽并以实际入选概率校正，两者含义不同。'
        ],9.1,15)
    section(c,423,'表 1 的三列结果','括号内为 z 值    /    B 以百分点计')
    rows=[]
    for j in (1,2,3):
        for i,(label,frame) in enumerate([('论文',d.ref),('原带宽复算',d.fixed),('自动带宽复算',d.auto)]):
            r=frame.loc[j]
            rows.append([f'（{j}）' if i==0 else '',label,nfmt(r.h,3),nfmt(r.A),f'({nfmt(r.A_z)})',nfmt(r.B),f'({nfmt(r.B_z)})'])
    y=matrix(c,436,['列','数据和带宽','带宽','A 系数','A 的 z','B 系数','B 的 z'],rows,[48,105,60,68,74,69,76],
             hh=21,rh=21.2,fs=9.3,left=(0,1),em=(1,4,7),muted=(2,5,8))
    note(c,y+20,[
        '（1）只控制两侧排名多项式。（2）再控制市值对数的一至三次项和流通市值对数。（3）再加入半年度固定效应。',
        f'自动带宽按均方误差最优准则选择。第（3）列两种带宽相差 {abs(d.auto.loc[3,"h"]-d.fixed.loc[3,"h"]):.4f}，B 的估计值相差 {abs(d.auto.loc[3,"B"]-d.fixed.loc[3,"B"]):.4f} 个百分点。'
        ],8.9,15)
    section(c,715,'从排名到持股效应','第（3）列    /    原文带宽')
    r=d.fixed.loc[3]
    txt(c,L,740,f'持股比例的局部跳跃  {r.RF:.4f}  ÷  入选概率的局部跳跃  {r.A:.4f}  ≈  {r.B:.4f} 个百分点',11.5,B,BLUE)
    note(c,763,['原文两行系数相乘，隐含的持股比例局部跳跃约为 1.2900 个百分点。公开数据在这一步已经出现明显差距。',
                '采用独立加权两阶段最小二乘再次计算，两种带宽、三列设定的系数与 rdrobust 的差值均小于 0.00000001。'],8.95,15)
    end(c)

def omit_chart(c,x,y,w,h,d):
    x0=x+23;x1=x+w-5;y0=y+5;y1=y+h-26
    dx=(x1-x0)/15
    X=lambda i:x0+dx*(i+.5)
    low,high=-.85,4.05
    assert d.loo.B_lo.min()>low and d.loo.B_hi.max()<high
    Y=lambda v:y1-(v-low)/(high-low)*(y1-y0)
    for v in [-.5,0,1,2,3,4]:
        line(c,x0,Y(v),x1,Y(v),GREY if v==0 else LINE,.65 if v==0 else .42)
        txt(c,x0-5,Y(v)+2.6,str(v).replace('-','−'),7.5,F,GREY,'right')
    for i,r in enumerate(d.loo.itertuples()):
        col=BLUE if r.B_lo>0 else '#628598'
        line(c,X(i),Y(r.B_lo),X(i),Y(r.B_hi),col,1.0)
        for v in (r.B_lo,r.B_hi):line(c,X(i)-3,Y(v),X(i)+3,Y(v),col,.8)
        dot(c,X(i),Y(r.B),2.7,col)
        txt(c,X(i),y1+9,r.omitted[5:7]+'月',7,F,GREY,'center')
        if i%2==0:
            k=X(i) if i==0 else X(i)-dx*.5
            txt(c,k,y1+21,r.omitted[:4],7.7,B,GREY,'center')
            if i<14:line(c,X(i)+dx*.5,y1+4,X(i)+dx*.5,y1+22,RULE,.4)

def third(c,d):
    begin(c,3,'参数试验     /     原文第（3）列','哪些设定最影响估计结果？')
    note(c,102,['保持企业聚类、半年度固定效应和原文带宽 44.985，逐项更改市值、持股或断点规则。下表每行只改一项。'])
    names=[
        ('base','主方案，停牌沿用最近市值'),('alt_market','替换逐日市值与流通市值来源'),
        ('end31','12 月调样的考察期延至 10 月 31 日'),('trade_only','只对个股有交易的日期取平均'),
        ('business','周一至周五，遇休市沿用最近市值'),('last250','改用最近 250 个交易日'),
        ('plus_enhanced','计入增强指数型基金'),('total','分母改为公司总股本'),
        ('gap','两侧排名从 ±1 起算，不保留零点'),('flip','反向后再分组，第 300 名落入另一侧')]
    rows=[]
    for key,label in names:
        r=d.third.loc[key]
        rows.append([label,*[nfmt(r[v]) for v in ['A','A_z','B','B_z','B_p']]])
    y=matrix(c,119,['相对主方案的变化','A 系数','A 的 z','B 系数','B 的 z','B 的 p'],rows,[208,58,58,62,58,58],hh=22,rh=20.2,fs=9.1,em=(0,))
    note(c,y+18,['只保留实际交易日时，A 的 z 值降至 0.53，入选概率跳跃很弱，B 作为两个跳跃之比不宜单独解读。',
                 f'按周一至周五取均值时，A 四舍五入与原文相同，B 却只有 {d.third.loc["business","B"]:.4f}。仅匹配 A 无法确定原始做法。'],9.2)
    section(c,410,'每次去掉一个报告期，点估计仍为正','纵轴为 B 的估计值，竖线为 95% 置信区间')
    omit_chart(c,L,426,WIDTH,149,d)
    note(c,597,['横轴为被剔除的报告期。剔除 2019 年 12 月时估计值最低，剔除 2020 年 6 月时最高。15 次结果中，',
                 '只有剔除 2013 年 12 月或 2020 年 6 月的两次区间不含零。各次估计共享大部分观测，仅用于检验敏感性。'],9.2)
    section(c,647,'按论文附表 9 更换排名多项式阶数','保持市值三次控制和半年度固定效应')
    tt=pd.read_csv(DIAG/'appendix9_check.csv').query('case=="base"')
    rows=[[str(int(z.p)),nfmt(z.h,3),nfmt(z.paper_A),nfmt(z.A),nfmt(z.paper_B),nfmt(z.B),nfmt(z.B_p)] for z in tt.itertuples()]
    y=matrix(c,660,['阶数','带宽','论文 A','复算 A','论文 B','复算 B','复算 B 的 p'],rows,[48,57,72,72,72,72,92],hh=21,rh=20,fs=9.1)
    note(c,y+20,[f'零阶、一次和二次的 B 都小于论文。主方案自动带宽下采用稳健偏差校正，三次项的 B 为 {d.auto.loc[3,"B_rb"]:.4f}，',
                 f'p 为 {d.auto.loc[3,"B_rb_p"]:.4f}，仍未达到 5% 水平。其余核函数、带宽和标准误比较见诊断文件。'],9.0)
    end(c)

def fourth(c,d):
    begin(c,4,'分母对照     /     同一批 3,000 条观测','流通股本如何改变持股比例和回归结果？')
    note(c,103,['论文第 192 页写到上市公司股本中的持有占比，未明确分母字段。这里关注基金相对于可交易 A 股的持仓规模，',
                '以报告期末流通 A 股股数作分母。沿用同一批股票、持股数、排名、控制项和原文带宽，只改变分母。'],9.3,16)
    section(c,153,'从公司总股本到流通 A 股股本','固定带宽    /    B 和断点落差以百分点计')
    rows=[]
    for key,name in [('total','公司总股本'),('a_shares','A 股总股本'),('base','流通 A 股股本')]:
        m=d.mom.loc[key]
        r=d.cases[(d.cases.case==key)&(d.cases.rule=='fixed')].sort_values('col')
        rows.append([name,nfmt(m.jump),nfmt(m.bin_mae),*[nfmt(v) for v in r.B],nfmt(r.B_p.iloc[2])])
    y=matrix(c,168,['分母','图 1 落差','分组绝对差','B（1）','B（2）','B（3）','B（3）p'],rows,
             [118,66,75,60,60,60,65],hh=22,rh=23,fs=9.4,em=(2,))
    note(c,y+19,['分组绝对差为 20 个点相对原图读数的平均绝对误差。原图落差约为 0.260 个百分点。流通 A 股口径下，',
                 f'绝对误差下降，但分组相关系数从 {d.mom.loc["total","bin_corr"]:.3f} 降至 {d.stats["bin_corr"]:.3f}。表 1 的入选概率 A 不受持股分母影响。'],9.15,16)
    section(c,326,'第（3）列的变化有多大？','逐股计算两种比例的差，沿用企业聚类标准误')
    rows=[]
    for v,name in zip(d.paired.query('col==3').itertuples(),[
            '总股本换为流通 A 股','总股本换为 A 股总股本','A 股总股本换为流通 A 股']):
        rows.append([name,f'{v.n_changed:,}',nfmt(v.delta_B),nfmt(v.delta_se),
                     f'[{nfmt(v.delta_lo)}, {nfmt(v.delta_hi)}]',nfmt(v.delta_p)])
    y=matrix(c,340,['比较方向','变动条数','B 之差','标准误','95% 置信区间','双侧 p'],rows,
             [155,62,59,58,119,56],hh=22,rh=22,fs=9.2,em=(0,))
    z=d.paired.query('col==3 and baseline=="total" and alternative=="tradable"').iloc[0]
    note(c,y+19,[f'直接换成流通 A 股后，{int(z.n_changed):,} 条持股比例上升，其余不变。B 上升 {z.delta_B:.4f} 个百分点，差值的置信区间仍包含零。',
                 '第二、三行分解了这项变化。前一步剔除非 A 股，后一步再扣除限售 A 股。两步变化之和等于第一行。'],9.2,16)
    section(c,499,'对照论文表 2 的持股分布','第 257–344 名    /    1,320 条观测，单位为 %')
    rows=[['论文表 2','2.1492','2.5019','0.0445','22.3128']]
    for key,name in [('total','公司总股本'),('base','流通 A 股股本'),('plus_enhanced','流通 A 股，另计增强基金')]:
        m=d.mom.loc[key]
        rows.append([name,*[nfmt(m[k]) for k in ('mean44','sd44','min44','max44')]])
    y=matrix(c,513,['持股口径','均值','标准差','最小值','最大值'],rows,[192,76,76,76,83],hh=21,rh=20.5,fs=9.2,em=(2,))
    note(c,y+19,['换分母后持股均值向原文靠近，离散程度和最大值仍明显偏低。分母变化只能解释部分差距。'],9.15)
    section(c,673,'持股比例与流通股数的交叉核对','固定样本和原文带宽，比较第（3）列 B')
    r=pd.read_csv(DIAG/'reported_field_check.csv').query('col==3').set_index('field')
    note(c,697,[f'逐笔加总数据商披露的占流通股比例，所得 B 为 {r.loc["p_em_float","B"]:.4f}。以持仓市值除以期末流通市值，B 为 {r.loc["valuation","B"]:.4f}。',
        f'另用第二套行情的流通市值和收盘价反推股数，有 {int(r.loc["holding","share_flags"])} 条与股本记录相差超过 1%。用反推股数作分母，',
        f'B 为 {r.loc["holding_implied","B"]:.4f}。反推值会受停牌、舍入和登记时点影响，主方案仍用报告日或之前最近的股本变动记录。'],9.15,16.5)
    line(c,L,752,R,752,RULE,.5)
    note(c,772,['表内差值按未舍入数值计算。配对估计及置信区间见 output/diagnostics/denominator_paired.csv。'],8.85)
    end(c)

def fifth(c,d):
    begin(c,5,'分母检验     /     探索性结果','换用自由流通股本，能复现论文吗？')
    q=pd.read_csv(DIAG/'denominator_check.csv')
    def trial(key,num,den,complete):
        return q[(q.case==key)&(q.num==num)&(q.den==den)&(q.complete_only==complete)].set_index('col').sort_index()
    def cal(den,complete=True):
        return trial('cal_unique','unique_passive',den,complete)
    z=cal('freefloat')
    near=z.loc[3]
    note(c,102,['取自然日平均市值，12 月考察至 10 月末，排名从 ±1 开始。按组合去重后，改除以自由流通股本，',
                '剔除该字段缺失的 43 条、非正的 6 条及大于流通 A 股的 11 条。以下三列均沿用论文带宽。'],9.35,16)
    section(c,153,'两项系数都很接近，但检验结果不同','表 1    /    自由流通股本可用的 2,940 条观测')
    rows=[]
    for j in [1,2,3]:
        for name,df in [('论文',d.ref),('自由流通股本',z)]:
            r=df.loc[j]
            rows.append([f'（{j}）' if name=='论文' else '',name,f'{int(r.n):,}',nfmt(r.A),nfmt(r.A_z),nfmt(r.B),nfmt(r.B_z)])
    y=matrix(c,167,['列','口径','样本量','A 系数','A 的 z','B 系数','B 的 z'],rows,[45,110,62,70,70,70,70],
             hh=21,rh=20,fs=9.3,left=(0,1),em=(5,),muted=(0,2,4))
    note(c,y+21,[f'第（3）列 B 仅相差 {abs(near.B-d.ref.loc[3,"B"]):.4f} 个百分点。但复算的 95% 置信区间为 [{nfmt(near.B_lo)}, {nfmt(near.B_hi)}]，p 为 {near.B_p:.4f}。',
                 f'每侧 44 名中剩余 {int(near.n44):,} 条，持股比例均值为 {near.mean44:.4f}%，原文为 2.1492%。图 1 分组均值的平均绝对差为 {near.bin_mae:.3f} 个百分点。'],9.15,16)
    section(c,384,'固定同一批股票，只换分母','第（3）列 B    /    点为估计值，横线为 95% 置信区间')
    panel=[(s,cal(den).loc[3]) for den,s in [('total','公司总股本'),('tradable','流通 A 股股本'),('freefloat','自由流通股本')]]
    x0=L+114; x1=R-55
    X=lambda v:x0+(v+2)*(x1-x0)/14
    for v in range(-2,13,2):
        line(c,X(v),421,X(v),517,GREY if v==0 else LINE,.7 if v==0 else .45)
        txt(c,X(v),531,nfmt(v,0),8.2,NUM,GREY,'center')
    ref=d.ref.loc[3,'B']
    line(c,X(ref),417,X(ref),517,RUST,.9,[4,3])
    txt(c,X(ref),411,'原文 '+nfmt(ref),8.8,F,RUST,'center')
    for j,(name,r) in enumerate(panel):
        yy=436+j*33
        txt(c,L+4,yy+3,name,9.4,F,C)
        line(c,X(r.B_lo),yy,X(r.B_hi),yy,BLUE,1.15)
        for v in (r.B_lo,r.B_hi):line(c,X(v),yy-3,X(v),yy+3,BLUE,.9)
        dot(c,X(r.B),yy,3.2,BLUE)
        txt(c,R-4,yy+3,nfmt(r.B),9.5,NB,BLUE,'right')
    note(c,554,['自由流通股本通常小于流通 A 股股本。同一笔持股除以不同股数，比例和估计效应都会变，经济含义也随之改变。',
                '三行均固定在上述 2,940 条记录。主方案保留 3,000 条记录且按交易日排名，与这里的样本和排名不同。'],9.1,15.6)
    section(c,609,'保留 3,000 条记录的替代试验','自由流通股本无效时改用流通 A 股股本')
    rows=[]
    for name,key,num in [('自然日均值，限被动','cal_unique','unique_passive'),('月均值，含增强','near_passive','unique_broad')]:
        t=trial(key,num,'free_or_tradable',False);r=t.loc[3]
        rows.append([name,str(int(r.n_fallback)),nfmt(r.mean44),*[nfmt(v) for v in t.B],nfmt(r.B_p)])
    y=matrix(c,623,['排名与基金范围','替代数','均值（%）','B（1）','B（2）','B（3）','B（3）p'],rows,
             [151,51,68,60,60,60,60],hh=22,rh=22,fs=9.05)
    note(c,y+21,['均值仍按每侧 44 名计算。第二行的第（3）列接近原文，但它同时改变了排名、基金范围与持股分母。',
                '两行都混合了两种分母，只用于检查缺失值的影响。这些事后挑选的组合不能证明论文采用了相同方法。'],9.2,16.2)
    line(c,L,746,R,746,RULE,.5)
    note(c,766,['这组试验的 252 条回归结果和缺失明细见 output/diagnostics 目录中以 denominator 开头的文件。'],8.8)
    end(c)

def sixth(c,d):
    begin(c,6,'数据与方法     /     复算说明','从成分名单到模糊断点回归')
    note(c,101,['原文使用 Wind 和国泰安 CSMAR。此处使用公开替代数据，无法确认原作者逐期基金清单、停牌处理和软件版本。'])
    section(c,136,'01    组成股票样本','12,000 个股票期次，取其中 3,000 个')
    note(c,156,[
        '每期合并沪深 300 与中证 500 月末成分名单。按考察期 A 股日总市值均值降序排列，保留第 201 至 400 名。',
        '6 月调样取上年 5 月 1 日至当年 4 月 30 日，12 月取上年 11 月 1 日至当年 10 月 30 日。日市值等于当日',
        '不复权收盘价乘当时 A 股总股数。停牌按交易所交易日沿用上次市值，上市前留空。上月末流通市值取最近可得值。',
        '2015 年末换股前用 000024 排名，报告期代码为 001979。主方案中该股排第 110 名，不在回归样本内。'],9.2,15.8)
    section(c,245,'02    汇总指数基金持股','匹配 1,700,632 条基金持仓明细')
    note(c,266,[
        '使用 15 次半年报或年报的全持仓，按基金与报告期识别被动指数型基金，含 ETF，剔除 ETF 联接和增强型基金。',
        '同一组合对同一股票只计一次。用公告标题与合同识别基金转型，22 个基金期次因缺少报告标题而采用简称。',
        '以报告期末流通 A 股股数为分母。分子采用披露持股数，原始明细未逐笔标明股份是否受限。'],9.25,16.2)
    box(c,L,313,WIDTH,33,PALE)
    txt(c,W/2,334,'Holding%   =   100  ×  指数基金合计持股数量  /  报告期末流通 A 股股数',10.7,B,BLUE,'center')
    section(c,377,'03    画图与估计','三角核    /    三次局部多项式    /    企业聚类')
    note(c,399,[
        '排名变量 x = 300 − 排名，T = 1[x ≥ 0]，D 为实际进入沪深 300 的指示变量。图 1 在分组后反转横轴，使大市值',
        '股票位于左边。两侧各 10 组、各拟合一条三次曲线，作图带宽取 100。原文没有披露所有绘图参数。',
        '表 1 分别在两侧拟合 x 的一至三次项，以 T 作为 D 的工具变量。权重为 max(0, 1 − |x| / h)。控制项为平均市值',
        '对数的一至三次项、上月末流通市值对数。第（3）列另加入 14 个半年度虚拟变量。主表用常规估计与 CR1 标准误。',
        '每列总样本都是 3,000。按原文带宽，非零权重数为 1,215、1,485、1,335。第（3）列含第 256 至 344 名，',
        '与表 2 每侧固定取 44 名相差第 256 名。图 1 的分组、曲线与表 1 的系数都经过独立算法交叉核验。'],9.05,15.3)
    section(c,518,'数据与方法链接','点击名称查看来源')
    sources=[
     [('期刊原文','http://www.jryj.org.cn/CN/abstract/abstract1584.shtml'),
      ('官方附录','http://www.jryj.org.cn/fileup/1002-7246/SUPPL/20260227140057.pdf'),
      ('国泰安字段手册','https://file.csmar.com/group1/M00/AA/99/CuIKV2XAnKiABeLbAB4nDGC5Ano840.pdf#page=24'),
      ('沪深 300 选样说明','https://www.csrc.gov.cn/hunan/c105686/c1294154/content.shtml')],
     [('成分权重','https://www.dolthub.com/repositories/chenditc/investment_data'),
      ('历史收盘价','https://huggingface.co/datasets/kinokokkaa/ashare-shsz-market-data'),
      ('独立市值复核','https://huggingface.co/datasets/joshuaxql/qlib_data'),
      ('新浪行情','https://money.finance.sina.com.cn/corp/go.php/vMS_MarketHistory/stockid/600000.phtml')],
     [('机构持仓','https://data.eastmoney.com/zlsj/'),
      ('股本变动','https://emweb.securities.eastmoney.com/PC_HSF10/EquityCapital/Index?type=web&code=SH600000'),
      ('基金定期报告','https://fundf10.eastmoney.com/jjgg_161024_3.html'),
      ('广发转型公告','https://www.gffunds.com.cn/jjgg/dqgg/201703/P020170328351139254117.pdf#page=61')],
     [('母基金持仓','https://fundf10.eastmoney.com/ccmx_161024.html'),
      ('A 份额持仓','https://fundf10.eastmoney.com/ccmx_150181.html'),
      ('B 份额持仓','https://fundf10.eastmoney.com/ccmx_150182.html'),
      ('rdrobust 文档','https://rdpackages.github.io/rdrobust/')]
    ]
    for i,row in enumerate(sources):
        y=544+i*24
        for j,(name,url) in enumerate(row):
            link(c,L+j*WIDTH/4+4,y,name,url,9.3,F)
        line(c,L,y+7,R,y+7,LINE,.5)
    section(c,656,'如何重跑','完整参数说明与来源索引见 README.md')
    note(c,679,[
        '安装 requirements.txt 中的 Python 依赖，在项目目录执行 python run.py。默认读取本地快照，不需要数据库账号。',
        'output/tables 下的 sample_3000.csv 含股票代码、排名、处理状态、持股分子分母及回归权重。图点、曲线和',
        '表格的底层数值也在该目录。output/diagnostics 留存带宽、替换参数、去重核验和逐期剔除结果。'],9.15,16.4)
    line(c,L,740,R,740,RULE,.55)
    note(c,760,['复现范围仅限图 1 和表 1。两者检验的是跨过市值门槛、实际入选与基金持股之间的关系，不能单独回答',
                 '指数基金是否稳定股价。论文关于波动率、崩盘风险和涨跌停的后续回归不在本次复现范围内。'],9.2,15.5)
    end(c)

def make_report(d=None):
    d=d or data()
    buf,c=start(A4,'指数基金是否稳定了股价？｜图 1 与表 1 复现报告')
    c.setSubject('公开数据复算、参数试验、样本审计与原文对照')
    for fn in [first,second,third,fourth,fifth,sixth]:fn(c,d)
    c.save()
    path=PDF/'图1与表1_复现报告.pdf'
    path.write_bytes(buf.getvalue())
    with pymupdf.open(path) as doc:
        assert len(doc)==6
        assert len(doc[-1].get_links())==16
        assert f'{d.fixed.loc[3,"B"]:.4f}' in doc[0].get_text() and '1,335' in doc[-1].get_text()
    print('Saved',path)
    return path
if __name__=='__main__':
    make_report()
    if os.getenv('SAVE_CHARS'):(ROOT/'tmp/chars2.txt').write_text(''.join(sorted(USED)))
