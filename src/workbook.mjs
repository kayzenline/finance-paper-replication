/* Optional Excel exhibit, built with the Codex spreadsheet runtime. */
import fs from 'node:fs/promises';
import path from 'node:path';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';
import assert from 'node:assert/strict';

const root=process.cwd();
const scratch=path.join(root,'tmp','excel');
const data=JSON.parse(await fs.readFile(path.join(scratch,'inputs.json'),'utf8'));
assert.equal(data.summary.denominator,'tradable');
assert.ok(data.table.every(r=>r.num==='unique_passive' && r.den==='tradable'));
const xdir=process.env.REPRO_XLSX_DIR || path.join(root,'outputs','workbook');
await fs.mkdir(xdir,{recursive:true});
const wb=Workbook.create();
const [t,p,s,a]=['表1','图1','参数试验','样本'].map(x=>wb.worksheets.add(x));
const fontname='Helvetica Neue',ink='#233B50',blue='#336B87',grey='#506273',coal='#252C34';
const headFill='#F2F2F2',pale='#EAF2F7',rule='#B5C6D2';
const numeric='0.0000;-0.0000;0.0000';
const hform='0.000;[Red](0.000);0.000',int='#,##0;[Red](#,##0);0';
const wt='0.000000;-0.000000;0.000000';
const F=(b=false,color=coal,n=10)=>({name:fontname,size:n,bold:b,color});
const cell=(s,addr)=>s.getRange(addr);
const value=(s,addr,v)=>{cell(s,addr).values=[[v]]};
const formula=(s,addr,v)=>{cell(s,addr).formulas=[[v]]};
const setfmt=(s,addr,fmt)=>cell(s,addr).setNumberFormat(fmt);
const letAt=i=>String.fromCharCode(65+i);
const empty=(s,rows)=>{for (const n of rows)cell(s,'A'+n).format.rowHeight=6};
function begin(s,title,widths,n){
  s.showGridLines=false;
  const last=letAt(widths.length);
  const base=cell(s,'A2:'+last+n);
  base.format.font=F();base.format.verticalAlignment='center';
  base.format.rowHeight=14;
  cell(s,'A2:A'+n).format.columnWidth=2.83203125;
  widths.forEach((w,i)=>{let col=letAt(i+1);cell(s,col+'2:'+col+n).format.columnWidth=w});
  value(s,'B2',title);
  const titleBar=cell(s,'B2:'+last+'2');
  titleBar.format.font=F(true,ink,14);
  titleBar.format.rowHeight=23;titleBar.format.horizontalAlignment='left';
  titleBar.format.borders={bottom:{style:'thin',color:blue}};
  value(s,'B3',s.name);
  cell(s,'B3').format.font=F(false,grey);
  cell(s,'B3').format.horizontalAlignment='left';
  cell(s,'A4').format.rowHeight=7;
}
function band(s,n,end,name){
  let row=cell(s,'B'+n+':'+end+n);
  row.format.fill=pale;
  row.format.borders={preset:'outside',color:rule,style:'thin'};
  row.format.font=F(true,ink);
  row.format.rowHeight=16;
  value(s,'B'+n,name);
  cell(s,'B'+n).format.horizontalAlignment='left';
  value(s,'A'+n,'x');
  cell(s,'A'+n).format.font=F(false,'#D2DCE1');
}
function header(s,n,labels){
  const rng=cell(s,'B'+n+':'+letAt(labels.length)+n);
  rng.values=[labels];rng.format.fill=headFill;
  rng.format.font=F(true,ink);
  rng.format.horizontalAlignment='center';rng.format.verticalAlignment='center';
  rng.format.rowHeight=14;
}
function note(s,n,v,color=grey){
  value(s,'B'+n,v);
  cell(s,'B'+n).format.font=F(false,color);
  cell(s,'B'+n).format.rowHeight=15.5;
}
function right(s,r){cell(s,r).format.horizontalAlignment='right'}
function accent(s,r){cell(s,r).format.font=F(true,blue)}
function divider(s,r){cell(s,r).format.borders={top:{style:'thin',color:rule}}}
function close(actual,expected,eps=1e-8){
  assert.ok(typeof actual==='number'&&Math.abs(actual-expected)<eps, String(actual)+' differs from '+expected);
}
const at=(s,r)=>cell(s,r).values[0][0];
const find=(col,rule)=>data.table.find(o=>o.col===col&&o.rule===rule);
const labels=['（1）无协变量','（2）加市值控制','（3）再加半年效应'];
begin(t,'指数断点对纳入概率和指数基金持股比例的影响',[24,13,12,14,12,12,13,14,12],34);
begin(p,'市值排名与指数基金持股比例的分组对照',[16,13,13,13,12,14,14,14,14],37);
begin(s,'不同设定下的回归系数与显著性',[31,12,12,12,12,12,12,12,12],41);
begin(a,'断点附近的股票样本与局部回归权重',[15,15,10,12,9,19,20,14,14,14,14],3009);

// Inputs. One observation per report date and security, sorted within period.
note(a,5,'来源为本项目 sample_3000.csv。指数来自历史权重，股数来自东方财富。J 至 L 列是各列局部跳跃的线性权重，可正可负。');
note(a,6,'论文基准来自申宇等《金融研究》2026 年第 2 期第 194 页。图点按原图读取。回归结果来自 table1.csv 和 cases.csv。');
header(a,7,['报告期','证券代码','排名','沪深 300','组号','指数基金持股数','期末流通 A 股股数','持股比例','权重（1）','权重（2）','权重（3）']);
const lo=8,hi=lo+data.data.length-1;
assert.equal(hi,3007);
const matrix=data.data.map(r=>[...r]);
for(const r of matrix){r[0]=new Date(r[0]+'T00:00:00Z');r[7]=null}
cell(a,'B8:L'+hi).values=matrix;
cell(a,'I8:I'+hi).formulas=matrix.map((_,i)=>['=IFERROR(IF(G'+(i+lo)+'="","n.a.",G'+(i+lo)+'/H'+(i+lo)+'),"n.a.")']);
setfmt(a,'B8:B'+hi,'yyyy-mm-dd');
setfmt(a,'D8:H'+hi,int);setfmt(a,'I8:I'+hi,'0.0000%');setfmt(a,'J8:L'+hi,wt);
right(a,'B8:B'+hi);right(a,'D8:L'+hi);
cell(a,'C8:C'+hi).format.horizontalAlignment='center';
cell(a,'G8:G'+hi).format.fill='#FFF2CB';
cell(a,'G8:G'+hi).format.font=F(false,'#174C9E');
cell(a,'I8:I'+hi).format.font=F(false,blue);
for(let j=1;j<15;j++)divider(a,'B'+(lo+j*200)+':L'+(lo+j*200));
a.freezePanes.freezeRows(7);
const source=(col)=>"'样本'!$"+col+'$'+lo+':$'+col+'$'+hi;
console.log('Observations loaded.');

// Published numbers and original run estimates stay fixed for auditability.
for(const [k,base,title] of [
  ['A',5,'Panel A    跨过排名门槛后，纳入沪深 300 的概率变化'],
  ['B',11,'Panel B    纳入沪深 300 后，指数基金持股占流通 A 股比例的变化（百分点）']]){
  band(t,base,'J',title);
  header(t,base+1,['估计设定','论文系数','论文 z','原带宽复算','聚类标准误','复算 z','系数差','自动带宽值','自动 z']);
  for(let i=0;i<3;i++){
    const n=base+2+i,ref=data.ref[i],f=find(i+1,'fixed'),auto=find(i+1,'mserd');
    cell(t,'B'+n+':J'+n).values=[[labels[i],ref[k],ref[k+'_z'],f[k],f[k+'_se'],null,null,auto[k],auto[k+'_z']]];
    formula(t,'G'+n,'=E'+n+'/F'+n);formula(t,'H'+n,'=E'+n+'-C'+n);
  }
  setfmt(t,'C'+(base+2)+':J'+(base+4),numeric);
  right(t,'C'+(base+2)+':J'+(base+4));accent(t,'E'+(base+2)+':E'+(base+4));
  divider(t,'B'+(base+4)+':J'+(base+4));
}
band(t,17,'J','带宽与原带宽下的样本构成');
header(t,18,['估计设定','论文带宽','自动带宽','样本总数','正权重数','公司数','B 的 p 值','95% 下限','95% 上限']);
for(let i=0;i<3;i++){
  const n=19+i,f=find(i+1,'fixed'),auto=find(i+1,'mserd');
  cell(t,'B'+n+':J'+n).values=[[labels[i],f.h,auto.h,f.n,f.eff_n,f.firms,f.B_p,f.B_lo,f.B_hi]];
}
setfmt(t,'C19:D21',hform);setfmt(t,'E19:G21',int);setfmt(t,'H19:J21',numeric);
right(t,'C19:J21');divider(t,'B21:J21');
band(t,23,'J','按股票样本重新计算系数    /    保持排名、市值、回归权重和原文带宽固定');
header(t,24,['估计设定','重算 A','持股跳跃','重算 B','A 变动','B 变动','论文 A','论文 B','B 距论文']);
for(let i=0;i<3;i++){
  const n=25+i,f=7+i,g=13+i,weight=source('JKL'[i]);
  value(t,'B'+n,labels[i]);
  cell(t,'C'+n+':J'+n).formulas=[[
    '=SUMPRODUCT('+weight+','+source('E')+')',
    '=IF(COUNT('+source('I')+')=$E$19,SUMPRODUCT('+weight+','+source('I')+')*100,"n.a.")',
    '=IFERROR(D'+n+'/C'+n+',"n.a.")','=ROUND(C'+n+'-E'+f+',10)','=IFERROR(ROUND(E'+n+'-E'+g+',10),"n.a.")',
    '=C'+f,'=C'+g,'=IFERROR(E'+n+'-I'+n+',"n.a.")']];
}
right(t,'C25:J27');setfmt(t,'C25:J27',numeric);accent(t,'E25:E27');divider(t,'B27:J27');
empty(t,[10,16,22,28]);
band(t,29,'J','如何解读');
note(t,30,'上方三块保留运行时的估计。系数差为原带宽复算减论文值，自动带宽按均方误差最优准则选择。');
note(t,31,'调整样本表中的持股数后，重算区与图 1 同步更新。A、B 变动表示相对原带宽复算值的差额。',blue);
note(t,32,'重算 B 等于持股比例的局部跳跃除以重算 A。若更改样本、市值或持股，重新估计标准误和带宽需运行 Python。');
note(t,33,'复算分母为报告期末流通 A 股股数。原文没有明确分母。Panel B 第（3）列的复算系数为正，95% 置信区间包含零。');

band(p,5,'J','分组均值    /    横轴为市值排名减 300，第 300 名归入左侧');
header(p,6,['组号','起始排名','末位排名','横轴中点','样本数','原图读数','流通 A 股口径','差值（点）','绝对差（点）']);
for(let i=0;i<20;i++){
  const q=data.figure[i],n=i+7;
  cell(p,'B'+n+':J'+n).values=[[q.bin,q.start_rank,q.end_rank,q.x,null,q.paper_y/100,null,null,null]];
  formula(p,'F'+n,'=COUNTIF('+source('F')+',B'+n+')');
  formula(p,'H'+n,'=IF(COUNT('+source('I')+')=$B$30,AVERAGEIF('+source('F')+',B'+n+','+source('I')+'),"n.a.")');
  formula(p,'I'+n,'=IFERROR((H'+n+'-G'+n+')*100,"n.a.")');
  formula(p,'J'+n,'=IFERROR(ABS(I'+n+'),"n.a.")');
}
right(p,'B7:J26');setfmt(p,'B7:D26',int);setfmt(p,'E7:E26','0.00;-0.00;0.00');
setfmt(p,'F7:F26',int);setfmt(p,'G7:H26','0.0000%');setfmt(p,'I7:J26',numeric);
accent(p,'H7:H26');divider(p,'B17:J17');divider(p,'B27:J27');
band(p,28,'J','两组序列的比较    /    差值单位为百分点');
header(p,29,['总样本数','相关系数','平均绝对差','原图左端值','原图右端值','原图落差','复算左端值','复算右端值','复算落差']);
const q=data.summary;
cell(p,'B30:J30').values=[[null,null,null,q.paper_left/100,q.paper_right/100,null,q.left/100,q.right/100,null]];
formula(p,'B30','=SUM(F7:F26)');formula(p,'C30','=IFERROR(CORREL(G7:G26,H7:H26),"n.a.")');
formula(p,'D30','=IFERROR(AVERAGE(J7:J26),"n.a.")');formula(p,'G30','=(E30-F30)*100');formula(p,'J30','=(H30-I30)*100');
right(p,'B30:J30');setfmt(p,'B30',int);setfmt(p,'C30:J30',numeric);
setfmt(p,'E30:F30','0.0000%');setfmt(p,'H30:I30','0.0000%');accent(p,'J30');
empty(p,[27,31]);band(p,32,'J','读图说明');
note(p,33,'每组含 10 个连续排名，分组均值直接从样本表计算。原图读数来自论文图片，末位小数存在像素误差。');
note(p,34,'端值是曲线在断点两侧的拟合值。端值和落差对应初始样本，调整持股数后请用脚本重新拟合整条曲线。');
note(p,35,'分组落差描述图形，表 1 还会使用实际入选概率、局部带宽和控制变量，两者含义不同。');

const scenarios=[
 ['base','主方案，流通 A 股股本'],['alt_market','独立市值来源'],['end31','延至 10 月 31 日'],
 ['trade_only','只用有交易的日期'],['all_cap','含其他类别股本的总市值'],['shares_live','停牌时更新股本'],
 ['business','周一至周五含休市日'],['last250','最近 250 个交易日'],['plus_enhanced','纳入增强指数型基金'],
 ['a_shares','分母改为 A 股总股本'],['total','分母改为公司总股本'],['latest_names','按现有基金简称剔除联接'],
 ['midpoint','断点置于 300 与 301 间'],['gap','两侧从正负一开始排名'],['flip','先反向再分组'],
 ['near_passive','月均市值，正负一起排'],['near_broad','月均，含增强，公司总股本'],['near_float','月均，含增强，流通股'],
 ['cal_float','自然日，流通股，3000'],
 ['cal_unique','自然日，总股本，2940','unique_passive','total','True'],
 ['cal_unique','自然日，流通股，2940','unique_passive','tradable','True'],
 ['cal_unique','自然日，自由流通股，2940','unique_passive','freefloat','True'],
 ['cal_unique','自然日，自由流通股，补缺','unique_passive','free_or_tradable','False'],
 ['near_passive','月均含增强，自由流通补缺','unique_broad','free_or_tradable','False'],
 ['repeat_base','主方案按代码重复计入'],['repeat_near','自然日，总股本，重复计入']];
band(s,5,'J','原文带宽下的三列结果    /    A 为入选概率变化，B 为持股变化（百分点）');
header(s,6,['估计设定','A（1）','A（2）','A（3）','B（1）','B（2）','B（3）','B（3）z','B（3）p']);
value(s,'B7','论文表 1');
cell(s,'C7:I7').formulas=[['=表1!C7','=表1!C8','=表1!C9','=表1!C13','=表1!C14','=表1!C15','=表1!D15'].map(x=>x.replace('表1',"'表1'"))];
value(s,'J7','未列示');
for(let i=0;i<scenarios.length;i++){
  const [id,name,num,den,complete]=scenarios[i],n=8+i;
  const v=(num?data.denominators.filter(k=>k.case===id&&k.num===num&&k.den===den&&k.complete_only===complete)
          :data.tests.filter(k=>k.case===id&&k.rule==='fixed')).sort((a,b)=>a.col-b.col);
  assert.equal(v.length,3);
  if(i===0){
    value(s,'B8',name);
    cell(s,'C8:J8').formulas=[['E7','E8','E9','E13','E14','E15','G15','H21'].map(r=>"='表1'!"+r)];
  }else cell(s,'B'+n+':J'+n).values=[[name,...v.map(r=>r.A),...v.map(r=>r.B),v[2].B_z,v[2].B_p]];
}
accent(s,'B8:J8');divider(s,'B23:J23');divider(s,'B27:J27');divider(s,'B32:J32');
cell(s,'B32:J33').format.font=F(false,'#8E4829');
right(s,'C7:J33');setfmt(s,'C7:J33',numeric);
empty(s,[34]);band(s,35,'J','口径与限制');
note(s,36,'各行均为存档估计，未注明分母时采用流通 A 股。月均取各月实际交易日均值，空白月沿用上月，排名从正负一开始。');
note(s,37,'自然日方案使用截至 10 月末的日历日均值、停牌期间最近收盘价与当时股本，两侧从正负一开始。');
note(s,38,'2940 表示仅保留自由流通股本有效的股票期。补缺时用流通 A 股替代，月均方案替代 58 条，自然日替代 60 条。');
note(s,39,'末两行将同一基金的持仓按关联份额代码重复计入，仅用于排查，不代表实际所有权。','#8E4829');
note(s,40,'明细来自 cases.csv 和 denominator_check.csv。第 27 至 31 行按组合去重，列出的设定含事后比较。');

console.log('Recalculating workbook.');
await wb.recalculate();
for(let i=0;i<3;i++){
  close(at(t,'C'+(25+i)),find(i+1,'fixed').A);
  close(at(t,'E'+(25+i)),find(i+1,'fixed').B);
}
for(let i=0;i<20;i++)close(at(p,'H'+(7+i)),data.figure[i].base/100);
for(const i of [0,1499,2999])close(at(a,'I'+(lo+i)),data.data[i][7]/100);
close(at(p,'C30'),q.bin_corr);close(at(p,'D30'),q.bin_mae);
const testIndex=data.data.findIndex(r=>Math.abs(r[10])>.01);
assert.ok(testIndex>=0);
const testrow=data.data[testIndex],address='G'+(lo+testIndex);
const previous=at(t,'E27'),bin='H'+(6+testrow[4]),oldPoint=at(p,bin);
const change=Math.round(.01*testrow[6]);
value(a,address,testrow[5]+change);
await wb.recalculate();
close(at(t,'E27'),previous+100*change/testrow[6]*testrow[10]/at(t,'C27'),1e-7);
close(at(p,bin),oldPoint+change/testrow[6]/150,1e-9);
value(a,address,0);await wb.recalculate();
close(at(a,'I'+(lo+testIndex)),0);
value(a,address,null);await wb.recalculate();
assert.equal(at(a,'I'+(lo+testIndex)),'n.a.');
assert.equal(at(t,'E27'),'n.a.');
value(a,address,testrow[5]);value(a,'H'+(lo+testIndex),0);await wb.recalculate();
assert.equal(at(a,'I'+(lo+testIndex)),'n.a.');
assert.equal(at(t,'E27'),'n.a.');
value(a,'H'+(lo+testIndex),null);await wb.recalculate();
assert.equal(at(a,'I'+(lo+testIndex)),'n.a.');
assert.equal(at(t,'E27'),'n.a.');
value(a,'H'+(lo+testIndex),testrow[6]*2);await wb.recalculate();
close(at(t,'E27'),previous-50*testrow[5]/testrow[6]*testrow[10]/at(t,'C27'),1e-7);
close(at(p,bin),oldPoint-testrow[5]/testrow[6]/300,1e-9);
close(at(t,'C27'),find(3,'fixed').A);
value(a,'H'+(lo+testIndex),testrow[6]);await wb.recalculate();
close(at(t,'E27'),previous);close(at(p,bin),oldPoint);
console.log('Verified formulas and restored',address);
console.log((await wb.inspect({kind:'region',range:'表1!B24:J27',include:'values,formulas',maxChars:420})).ndjson);
const errs=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#N/A|#NAME[?]|#NUM!|#NULL!',options:{useRegex:true,maxResults:15},summary:'final formula error scan'});
console.log(errs.ndjson?.slice(0,550));
for(const [sheet,area,key] of [[t,'A1:J34','table'],[p,'A1:J36','figure'],[s,'A1:J41','sensitivity'],[a,'A1:L19','sample']]){
  const b=await wb.render({sheetName:sheet.name,range:area,scale:1,format:'png'});
  await fs.writeFile(path.join(scratch,key+'.png'),new Uint8Array(await b.arrayBuffer()));
}
const xlsx=await SpreadsheetFile.exportXlsx(wb);
await xlsx.save(path.join(xdir,'图1与表1_数据与核算.xlsx'));
console.log('Exported the workbook.');
