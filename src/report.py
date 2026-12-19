"""Three-page Chinese report. Reads the released aggregate results only."""

import json
from io import BytesIO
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
INK, TEAL, OCHRE = "#152F44", "#006E69", "#A0522A"
DIM, RULE, GRID, TINT, FAINT = "#43596A", "#97ADB5", "#D9E3E6", "#E8F5F2", "#F0F4F6"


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
        self.points = pd.read_csv(TABLES / "figure1_points.csv").query("case == 'base'")
        self.curves = pd.read_csv(TABLES / "figure1_curves.csv").query("case == 'base'")
        self.pixels = pd.read_csv(REF / "figure1_line_pixels.csv")
        self.periods = pd.read_csv(TABLES / "periods.csv")
        self.total = self.periods.select_dtypes("number").sum()
        self.flows = pd.read_csv(TABLES / "flows.csv").set_index(["timing", "scope", "origin", "post"])

    def fit(self, case, col=3, rule="published_h"):
        return self.ref.loc[col] if case == "paper" else self.t.loc[(case, rule, col)]


def text(c, x, y, s, fs=10, color=INK, bold=False, align="left", limit=None):
    s, font = str(s), "Strong" if bold else "Body"
    width = pdfmetrics.stringWidth(s, font, fs)
    if limit and width > limit:
        ratio = limit / width
        require(ratio >= 0.90, f"文字过长 {s!r} ({ratio:.2f})")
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


def para(c, y, lines, fs=9.6, dy=16, color=DIM):
    for n, line in enumerate(lines):
        text(c, L, y + n * dy, line, fs, color, limit=WIDTH)


def begin(c, num, topic, title):
    key = str(num)
    c.bookmarkPage(key)
    c.addOutlineEntry(topic, key, 0)
    text(c, L, 31, "指数基金是否稳定了股价？", 10.1, TEAL, True)
    text(c, R, 31, f"申宇等（2026）    /    {topic}", 9.1, DIM, align="right")
    rule(c, L, 42, R, 42, INK, 0.75)
    text(c, L, 76, title, 19.5, INK, True, limit=WIDTH)
    rule(c, L, 798, R, 798, RULE, 0.55)
    text(c, L, 817, "《金融研究》2026 年第 2 期，第 188 至 206 页     /     图 1 与表 1 复现", 8.3, DIM)
    text(c, R, 817, f"0{num}   /   03", 8.8, TEAL, True, "right")


def section(c, y, title, aside=""):
    text(c, L, y, title, 12, INK, True)
    text(c, R, y, aside, 8.5, DIM, align="right")


def table(c, y, labels, rows, widths, rh=21, fs=9.5, focus=(), paper=(), groups=()):
    edges = L + np.r_[0, np.cumsum(widths)] * WIDTH / sum(widths)
    for i, values in enumerate([labels, *rows], -1):
        header = i == -1
        group = i in groups
        if header or i in focus or group:
            box(c, L, y, WIDTH, rh, TINT if i in focus else FAINT if header else "#F6F8F9")
        rule(c, L, y, R, y, INK if header else RULE if group else GRID, 0.65 if header else 0.4)
        if group:
            text(c, L + 6, y + rh * 0.5 + 3.2, values, fs - 0.2, DIM, True)
        else:
            require(len(values) == len(labels) == len(widths), "表格列数不一致")
            for j, value in enumerate(values):
                color = DIM if header else TEAL if i in focus else OCHRE if i in paper else INK
                text(
                    c,
                    edges[j] + 6 if j == 0 else edges[j + 1] - 6,
                    y + rh * 0.5 + fs * 0.34,
                    value,
                    fs - 0.35 if header else fs,
                    color,
                    header or i in focus,
                    "left" if j == 0 else "right",
                    edges[j + 1] - edges[j] - 11,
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
    section(c, 138, "图 1    排名断点两侧的指数基金持股比例")
    for offset, label, color, hollow in [(R - 150, "主方案", TEAL, False), (R - 76, "论文估读", OCHRE, True)]:
        rule(c, offset, 134, offset + 18, 134, color, 1.15)
        point(c, offset + 9, 134, 2.1, color, hollow)
        text(c, offset + 24, 137, label, 8.7, color)
    left, right, top, bottom = L + 37, R - 9, 158, 312

    def xx(v):
        return left + (v + 100) * (right - left) / 200

    def yy(v):
        return bottom - (v - 0.8) * (bottom - top) / 2.1

    for key in np.arange(0.8, 2.9, 0.4):
        y = yy(key)
        rule(c, left, y, right, y, GRID)
        text(c, left - 7, y + 3, f"{key:.1f}%", 8, DIM, align="right")
    rule(c, left, bottom, right, bottom, RULE)
    for t in range(-100, 101, 25):
        text(c, xx(t), bottom + 13, t, 8.3, INK, align="center")
    c.setDash(3, 2)
    rule(c, xx(0), top, xx(0), bottom, RULE, 0.9)
    c.setDash()
    for data, col, hollow in [(d.pixels, OCHRE, True), (d.curves, TEAL, False)]:
        for side in ("left", "right"):
            if hollow:
                use = data[(data.paper_x < 0) == (side == "left")]
                x = np.linspace(-99, 0, 250) if side == "left" else np.linspace(0, 100, 250)
                y = np.polyval(np.polyfit(use.paper_x, use.paper_y, 3), x)
            else:
                use = data[data.side.eq(side)]
                x, y = use.x.to_numpy(), use.holding.to_numpy()
            path = c.beginPath()
            path.moveTo(xx(x[0]), H - yy(y[0]))
            for x1, y1 in zip(x[1:], y[1:]):
                path.lineTo(xx(x1), H - yy(y1))
            c.setStrokeColor(HexColor(col))
            c.setLineWidth(1.25 if hollow else 1.55)
            c.drawPath(path)
        for dot in d.points.itertuples():
            x, y = (dot.paper_x, dot.paper_y) if hollow else (dot.x, dot.holding)
            point(c, xx(x), yy(y), 2.05, col, hollow)
    text(c, (left + right) / 2, 342, "市值排名减 300（大市值在左）", 8.8, DIM, align="center")
    g = d.spec.loc["base"]
    para(
        c,
        362,
        [
            f"主方案左、右截距分别为 {g.left:.4f}% 和 {g.right:.4f}%，相差 {g.jump:.4f} 个百分点。原图估读高差约为 {d.summary['paper_jump']:.4f} 个百分点。",
            "每 10 个名次合为一点，每点 150 条观测。三角核带宽为 100，断点两侧分别拟合三次多项式。",
        ],
        9.0,
        14.2,
    )


def table_one(c, d):
    section(c, 407, "表 1    指数断点与上市公司指数基金持股比例", "每列 3,000 条观测，括号内为企业聚类 z 值")
    rows = []
    for panel, label in [
        ("A", "Panel A    排名前 300 对沪深 300 成分身份的影响（概率变化）"),
        ("B", "Panel B    纳入沪深 300 对指数基金持股比例的影响（百分点）"),
    ]:
        rows.append(label)
        for case, name in [("paper", "原文"), ("base", "主方案"), ("joint", "推测方案")]:
            fields = [d.fit(case, i) for i in (1, 2, 3)]
            rows.append([name] + [f"{r[panel]:.4f}   ({r[panel + '_z']:.4f})" for r in fields])
    rows += [
        ["原文带宽"] + [f"{v:.3f}" for v in d.ref.h],
        ["控制变量", "无", "有", "有"],
        ["半年度固定效应", "无", "无", "有"],
        ["带宽内样本数"]
        + [f"{d.fit('base', i).eff_n:,.0f}  /  {d.fit('joint', i).eff_n:,.0f}" for i in (1, 2, 3)],
    ]
    y = table(
        c,
        420,
        ["设定", "（1）", "（2）", "（3）"],
        rows,
        [110, 135, 135, 135],
        rh=21,
        fs=9.8,
        focus=(2, 6),
        paper=(1, 5),
        groups=(0, 4),
    )
    fit, guess = d.fit("base"), d.fit("joint")
    para(
        c,
        y + 18,
        [
            "带宽内样本数按主方案 / 推测方案列示。主方案以第 300 名为零。推测方案将第 300 和 301 名置于 +1 和 -1，",
            "并改用自然日、完整月末及停牌时更新的股本。两者均按原文带宽估计。图 1 高差与 Panel A 的单位不同。",
            f"主方案 B（3）的 95% 置信区间为 [{fit.B_lo:.4f}, {fit.B_hi:.4f}]，p = {fit.B_p:.4f}。推测方案 p = {guess.B_p:.4f}。",
            "两者均未达到 5% 显著性水平。推测方案用于检验前期反推的参数，尚无作者程序可确认。",
        ],
        8.95,
        15,
    )


def results_page(c, d):
    begin(c, 1, "复现结果", "图 1 的断点高差接近原图，持股水平偏低")
    spec, main, ref = d.spec.loc["base"], d.fit("base"), d.fit("paper")
    para(
        c,
        97,
        [
            f"2013 年 12 月至 2020 年 12 月的 15 次调样共形成 3,000 条观测，涉及 {d.summary['firms']} 只股票。",
            f"20 组持股比例均低于原图，平均差 {spec.bin_mae:.4f} 个百分点。B（3）为 {main.B:.4f} 个百分点，论文为 {ref.B:.4f} 个百分点。",
        ],
        9.8,
        15.6,
    )
    chart(c, d)
    table_one(c, d)
    c.showPage()


def membership_page(c, d):
    begin(c, 2, "名单与换组", "本期调样后的 800 只股票更符合图表特征")
    s, p, n = d.spec, d.periods, d.total
    last, before, base = s.loc["last"], s.loc["before"], s.loc["base"]
    para(
        c,
        98,
        [
            "每期将 iFinD 的沪深 300 和中证 500 名单合并，按调样前 12 个月的日均市值降序排出第 1 至 800 名。",
            "取第 201 至 400 名。排名前 300 记 T = 1，调样后实际属于沪深 300 记 D = 1，保留两者不一致的观测。",
        ],
    )
    section(c, 145, "用不同日期的名单排名", "市值、持仓、控制项和带宽保持一致")
    rows = []
    for key, name in [
        ("base", "本期调样后"),
        ("last", "上一轮调样后"),
        ("before", "本次调样前"),
        ("tails", "本期两指数各取 100 只后重排"),
    ]:
        g = s.loc[key]
        rows.append([name, f"{g.n:,}", g.out_of_post, f"{g.jump:+.4f}", f"{g.A3:.4f}", f"{g.B3:.4f}"])
    y = table(
        c,
        156,
        ["排名名单", "回归样本", "已离开两指数", "图 1 高差", "A（3）", "B（3）"],
        rows,
        [164, 64, 76, 74, 66, 71],
        rh=22,
        fs=9.45,
        focus=(0,),
    )
    para(
        c,
        y + 18,
        [
            "每种名单先取 3,000 条。两份旧名单各缺 3 条持仓，回归只用完整记录。“已离开两指数”按剔除缺失前计数。",
            f"即使让缺失持股比在 0% 至 100% 间任意变动，固定排名下两种旧名单的高差最多为 {last.jump_max:.4f} 和 {before.jump_max:.4f} 个百分点。",
            f"只比较新文件能覆盖的 14 次相邻调样，当期与上一轮的高差分别为 {s.loc['post14', 'jump']:+.4f} 和 {s.loc['last14', 'jump']:+.4f} 个百分点。",
            f"当期两指数分别取尾部和头部各 100 只后再混排，只替换了 {s.loc['tails', 'new_in_window']} 条观测。现有结果无法区分这两种取样顺序。",
        ],
        9.05,
        15,
    )
    section(c, 356, "调样前后，股票如何换组", "15 期合计，单位为股票期")
    matrix = []
    for origin, name in [(300, "沪深 300"), (500, "中证 500"), (0, "两指数之外")]:
        row = [name]
        for dest in [300, 500, 0]:
            row.append(f"{d.flows.loc[('before', 'all', origin, dest), 'n']:,}" if origin or dest else "-")
        matrix.append(row)
    table(
        c,
        368,
        ["调样前所属", "调样后沪深 300", "调样后中证 500", "调样后两指数之外"],
        matrix,
        [125, 130, 130, 130],
        rh=21.5,
        fs=9.7,
    )
    newly = int(n.before_up + n.before_external_in)
    para(
        c,
        473,
        [
            f"沪深 300 新入 {newly} 次，其中 {int(n.before_up)} 次来自调样前的中证 500，另有 {int(n.before_external_in)} 次来自两指数之外。反向换组 {int(n.before_down)} 次。",
            f"直接比较 iFinD 的 14 对相邻名单，500 转入 300 共 {p.last_up.iloc[1:].sum()} 次，300 转入 500 共 {p.last_down.iloc[1:].sum()} 次。补入首期上一轮名单后为",
            f"{int(n.last_up)} 次和 {int(n.last_down)} 次。上轮至本轮之间可能有临时调整。把本期 300 和上轮 500 直接拼接，去重后每期仅余",
            f"{s.loc['mixed', 'pool_min']} 至 {s.loc['mixed', 'pool_max']} 只。表中只统计至少有一端在指数内的股票，不对全市场排名。",
        ],
        9.35,
        15.5,
    )
    section(c, 558, "把换组当作处理变量会得到什么结果", "主方案 3,000 条观测，固定第（3）列带宽")
    rows = []
    for k, label in [
        ("base", "调样后属于沪深 300，含留任"),
        ("new", "本次新入沪深 300"),
        ("up", "从调样前中证 500 转入沪深 300"),
        ("last_up", "从上轮中证 500 转入本期沪深 300"),
    ]:
        z = d.fit(k)
        rows.append([label, f"{s.loc[k, 'treatment_n']:,}", f"{z.A:.4f}", f"{z.A_z:.4f}"])
    table(
        c,
        570,
        ["令 D = 1 的条件", "窗口内次数", "A（3）", "聚类 z 值"],
        rows,
        [236, 91, 94, 94],
        rh=21,
        fs=9.6,
        focus=(0,),
    )
    para(
        c,
        695,
        [
            f"主样本中有 {base.mismatch} 条观测的排名与实际身份不一致。若仅记录从中证 500 转入的股票，第一阶段接近零，",
            "此时用持股比例的跳跃除以第一阶段会放大估计误差。论文更符合保留全部本期成分身份的做法。",
        ],
        9.5,
    )
    rule(c, L, 731, R, 731, GRID)
    para(
        c,
        750,
        [
            "名单来源为同花顺 iFinD。Wind 核对全部 4,500 条调样后沪深 300 身份。调样前名单与首期上一轮名单用",
            "BaoStock 历史快照补充。换组按当时证券代码计算，只有 2015 年 12 月的持仓匹配使用吸收合并后的新代码。",
        ],
        8.8,
        14.6,
    )
    c.showPage()


def cleaning_page(c, d):
    begin(c, 3, "清洗与检验", "改动排名可以接近第一阶段，持股差距仍在")
    s, v, n = d.spec, d.summary, d.total
    section(c, 109, "主方案的取数和清洗步骤", "市值排序、持仓分母和回归控制变量分别构造")
    para(
        c,
        130,
        [
            "6 月调样取上年 5 月 1 日至当年 4 月 30 日，12 月取上年 11 月 1 日至当年 10 月 30 日。开市日按未复权",
            "收盘价乘当日 A 股总股数计算市值。停牌沿用前值，上市前留空。市值相同按证券代码升序排列。",
            f"Wind 被动持仓共 {v['passive']['rows']:,} 条，剔除 {v['passive']['feeder']:,} 条 ETF 联接持仓。保留沪深 A 股后按基金、股票和",
            f"报告期核对唯一性。持股数量求和后除以期末流通 A 股股数，再乘 100。分母缺失 {int(n.fallback)} 条，用同期历史",
            f"股本补齐，其中 {int(n.window_fallback)} 条进入窗口。12,000 条均有被动基金持股数据。主方案不含指数增强基金。",
            "表 1 采用三角核和两侧三次多项式。第（2）列加入日均市值对数的一至三次项及调整前一月末流通市值",
            "的对数。第（3）列另加半年度固定效应。B 等于同一带宽内持股比例的条件跳跃除以 A。",
        ],
        9.5,
        15.3,
    )
    section(c, 257, "清洗方案对照", f"共 {len(s)} 组，表内选列关键结果。高差和 B 的单位为百分点")
    rows = [
        ["论文", "3,000", f"约 {v['paper_jump']:.4f}", f"{d.fit('paper').A:.4f}", f"{d.fit('paper').B:.4f}"]
    ]
    for k, label in [
        ("base", "主方案"),
        ("joint", "推测方案"),
        ("weekday", "周一至周五计入休市日"),
        ("trade", "仅用有成交的交易日"),
        ("cs_total", "CSMAR 总市值 3 与流通市值控制项"),
        ("complete", "只用 Wind 分母完整的记录"),
        ("st_year", "剔除考察期内曾 ST 的股票再排名"),
        ("st_report", "剔除报告期末 ST 的股票再排名"),
        ("broad", "增计指数增强基金持仓"),
        ("free", "分母改为自由流通股数"),
    ]:
        r = s.loc[k]
        rows.append([label, f"{r.n:,}", f"{r.jump:.4f}", f"{r.A3:.4f}", f"{r.B3:.4f}"])
    y = table(
        c,
        270,
        ["设定", "样本数", "图 1 高差", "A（3）", "B（3）"],
        rows,
        [205, 67, 90, 77, 76],
        rh=20,
        fs=9.45,
        paper=(0,),
        focus=(1,),
    )
    para(
        c,
        y + 17,
        [
            f"按 CSMAR 历史状态，考察截止日 ST 为 {int(n.st_cutoff)} 条，生效日 {int(n.st_effective)} 条，期末原始标记 {int(n.st_report_raw)} 条。按保千里公告校正至 {int(n.st_report)} 条，",
            f"其中窗口内 {int(n.window_st_report)} 条。主方案保留实际成分。分母完整组和自由流通股组保留原名次，剔除无效分母。",
            "CSMAR 总市值 3 计入 B 股及 H 股等市值，排序会改变。自由流通股的定义较窄，只用于对照。",
        ],
        9.1,
        15,
    )
    section(c, 595, "为什么仍无法精确复现")
    g, auto = d.fit("base"), d.fit("base", rule="mserd")
    a = d.fit("paper")
    para(
        c,
        617,
        [
            f"按周一至周五计算日均市值，A（3）恰好也为 {s.loc['weekday', 'A3']:.4f}，但 B（3）只有 {s.loc['weekday', 'B3']:.4f}。主方案让程序自动选择带宽时，",
            f"第（3）列带宽为 {auto.h:.3f}，B 为 {auto.B:.4f}。原文 A 与 B 的乘积约为 {a.A * a.B:.4f}，本次持股比例的条件跳跃只有 {g.RF:.4f}。",
            f"在完整的 12,000 条记录中，持股比上限为 {v['passive_max']:.4f}%，加上增强基金后最高为 {v['broad_max']:.4f}%。论文表 2 中同一变量",
            "的最大值为 22.3128%。在这套持仓和分母下，即使改变市值算法和样本排序，也无法得到该最大值。",
        ],
        9.45,
        16,
    )
    box(c, L, 687, WIDTH, 57, TINT)
    text(
        c,
        L + 10,
        707,
        "进一步核实作者方法，最有用的是基金清单、份额合并规则和持股比分母字段。",
        10.25,
        TEAL,
        True,
        limit=WIDTH - 20,
    )
    text(
        c,
        L + 10,
        727,
        "原文没有给出这些步骤的完整程序。现有证据支持本期名单，但没有唯一确定作者的清洗方法。",
        9.2,
        INK,
        limit=WIDTH - 20,
    )
    para(
        c,
        763,
        [
            "来源    论文第 191 至 195 页、同花顺 iFinD、Wind、CSMAR、BaoStock、Hikyuu、新浪历史行情及东方财富股本变动。",
            "股票代码和风险警示的处理依据见招商蛇口上市公告及保千里 2017-139 号公告。原图数值来自印刷图像估读。",
        ],
        8.45,
        14,
    )
    c.showPage()


def render():
    fonts()
    PDF.parent.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    d = Results()
    c = Canvas(str(PDF), pagesize=A4, invariant=1, pageCompression=1)
    c.setTitle("指数基金是否稳定了股价？图 1 与表 1 复现")
    c.setAuthor("Finance Paper Replication")
    for page in [results_page, membership_page, cleaning_page]:
        page(c, d)
    c.save()
    with pymupdf.open(PDF) as doc:
        require(len(doc) == 3, "报告页数异常")
        for name, top, bottom in [("figure1", 117, 389), ("table1", 389, 773)]:
            img = doc[0].get_pixmap(
                matrix=pymupdf.Matrix(3.25, 3.25), clip=pymupdf.Rect(L - 13, top, R + 13, bottom), alpha=False
            )
            img.save(FIGURES / f"{name}.png")
    print(f"已生成 {PDF.relative_to(ROOT)}")
