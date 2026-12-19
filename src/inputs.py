"""Read only the required fields of the iFinD, Wind and CSMAR exports."""

from __future__ import annotations

import itertools
import re
import warnings
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SOURCES = DATA / "sources"
REF = DATA / "reference"
EVENTS = {
    f"{y}H{h}": f"{y}-{'06-30' if h == 1 else '12-31'}"
    for y in range(2013, 2021)
    for h in (1, 2)
    if (y, h) >= (2013, 2)
}
KEY = ["period", "code"]
TICKER = re.compile(r"(?:[03]\d{5}\.SZ|6\d{5}\.SH)")
ST = {2, 3, 5, 6, 8, 9, 11, 12, 14, 15}  # TRDNEW_Daly数据说明.txt


def require(ok, message):
    if not ok:
        raise ValueError(message)


def members(archive):
    """Resolve GBK paths without extracting a single archive member to disk."""
    for f in archive.infolist():
        if f.is_dir():
            continue
        name = f.filename
        if not (f.flag_bits & 0x800):
            name = name.encode("cp437").decode("gbk")
        yield name, f


def read_ifind(path):
    frames, dates, seen = [], {}, set()
    with ZipFile(path) as archive:
        for name, info in members(archive):
            match = re.search(r"/CSI(300|500)/[^/]*-(\d{4}H[12])\.xlsx$", name)
            if not match:
                continue
            idx, event = int(match[1]), match[2]
            require((event, idx) not in seen, f"重复的名单文件 {name}")
            seen.add((event, idx))
            if event not in EVENTS:
                continue
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message="Workbook contains no default style.*")
                book = load_workbook(BytesIO(archive.read(info)), read_only=True, data_only=True)
            try:
                sheet = book["成分列表"]
                # iFinD exports declare A1 as the entire used range.
                sheet.reset_dimensions()
                rows = sheet.values
                header = next(rows)
                i, j = header.index("证券代码"), header.index("纳入日期")
                records = [(r[i], r[j]) for r in rows if len(r) > i and r[i] not in (None, "")]
            finally:
                book.close()
            df = pd.DataFrame(records, columns=["symbol", "joined"])
            require(
                df.symbol.str.fullmatch(TICKER).all() and df.symbol.nunique() == len(df) == idx,
                f"{name} 证券代码或数量异常",
            )
            effective = pd.to_datetime(df.joined, errors="raise").max()
            end = pd.Timestamp(EVENTS[event])
            require((effective.year, effective.month) == (end.year, end.month), f"核对调样月份 {name}")
            require(dates.setdefault(event, effective) == effective, f"两份名单最新纳入日不一致 {event}")
            frames.append(df[["symbol"]].assign(period=EVENTS[event], index=idx))
    require({(e, i) for e in EVENTS for i in (300, 500)} <= seen, "缺少论文区间的调样名单")
    post = pd.concat(frames, ignore_index=True)
    require(not post.duplicated(["period", "symbol"]).any(), "两个指数当期有重叠")
    effective = {EVENTS[e]: t for e, t in dates.items()}
    return post, effective, len(seen)


def sample_frames(post, effective, wind):
    # 14 previous lists come from the new ZIP, only the first needs a 2013-07 supplement.
    previous = post.copy()
    dates = list(EVENTS.values())
    previous["period"] = previous.period.map(dict(itertools.pairwise(dates)))
    previous = previous.dropna().assign(side="last")
    extra = pd.read_parquet(SOURCES / "before.parquet")
    require(
        (extra.side.eq("before") | (extra.side.eq("last") & extra.period.eq(dates[0]))).all(),
        "补充名单日期有误",
    )
    require(
        (pd.to_datetime(extra.updateDate) <= pd.to_datetime(extra.query_date)).all()
        and (pd.to_datetime(extra.query_date) < extra.period.map(effective)).all(),
        "调样前名单发生前视",
    )
    lists = pd.concat([post.assign(side="post"), previous, extra], ignore_index=True)
    sizes = lists.groupby(["period", "side", "index"]).size()
    require(
        len(sizes) == 90 and (sizes.to_numpy() == sizes.index.get_level_values(2)).all(), "单期成分数量异常"
    )
    require(not lists.duplicated(["period", "side", "symbol"]).any(), "同一期同一名单有重复")
    # A stock outside a given list has identity 0, never an assumed CSI500 identity.
    u = lists.pivot(index=["period", "symbol"], columns="side", values="index").fillna(0).astype(int)
    u = u.reset_index().rename_axis(columns=None)
    for side, flag in [("post", "CSI300"), ("before", "pre"), ("last", "pre_lag")]:
        a = u[u[side].eq(300)]
        if side == "last":
            a = a[a.period.ne(dates[0])]
        b = wind[wind[flag].eq(1)]
        require(set(zip(a.period, a.symbol)) == set(zip(b.period, b["代码"])), f"Wind {flag} 身份不一致")
    u["effective"] = u.period.map(effective)
    u["review_code"] = u.symbol.str[:6]
    u["code"] = u.review_code
    # Dec 2015: the effective list and market history still use 000024.
    u.loc[u.period.eq("2015-12-31") & u.review_code.eq("000024"), "code"] = "001979"
    require(not u.duplicated(KEY).any(), "报告期证券映射后重复")
    u["csi300"] = u.post.eq(300).astype(int)
    return u.sort_values(KEY).reset_index(drop=True)


def periods(frame, field):
    x = frame[frame[field].isin(EVENTS)].copy()
    x["period"] = x[field].map(EVENTS)
    # Compare the original date and event label independently, regardless of locale.
    raw = x["报告期"].astype(str).str.lower()
    aligned = raw.str.replace("jun", "-06-", regex=False).str.replace("dec", "-12-", regex=False)
    dmy = aligned.str.fullmatch(r"\d{2}-\d{2}-\d{4}")
    aligned.loc[dmy] = pd.to_datetime(aligned[dmy], format="%d-%m-%Y").dt.strftime("%Y-%m-%d")
    require(aligned.eq(x.period).all() and set(x.period) == set(EVENTS.values()), f"{field} 与报告期不符")
    return x


def positions(archive, info, passive):
    cols = ["调样期", "报告期", "代码", "股票代码", "持股数量万股"]
    cols.append("是否ETF联接基金" if passive else "名称")
    with archive.open(info) as stream:
        frame = pd.read_csv(stream, usecols=cols, encoding="utf-8-sig", low_memory=False)
    x = periods(frame, "调样期")
    audit = {"rows": len(x)}
    if passive:
        require(x.是否ETF联接基金.isin(["是", "否"]).all(), "ETF 联接标识缺失")
        audit["feeder"] = int(x.是否ETF联接基金.eq("是").sum())
        x = x[x.是否ETF联接基金.eq("否")]
    else:
        require(x["名称"].notna().all(), "增强基金名称缺失")
        is_feeder = x["名称"].astype(str).str.contains("联接", na=False)
        audit["feeder"] = int(is_feeder.sum())
        audit["feeder_funds"] = sorted(x.loc[is_feeder, "代码"].unique().tolist())
        x = x[~is_feeder]
    x = x[x.股票代码.str.fullmatch(TICKER)].copy()
    x["code"] = x.股票代码.str[:6]
    require(not x.duplicated(KEY + ["代码"]).any(), "同一基金、报告期、股票出现重复持仓")
    require(x["持股数量万股"].ge(0).all(), "持仓数量无效")
    audit["a_rows"] = len(x)
    audit["fund_periods"] = len(x[["period", "代码"]].drop_duplicates())
    out = x.groupby(KEY, as_index=False)["持股数量万股"].sum(min_count=1)
    out = out.rename(columns={"持股数量万股": "passive" if passive else "enhanced"})
    return out, audit, set(zip(x.period, x["代码"]))


def csmar(archive, info, codes):
    cols = ["Stkcd", "Trddt", "Trdsta", "Dnshrtrd", "Dsmvosd", "Dsmvtl3"]
    parts = []
    with archive.open(info) as stream:
        chunks = pd.read_csv(
            stream, usecols=cols, dtype={"Stkcd": str}, encoding="utf-8-sig", chunksize=300_000
        )
        for x in chunks:
            t = x[x.Trddt.between("2012-11-01", "2020-12-31") & x.Stkcd.isin(codes)]
            if len(t):
                parts.append(t)
    d = pd.concat(parts, ignore_index=True).rename(columns={"Stkcd": "code", "Trddt": "date"})
    d["date"] = pd.to_datetime(d.date, format="%Y-%m-%d")
    require(not d.duplicated(["code", "date"]).any(), "CSMAR 日行情重复")
    require(d.Trdsta.notna().all(), "交易状态缺失")
    return d.sort_values(["code", "date"])


def read_exports(index_path, raw_path):
    post, dates, files = read_ifind(index_path)
    audit = {"ifind_files": files, "ifind_used": len(dates) * 2}
    print(f"iFinD 读取 {len(dates)} 期，共 {len(post):,} 条成分记录", flush=True)
    with ZipFile(raw_path) as archive:
        infos = {name.rsplit("/", 1)[-1]: info for name, info in members(archive)}

        def xlsx(name):
            return pd.read_excel(BytesIO(archive.read(infos[name])), engine="openpyxl")

        identities = periods(xlsx("CSI300.xlsx"), "event")
        require(not identities.duplicated(["period", "代码"]).any(), "Wind 身份重复")
        u = sample_frames(post, dates, identities)
        shares = periods(xlsx("totalshare_all.xlsx"), "调样期")
        shares["code"] = shares["代码"].str[:6]
        shares = shares.rename(columns={"A股流通股本（万股）": "wind_a", "自由流通股本（万股）": "wind_free"})
        p, audit["passive"], funds = positions(archive, infos["passive_shares.csv"], True)
        e, audit["enhanced"], more = positions(archive, infos["enhanced_shares.csv"], False)
        require(funds.isdisjoint(more), "被动与增强基金期重复")
        for df in (shares[KEY + ["wind_a", "wind_free"]], p, e):
            u = u.merge(df, on=KEY, how="left", validate="1:1")
        em = pd.read_parquet(SOURCES / "em_holdings.parquet")
        for col in ("em_passive", "em_broad", "em_enhanced", "em_incl_feeder"):
            em[col] = em[col] / 1e4  # convert shares to 10,000 shares, matching Wind
        u = u.merge(em[KEY + ["em_passive", "em_broad"]], on=KEY, how="left", validate="1:1")
        require(u.loc[u.post.gt(0), "passive"].notna().all(), "本期成分缺少被动基金持股数据")
        require(u.loc[u.post.gt(0), ["em_passive", "em_broad"]].notna().all().all(), "本期成分缺少东财补全持仓")
        print("Wind 三个时点的沪深 300 名单已核对，正在分块读取 CSMAR 日行情", flush=True)
        daily = csmar(archive, infos["TRDNEW_Daly.csv"], set(u.review_code) | set(u.code))
    return u, daily, audit
