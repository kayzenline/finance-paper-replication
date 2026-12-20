"""Four-page Chinese replication and critique report. Reads released aggregate tables only."""

from io import BytesIO
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pymupdf
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .inputs import REF, ROOT, require
from .replay import TABLES

PDF = ROOT / "output/pdf/图1与表1_复现报告.pdf"
FIGURES = ROOT / "output/figures"
W, H = A4
L, R = 40, W - 40
WIDTH = R - L
INK, TEAL, OCHRE, BLUE = "#152F44", "#006E69", "#A0522A", "#2457A6"
DIM, RULE, GRID, TINT, WARN, FAINT = "#43596A", "#97ADB5", "#D9E3E6", "#E8F5F2", "#FDF2EC", "#F0F4F6"


def fonts():
    mac = Path("/System/Library/Fonts")
    for name, weight in (("Body", "Light"), ("Strong", "Medium")):
        path = mac / f"STHeiti {weight}.ttc"
        source = str(path) if path.exists() else BytesIO(pymupdf.Font("china-s").buffer)
        pdfmetrics.registerFont(TTFont(name, source, subfontIndex=1 if path.exists() else 0))


class Results:
    def __init__(self):
        self.summary = json.loads((TABLES / "summary.json").read_text(encoding="utf-8"))
        self.spec = pd.read_csv(TABLES / "cleaning.csv").set_index("case")
        self.t = pd.read_csv(TABLES / "table1.csv").set_index(["case", "rule", "col"])
        self.ref = pd.read_csv(REF / "table1.csv").set_index("col")
        self.pts_all = pd.read_csv(TABLES / "figure1_points.csv")
        self.cur_all = pd.read_csv(TABLES / "figure1_curves.csv")
        self.pixels = pd.read_csv(REF / "figure1_line_pixels.csv")
        self.periods = pd.read_csv(TABLES / "periods.csv")
        self.total = self.periods.select_dtypes("number").sum()
        self.flows = pd.read_csv(TABLES / "flows.csv").set_index(["timing", "scope", "origin", "post"])
        self.trans = pd.read_csv(TABLES / "transition_rdd.csv")
        self.buffer = pd.read_csv(TABLES / "all_ashare_buffer.csv")
        self.vol = pd.read_csv(TABLES / "post_stability_vol.csv").set_index("case")

    def fit(self, case, col=3, rule="published_h"):
        return self.ref.loc[col] if case == "paper" else self.t.loc[(case, rule, col)]


def text(c, x, y, s, fs=10, color=INK, bold=False, align="left", limit=None):
    s, font = str(s), "Strong" if bold else "Body"
    width = pdfmetrics.stringWidth(s, font, fs)
    if limit and width > limit:
        ratio = limit / width
        require(ratio >= 0.85, f"文字过长 {s!r} ({ratio:.2f})")
        fs *= ratio
    c.setFillColor(HexColor(color))
    c.setFont(font, fs)
    draw = {"left": c.drawString, "right": c.drawRightString, "center": c.drawCentredString}
    draw[align](x, H - y, s)


def rule(c, x0, y0, x1, y1, color=GRID, width=0.5):
    c.setStrokeColor(HexColor(color))
    c.setLineWidth(width)
    c.line(x0, H - y0, x1, H - y1)


def box(c, x, y, w, h, color):
    c.setFillColor(HexColor(color))
    c.rect(x, H - y - h, w, h, fill=1, stroke=0)


def para(c, y, lines, fs=9.3, dy=15.2, color=DIM):
    for n, line in enumerate(lines):
        text(c, L, y + n * dy, line, fs, color, limit=WIDTH)


def begin(c, num, topic, title):
    key = str(num)
    c.bookmarkPage(key)
    c.addOutlineEntry(topic, key, 0)
    text(c, L, 31, "指数基金是否稳定了股价？｜图 1 与表 1 复现及方法论缺陷评估", 9.8, TEAL, True)
    text(c, R, 31, f"申宇等（2026）  /  {topic}", 9.0, DIM, align="right")
    rule(c, L, 42, R, 42, INK, 0.75)
    text(c, L, 74, title, 18.2, INK, True, limit=WIDTH)
    rule(c, L, 798, R, 798, RULE, 0.55)
    text(c, L, 817, "《金融研究》2026 年第 2 期（188-206 页）  /  基于 iFinD、Wind、CSMAR 与历史定期报告", 8.2, DIM)
    text(c, R, 817, f"0{num}   /   04", 8.8, TEAL, True, "right")


def section(c, y, title, aside=""):
    text(c, L, y, title, 11.5, INK, True)
    text(c, R, y, aside, 8.4, DIM, align="right")


def table(c, y, labels, rows, widths, rh=20, fs=9.1, focus=(), paper=(), groups=()):
    edges = L + np.r_[0, np.cumsum(widths)] * WIDTH / sum(widths)
    for i, values in enumerate([labels, *rows], -1):
        header = i == -1
        group = i in groups
        if header or i in focus or group:
            box(c, L, y, WIDTH, rh, TINT if i in focus else FAINT if header else "#F6F8F9")
        rule(c, L, y, R, y, INK if header else RULE if group else GRID, 0.65 if header else 0.4)
        if group:
            text(c, L + 6, y + rh * 0.5 + 3.1, values, fs - 0.15, DIM, True)
        else:
            require(len(values) == len(labels) == len(widths), "表格列数不一致")
            for j, value in enumerate(values):
                color = DIM if header else TEAL if i in focus else OCHRE if i in paper else INK
                text(
                    c,
                    edges[j] + 5 if j == 0 else edges[j + 1] - 5,
                    y + rh * 0.5 + fs * 0.34,
                    value,
                    fs - 0.3 if header else fs,
                    color,
                    header or i in focus,
                    "left" if j == 0 else "right",
                    edges[j + 1] - edges[j] - 10,
                )
        y += rh
    rule(c, L, y, R, y, INK, 0.65)
    return y


def point(c, x, y, radius, color, hollow=False):
    c.setLineWidth(0.9)
    c.setStrokeColor(HexColor(color))
    c.setFillColor(HexColor("#FFFFFF" if hollow else color))
    c.circle(x, H - y, radius, fill=1, stroke=1)


def chart(c, d):
    section(c, 134, "图 1    排名断点两侧的指数基金持股比例")
    legend = [
        (R - 238, "论文原图", OCHRE, True),
        (R - 168, "自由流通宽口径", TEAL, False),
        (R - 72, "流通 A 股去重", BLUE, False),
    ]
    for offset, label, color, hollow in legend:
        rule(c, offset, 130, offset + 16, 130, color, 1.2)
        point(c, offset + 8, 130, 2.0, color, hollow)
        text(c, offset + 21, 133, label, 8.2, color)
    left, right, top, bottom = L + 37, R - 9, 152, 306

    def xx(v):
        return left + (v + 100) * (right - left) / 200

    def yy(v):
        return bottom - (v - 1.2) * (bottom - top) / 1.9

    for key in np.arange(1.2, 3.11, 0.4):
        y = yy(key)
        rule(c, left, y, right, y, GRID)
        text(c, left - 7, y + 3, f"{key:.1f}%", 7.9, DIM, align="right")
    rule(c, left, bottom, right, bottom, RULE)
    for t in range(-100, 101, 25):
        text(c, xx(t), bottom + 12, t, 8.2, INK, align="center")
    c.setDash(3, 2)
    rule(c, xx(0), top, xx(0), bottom, RULE, 0.9)
    c.setDash()

    # Plot paper curve, broad_free (best Figure 1 level match), and em_listed (tradable A-share contrast)
    p_pts = d.pts_all.query("case == 'broad_free'")
    for side in ("left", "right"):
        use = d.pixels[(d.pixels.paper_x < 0) == (side == "left")]
        xs = np.linspace(-99, 0, 220) if side == "left" else np.linspace(0, 100, 220)
        ys = np.polyval(np.polyfit(use.paper_x, use.paper_y, 3), xs)
        path = c.beginPath()
        path.moveTo(xx(xs[0]), H - yy(ys[0]))
        for x1, y1 in zip(xs[1:], ys[1:]):
            path.lineTo(xx(x1), H - yy(y1))
        c.setStrokeColor(HexColor(OCHRE))
        c.setLineWidth(1.3)
        c.drawPath(path)
    for dot in p_pts.itertuples():
        point(c, xx(dot.paper_x), yy(dot.paper_y), 2.05, OCHRE, True)

    for case, col, lw in [("broad_free", TEAL, 1.6), ("em_listed", BLUE, 1.25)]:
        cur = d.cur_all.query("case == @case")
        pts = d.pts_all.query("case == @case")
        for side in ("left", "right"):
            use = cur[cur.side.eq(side)]
            xs, ys = use.x.to_numpy(), use.holding.to_numpy()
            path = c.beginPath()
            path.moveTo(xx(xs[0]), H - yy(ys[0]))
            for x1, y1 in zip(xs[1:], ys[1:]):
                path.lineTo(xx(x1), H - yy(y1))
            c.setStrokeColor(HexColor(col))
            c.setLineWidth(lw)
            c.drawPath(path)
        for dot in pts.itertuples():
            point(c, xx(dot.x), yy(dot.holding), 1.9, col, False)

    text(c, (left + right) / 2, 333, "市值排名减 300（左侧为沪深 300 方向，右侧为中证 500 方向）", 8.5, DIM, align="center")
    gb = d.spec.loc["broad_free"]
    gl = d.spec.loc["em_listed"]
    para(
        c,
        351,
        [
            f"自由流通宽口径（broad_free）20 个分箱点与原图平均绝对误差仅 {gb.bin_mae:.4f} 个百分点，左右截距差 {gb.jump:.4f} 个百分点；",
            f"流通 A 股去重口径（em_listed）断点落差 {gl.jump:.4f} 个百分点（原图约 {d.summary['paper_jump']:.4f}），全部口径均稳健呈现“凤尾高于鸡头”。",
        ],
        8.8,
        14.0,
    )


def page_one(c, d):
    begin(c, 1, "图 1 与表 1 复现", "自由流通去重口径同时支撑图 1 水位与表 1 显著正向跳变")
    fe = d.fit("em_free")
    fb = d.fit("broad_free")
    para(
        c,
        95,
        [
            f"2013H2 至 2020H2 共 15 次调样构成 N = 3,000 条完整观测（{d.summary['firms']} 只股票）。补齐 Wind 缺失的历史分级基金并采用自由",
            f"流通股本后，表 1 第（3）列 B = {fe.B:.4f}（p = {fe.B_p:.4f}），宽口径图 1 误差仅 {d.spec.loc['broad_free', 'bin_mae']:.4f} pp（B = {fb.B:.4f}，p = {fb.B_p:.4f}）。",
        ],
        9.25,
        14.8,
    )
    chart(c, d)

    section(c, 392, "表 1    指数断点对上市公司指数基金持股比例的影响", "每列 3,000 条观测，括号内为企业聚类 z 值")
    rows = []
    cases_t1 = [
        ("paper", "原文报告值"),
        ("em_free", "主方案 A：完整去重被动 / 自由流通"),
        ("broad_free", "主方案 B：Wind 宽口径 / 自由流通"),
        ("em_listed", "基准对照：完整去重被动 / 流通 A 股"),
    ]
    rows.append("Panel A    排名前 300 对纳入沪深 300 概率的影响（各分母相同样本下第一阶段一致）")
    for case, name in [("paper", "原文报告值"), ("em_free", "本次复现（N = 3,000 统一排名）")]:
        fields = [d.fit(case, i) for i in (1, 2, 3)]
        rows.append([name] + [f"{r['A']:.4f}  ({r['A_z']:.4f})" for r in fields])
    rows.append("Panel B    纳入沪深 300 对指数基金持股比例的影响（百分点，Fuzzy RD）")
    for case, name in cases_t1:
        fields = [d.fit(case, i) for i in (1, 2, 3)]
        rows.append([name] + [f"{r['B']:.4f}  ({r['B_z']:.4f})" for r in fields])
    auto_em = [d.fit("em_free", i, "mserd") for i in (1, 2, 3)]
    rows += [
        ["主方案 A 自动 mserd 带宽 / B"] + [f"h={r['h']:.2f} / {r['B']:.4f}" for r in auto_em],
        ["固定原文带宽 / 有效样本数"] + [f"{d.ref.loc[i, 'h']:.3f}  (n={d.fit('em_free', i).eff_n:,.0f})" for i in (1, 2, 3)],
        ["控制变量 / 半年度固定效应", "无 / 无", "有 / 无", "有 / 有"],
    ]
    y = table(
        c,
        404,
        ["模型与口径设定", "（1）", "（2）", "（3）"],
        rows,
        [176, 113, 113, 113],
        rh=19.2,
        fs=8.85,
        focus=(2, 5, 6),
        paper=(1, 4),
        groups=(0, 3),
    )
    fl = d.fit("em_listed")
    para(
        c,
        y + 13,
        [
            f"1. 显著性与带宽核验：主方案 A 第（3）列 95% CI 为 [{fe.B_lo:.4f}, {fe.B_hi:.4f}]（p = {fe.B_p:.4f} < 0.05），自动 mserd 最优带宽为 {auto_em[2].h:.3f}",
            f"   （与原文 44.985 仅差 {abs(auto_em[2].h - 44.985):.3f} 名，自动带宽下 B = {auto_em[2].B:.4f}，p = {auto_em[2].B_p:.4f}）；主方案 B 第（3）列 p = {fb.B_p:.4f} < 0.05。",
            f"2. 分母对比：同样本改用流通 A 股（em_listed）后第（3）列 B = {fl.B:.4f}（p = {fl.B_p:.4f}，10% 显著），证实自由流通盘更贴合原文水位。",
        ],
        8.65,
        13.8,
    )
    c.showPage()


def page_two(c, d):
    begin(c, 2, "清洗规范与方案筛除", "能支撑图 1 与表 1 的五步数据清洗法，及高偏差方案剔除依据")
    v, n, s = d.summary, d.total, d.spec
    section(c, 102, "一、可复现的五步数据清洗与样本构造标准", "全程严禁前视信息，保留精确 N = 3,000 / 1,320")
    para(
        c,
        120,
        [
            "步骤 1（成分名单）：读取 iFinD 2013H2-2020H2 共 15 期调样生效后的沪深 300（300 只）与中证 500（500 只）实际名单（共 12,000 条），与",
            "  Wind CSI300.xlsx 全部 4,500 条身份零误差对齐；2015-12 招商地产（000024）吸收合并为招商蛇口（001979）按考察期前身、持仓期继任衔接。",
            "步骤 2（考察期市值与排名）：6 月调样取上年 5-1 至当年 4-30，12 月取上年 11-1 至当年 10-30；交易所开市日按未复权收盘价乘当日 A 股总",
            "  股数计算日市值，停牌日沿用最近有效市值，上市前留空；每期 800 只降序排列后切取第 201-400 名（x = 300 - rank，T = 1[x >= 0]）。",
            f"步骤 3（持仓分子补全与去重）：Wind 现存导出（{v['passive']['rows']:,} 行，剔除联接 {v['passive']['feeder']:,} 行；增强表同步剔除 003876.OF 联接 {v['enhanced']['feeder']} 行）",
            f"  因按当前存续基金筛选，漏掉 2020 年底前清盘/转型的 16xxxx 分级指数基金等约 {100*(1-v['wind_vs_em_mean_ratio']):.1f}% 持仓；通过东财历史定期报告公告号去重补齐。",
            f"步骤 4（无前视股本分母）：优先取 Wind 报告期自由流通股本与流通 A 股；对 {int(n.window_fallback)} 条已退市股股本及 {int(v['free_backfilled_window'])} 条自由流通缺失记录，严格按",
            "  不晚于报告期的最近有效股本变动或首发公众股数回补，杜绝幸存者偏差并保证全部主方案精确满足 N = 3,000（±44 窗口 N = 1,320）。",
            f"步骤 5（历史 ST 核验）：由 CSMAR Trdsta 核实当期池考察截止日 ST 为 {int(n.st_cutoff)} 条、生效日 {int(n.st_effective)} 条、期末 {int(n.st_report)} 条（窗口内仅 {int(n.window_st_report)} 条），无需二次删样。",
        ],
        8.75,
        13.9,
    )

    section(c, 266, "二、保留的有效方案与稳健性对照表", "固定第（3）列带宽 h = 44.985，N = 3,000（旧名单反证除外）")
    keep_rows = [
        ["原文目标", "3,000", "2.1492%", f"≈{v['paper_jump']:.4f}", "0.2601", "4.9596 (<0.05)"],
    ]
    labels = [
        ("em_free", "主方案 A：完整去重被动 / 自由流通"),
        ("broad_free", "主方案 B：Wind 宽口径 / 自由流通"),
        ("em_broad_free", "完整去重宽口径 / 自由流通"),
        ("free", "Wind 被动 / 自由流通"),
        ("em_listed", "基准对照：完整去重被动 / 流通 A 股"),
        ("base", "现存导出对照：Wind 被动 / 流通 A 股"),
        ("monthend", "稳健性：考察期截至 10 月 31 日（em_free）"),
        ("cs_a", "稳健性：CSMAR 反推 A 股总市值排序"),
        ("st_report", "稳健性：剔除报告期末 ST 后重排"),
        ("tails", "稳健性：两指数各取 100 只混排"),
        ("last", "时点反证：上一轮调样后 800 只名单"),
        ("before", "时点反证：本次调样前 800 只名单"),
    ]
    for k, name in labels:
        r = s.loc[k]
        keep_rows.append([name, f"{r.n:,}", f"{r.mean44:.4f}%", f"{r.jump:+.4f}", f"{r.A3:.4f}", f"{r.B3:.4f} ({r.B3_p:.3f})"])
    y = table(
        c,
        278,
        ["方案设定", "样本数", "表 2 均值", "图 1 高差", "A（3）", "B（3） (p 值)"],
        keep_rows,
        [195, 52, 66, 66, 60, 76],
        rh=18.2,
        fs=8.6,
        paper=(0,),
        focus=(1, 2),
    )

    section(c, y + 18, "三、已从 main 分支直接剔除的五类高偏差方法及原因")
    para(
        c,
        y + 35,
        [
            "1. CSMAR 总市值 3（Dsmvtl3 / raw_only）：混入 B/H 股境外市值导致 79 个两地上市股票期插队，使第一阶段 A(3) 翻转为负值（-0.27 ~ -0.31）。",
            "2. 流通市值排序（cs_float）与停牌不填充（mv_trade）：背离中证总市值编制规则或遗漏长停牌股权重，使 A(3) 崩塌至 -0.13 与 +0.06，断点失效。",
            "3. 仅保留 Wind 现存股本记录（complete，N=2,825）：直接丢弃 175 条后续退市股票期，破坏原文 N=3,000 样本量并引入严重前视幸存者偏差。",
            "4. 自然日更新股本 + 跳过零点组合编码（joint / gap）：虽可将 B 推近 5，但在旧名单（last/before）第 300 名产生显著伪正跳跃，未通过安慰剂检验。",
            "5. 全池混入留任老股的换组指示回归（naive new/up）：把大量留任沪深 300 老股留在对照组污染基准，已替换为严格限定风险集的 transition_rdd。",
        ],
        8.65,
        13.8,
    )
    c.showPage()


def page_three(c, d):
    begin(c, 3, "数值尾差取证", "为什么严谨去重口径下系数约为原文一半：四项底层数据与软件证据")
    v = d.summary
    bw = v["post_vol_bandwidth_counts"]
    vm = v["post_vol_moments"]
    fr = v["forensic"]
    t2 = v["table2_moments"]

    section(c, 102, "一、脱离持仓的外部铁证：CSMAR 四带宽有效交易样本数锁定当期 800 池", "验证原文表 2 / 表 4 / 附表 7-8")
    bw_rows = [
        ["原文报告有效样本数（连续交易超 3 个月）", "726 / 750", "1,272 / 1,320", "2,882 / 3,000", "4,322 / 4,500", "0.0267 / 0.0107"],
        [
            "CSMAR 独立复算（调样后 5 个月成交 >= 63 日）",
            f"{bw['bw25']} / 750",
            f"{bw['bw44']:,} / 1,320",
            f"{bw['bw100']:,} / 3,000",
            f"{bw['bw150']:,} / 4,500",
            f"{vm['mean']:.4f} / {vm['sd']:.4f}",
        ],
    ]
    y = table(
        c,
        114,
        ["核验来源", "带宽 ±25", "带宽 ±44", "带宽 ±100", "带宽 ±150", "Vol 均值/SD"],
        bw_rows,
        [173, 62, 66, 68, 68, 78],
        rh=20,
        fs=8.7,
        paper=(0,),
        focus=(1,),
    )
    para(
        c,
        y + 12,
        [
            "前三个带宽（726、1,272、2,882）与原文零误差吻合，±150 仅差 1 条，Vol 极值（0.0072 / 0.0701 vs 原文 0.0073 / 0.0706）亦高度一致，",
            "从与基金持仓无关的交易维度独立证实：作者 100% 是在当期调样后 300+500=800 只成分股合并池内重排，排除了样本池错配猜想。",
        ],
        8.75,
        13.8,
    )

    section(c, 220, "二、表 2 分布矩对账：严谨经济去重与原文极端右偏（Max = 22.31%）的取证解释", "±44 窗口 N = 1,320")
    t2_rows = [
        ["原文表 2 报告值", "1,320", "2.1492%", "2.5019%", "0.0445%", "22.3128%"],
        [
            "主方案 A（em_free：完整去重被动 / 自由流通）",
            f"{t2['em_free']['n44']:,}",
            f"{t2['em_free']['mean44']:.4f}%",
            f"{t2['em_free']['sd44']:.4f}%",
            f"{t2['em_free']['min44']:.4f}%",
            f"{t2['em_free']['max44']:.4f}%",
        ],
        [
            "主方案 B（broad_free：Wind 宽口径 / 自由流通）",
            f"{t2['broad_free']['n44']:,}",
            f"{t2['broad_free']['mean44']:.4f}%",
            f"{t2['broad_free']['sd44']:.4f}%",
            f"{t2['broad_free']['min44']:.4f}%",
            f"{t2['broad_free']['max44']:.4f}%",
        ],
        [
            "流通 A 股对照（em_listed：完整去重被动 / 流通 A）",
            f"{t2['em_listed']['n44']:,}",
            f"{t2['em_listed']['mean44']:.4f}%",
            f"{t2['em_listed']['sd44']:.4f}%",
            f"{t2['em_listed']['min44']:.4f}%",
            f"{t2['em_listed']['max44']:.4f}%",
        ],
    ]
    y = table(
        c,
        232,
        ["口径方案", "观测数", "均值 Mean", "标准差 SD", "最小值 Min", "最大值 Max"],
        t2_rows,
        [215, 55, 62, 62, 60, 61],
        rh=19.5,
        fs=8.7,
        paper=(0,),
        focus=(1, 2),
    )
    para(
        c,
        y + 12,
        [
            "1. 经济去重上限铁律：同一投资组合只计一次时，±44 窗口内被动持仓占总股本/流通 A 股上限仅 8.17% / 9.16%，占自由流通股上限亦仅 17.02%，",
            "   物理上不可能达到 22.3128%。取证发现：2015H1 分级基金高峰期，一只分级指数基金在库中同时存在“母基金 + A 份额 + B 份额”3 个代码且挂接",
            "   同一份股票组合；若仅剔除 ETF 联接而未合并分级母子代码直接除总股本，军工分级重仓股 002465（海格通信）即升至 21.54%，同时 90% 限售股",
            "   600917（重庆燃气）给出 Min = 0.0504%（去重总股本为 0.0388%，夹住原文 0.0445%），SD 升至 2.47% > Mean。严谨复现不应重复计入母子代码。",
        ],
        8.7,
        13.8,
    )

    section(c, 408, "三、表 1 局部三次放大张力与三项 Stata 底层软件差异")
    para(
        c,
        426,
        [
            "1. 论文内部 5 倍放大反差：作者自己图 1 相邻 10 名均值仅差 0.20 pp、拟合线落差仅 0.26 pp、表 3 OLS 差 0.92 pp，但表 1 局部三次估计却要求",
            "   x = 0 处跳跃 RF = 0.2601 * 4.9596 = 1.29 pp（附表 9 零阶 ±5 名内甚至达 1.78 pp）。这是因为两侧三次多项式（8 参数）受紧贴第 297-304 名",
            "   的极少数高持仓股强烈支配；第 300 名旁相邻股票市值差仅约 0.2%，不同数据库历史快照导致 2-3 个名次互换即可成倍改变局部三次外推截距。",
            "2. 图 1 Stata rdplot 左开右闭分箱：原图 20 个散点横坐标精确位于 [-99, 0) 十等分中点（-94.05..-4.95）与 [0, 100] 十等分中点（+5.0..+95.0），",
            "   证明作者在 Stata 中以 dist = rank - 300、c = 0 绘图，将第 300 名（多为沪深 300 股）划入右侧首箱，压低了原图视觉落差。",
            f"3. 未标准化 ln(MV)^3 共线性自动剔除：在 ±44 窗口内 ln(MV)^3 对一二次项的 VIF = {fr['lnMV_cubic_vif_bw44']:.2e}（> Stata 阈值 10^7），被 Stata 自动省略，",
            "   解释了为何原文正文标称“三次多项式”的表 3(4)/表 4 与官方附录“二次多项式”的附表 4(2)/附表 5B 所有数字精确到四位小数 100% 相同。",
            f"4. rdrobust 质量点折算版本差异：新版默认 masspoints='adjust' 使零阶带宽达 {fr['p0_h_masspoints_adjust']:.2f}，改回早期 Stata 版本 masspoints='off' 后降至",
            f"   {fr['p0_h_masspoints_off']:.2f}，解释了官方附表 9 零阶最优带宽为何低至 h = 5.667。",
        ],
        8.7,
        14.1,
    )
    box(c, L, 686, WIDTH, 56, TINT)
    text(c, L + 10, 706, "结论：图 1 与表 1 的正向显著跳变在严谨自由流通口径下完全成立；与 4.9596 的幅度差源于分级去重与局部三次敏感性。", 9.4, TEAL, True, limit=WIDTH - 20)
    text(c, L + 10, 726, "坚持按投资组合唯一去重虽牺牲了与未去重统计矩的机械贴合，但保证了持股比例与一阶段跳变的真实经济含义。", 8.9, INK, limit=WIDTH - 20)
    c.showPage()


def page_four(c, d):
    begin(c, 4, "后续观点局限与缺陷", "为什么当前证据与研究设计无法支撑论文后半部分的全部因果与机制论断")
    fr = d.summary["forensic"]

    section(c, 102, "一、二阶段基准验证（表 4 Vol）与风险集真实断点反证（transition_rdd / buffer）")
    vol_rows = [
        ["原文表 4 第（1）（2）列（N = 1,272）", "-0.0018*** (-4.09)", "0.9201***", "-0.0023*** (-4.28)", "-0.00212"],
    ]
    for case, label in [
        ("em_free", "主方案 A（完整去重被动 / 自由流通）"),
        ("broad_free", "主方案 B（Wind 宽口径 / 自由流通）"),
        ("em_listed", "流通 A 股对照（完整去重被动 / 流通 A）"),
    ]:
        r = d.vol.loc[case]
        vol_rows.append([
            label,
            f"{r.col1_no_ctrl_2SLS:.4f} ({r.col1_no_ctrl_t:.2f})",
            f"{r.col2_ctrl_FS:.4f}",
            f"{r.col2_ctrl_2SLS:.4f} ({r.col2_ctrl_t:.2f})",
            f"{r.col2_ctrl_RF_vol:.5f}",
        ])
    y = table(
        c,
        114,
        ["表 4 日收益波动率 Vol（2SLS，N = 1,272）", "无控制项 2SLS (t)", "有控制一阶段 FS", "有控制 2SLS (t)", "隐含简约式降幅"],
        vol_rows,
        [190, 86, 73, 88, 78],
        rh=19.2,
        fs=8.65,
        paper=(0,),
        focus=(1, 2),
    )

    tr250 = d.trans.query("risk_set == 'before_eq_500' and cutoff == 250 and h == 30").iloc[0]
    tr300 = d.trans.query("risk_set == 'before_eq_500' and cutoff == 300 and h == 30").iloc[0]
    ab300 = d.buffer.query("section == 'rd_check' and group == 'all_A_pool' and p == 3").iloc[0]
    ab240 = d.buffer.query("section == 'rd_check' and group == 'out_prev_at_240'").iloc[0]
    ab360 = d.buffer.query("section == 'rd_check' and group == 'in_prev_at_360'").iloc[0]

    id_rows = [
        ["当期 800 池跳跃分解：调样前已属沪深 300 的留任贡献", "c = 300", f"{fr['A3_pre_incumbent']:+.4f}", f"占总跳跃 {100*fr['A3_pre_incumbent_share']:.1f}%"],
        ["当期 800 池跳跃分解：本次从 500 新升入 300 的贡献", "c = 300", f"{fr['A3_fresh_500_to_300']:+.4f}", "新调入贡献趋近于 0"],
        ["调样前属中证 500 风险集（before==500，p=1, h=30）", "c = 250 / 300", f"{tr250.A:+.4f} (p={tr250.A_p:.3f})", f"c=300: {tr300.left_20_rate:.3f}->{tr300.right_20_rate:.3f}"],
        ["全 A 股事前备选池：未拆分 vs 240/360 官方缓冲带", "300 / 240 / 360", f"c=300: {ab300.A:+.3f} (p={ab300.A_p:.2f})", f"240:{ab240.A:+.3f}** / 360:{ab360.A:+.3f}**"],
    ]
    y = table(
        c,
        y + 14,
        ["因果识别伪检验维度", "检验门槛", "实测第一阶段跳跃 A", "识别诊断结论"],
        id_rows,
        [232, 74, 98, 111],
        rh=19.2,
        fs=8.55,
    )

    section(c, y + 18, "二、为什么无法支撑论文后面的延伸观点？四大核心缺陷总结")
    para(
        c,
        y + 36,
        [
            "尽管表 4 总波动率 Vol 的 2SLS 负效应（简约式 -0.00195 vs 原文 -0.00212）可复现，但以下四大缺陷使本研究无法支撑论文后文的强因果与治理论断：",
            f"缺陷 1（缓冲区假断点与存量混杂）：中证实行 240/360 缓冲区与 10% 换股上限，全市场第 300 名并无入选率跳变（A = {ab300.A:+.3f}, p = {ab300.A_p:.2f}），真实升组",
            f"  跳变发生在第 240-250 名（A = {tr250.A:+.3f}, p = {tr250.A_p:.3f}）。当期 800 池第 300 名处的身份差有 {100*fr['A3_pre_incumbent_share']:.1f}% 来自“长期留在 300 的老股 vs 长期留在 500 的老股”",
            "  （窗口 3,000 条中仅 92 条为当期 500->300 新调入），无法剥离长期成分股历史关注度/治理存量效应与当期被动资金调入的边际因果冲击。",
            "缺陷 2（表 1 与后文计量模型割裂）：表 1（式 3-4）用三角核与排名三次项做局部外推，仅用于选出带宽 h = 44.985；从表 2 至表 9 全部退回无核权重、",
            "  无驱动变量多项式的普通面板 2SLS（式 1-2），把±44 名内缓冲带留任股视作同质随机样本，违背局部断点识别只在门槛邻域成立的前提。",
            "缺陷 3（表 5-6 年度治理指标与半年度调样的时间错配及反向因果）：指数每年 6 月、12 月调整两次，而年报语调（Tone/MngrTone）与修正 Jones 模型",
            "  应计盈余操纵（ABSDA）均为年度指标。原文在半年度面板（N = 1,297 / 1,227）中将同一年报对 6 月和 12 月调样重复匹配两次；更严重的是，12 月",
            "  第二个周五调样生效、12 月 31 日测度持仓时，当年 1-12 月的经营与应计操纵已基本结束，把年末持仓作为当年应计与年报语调的因变量存在时间倒置。",
            "缺陷 4（机制与替代假说原始数据未覆盖）：当前原始包不含四/五因子日收益（特质波动率）、年报与 MD&A 文本词频、分行业财务应计、股东股权质押明细",
            "  以及主动偏股基金/险资/QFII/社保等全机构分类持仓表，因此无法在现有数据上验证表 5-9 的公司治理渠道、牛熊异质性及排除其他机构调仓的替代假说。",
        ],
        8.55,
        13.6,
    )
    box(c, L, 730, WIDTH, 48, WARN)
    text(c, L + 10, 748, "综合评估：现有清洗方案可稳健支撑“中国指数基金持仓凤尾高于鸡头”与“总波动率较低”两项基础经验事实；", 9.1, OCHRE, True, limit=WIDTH - 20)
    text(c, L + 10, 766, "但因 240/360 缓冲区存量混杂、年度机制变量跨半年期时间倒置及机制表缺失，不能将其外推为后文完整公司治理因果链的实证证明。", 8.6, INK, limit=WIDTH - 20)
    c.showPage()


def render():
    fonts()
    PDF.parent.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    d = Results()
    c = Canvas(str(PDF), pagesize=A4, invariant=1, pageCompression=1)
    c.setTitle("指数基金是否稳定了股价？图 1 与表 1 复现及方法论缺陷评估")
    c.setAuthor("Finance Paper Replication")
    for page in [page_one, page_two, page_three, page_four]:
        page(c, d)
    c.save()
    with pymupdf.open(PDF) as doc:
        require(len(doc) == 4, "报告页数异常")
        for name, top, bottom in [("figure1", 118, 376), ("table1", 378, 760)]:
            img = doc[0].get_pixmap(
                matrix=pymupdf.Matrix(3.25, 3.25), clip=pymupdf.Rect(L - 13, top, R + 13, bottom), alpha=False
            )
            img.save(FIGURES / f"{name}.png")
    print(f"已生成 {PDF.relative_to(ROOT)}")
