"""Optional full A-share ex-ante CSI 300 buffer-zone (240/360) audit.

Reads the cached pure-A full-market panel built from local CSMAR TRDNEW_Daly.csv,
Wind CSI300.xlsx / totalshare_all.xlsx, and Eastmoney full-market equity & holdings
caches (tmp/all_ashare_exp/all_ashare_panel_15.parquet). Outputs ONLY aggregate
bin probabilities and RD statistics to output/tables/all_ashare_buffer.csv
(zero security-level records).
"""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.inputs import REF
from src.model import estimate

PANEL = ROOT / "tmp/all_ashare_exp/all_ashare_panel_15.parquet"
RAW_CSMAR = ROOT / "tmp/raw_data_analysis/csmar_daily_2012_2020.parquet"
OUT = ROOT / "output/tables/all_ashare_buffer.csv"
ART = pd.read_csv(REF / "table1.csv").set_index("col")


def filter_csi300_universe(df, mv_col="mv_cf31", st_col="st_rev_end", liq_pct=0.5, val_col="val_raw31"):
    elig = df.copy()
    if st_col:
        elig = elig[~elig[st_col]]
    age_ok = (
        (elig["mt"].isin([1, 4]) & (elig["age_end"] > 90))
        | ((elig["mt"] == 16) & (elig["age_end"] > 1095))
        | ((elig["mt"] == 32) & (elig["age_end"] > 365))
    )
    rk_mv = elig.groupby("period")[mv_col].rank(ascending=False, method="first")
    fast_top30 = elig["mt"].isin([1, 4]) & (rk_mv <= 30) & (elig["age_end"] > 0)
    elig = elig[age_ok | fast_top30].copy()
    if liq_pct > 0:
        thresh = elig.groupby("period")[val_col].transform(lambda s: s.quantile(liq_pct))
        elig = elig[elig[val_col] >= thresh].copy()
    return elig


def main():
    if not PANEL.is_file() or not RAW_CSMAR.is_file():
        raise FileNotFoundError(f"Missing local full A-share cache: {PANEL} or {RAW_CSMAR}")
    full = pd.read_parquet(PANEL)
    cs = pd.read_parquet(RAW_CSMAR, columns=["code", "date", "Dnshrtrd"])
    life = cs[cs["Dnshrtrd"] > 0].groupby("code")["date"].max()
    full["last_tr_ever"] = full["review_code"].map(life)
    full["alive_at_rep"] = full["last_tr_ever"] >= pd.to_datetime(full["period"])

    u = filter_csi300_universe(full[full["alive_at_rep"]], mv_col="mv_cf31", st_col="st_rev_end", liq_pct=0.5)
    a = u[u["mv_cf31"].gt(0) & u["w_free_fb"].gt(0) & u["float_lag"].gt(0)].copy()
    a = a.sort_values(["period", "mv_cf31", "review_code"], ascending=[True, False, True])
    a["rank"] = a.groupby("period").cumcount() + 1
    a["code"] = a["hold_code"]
    a["mv"] = a["mv_cf31"]
    a["treatment"] = a["csi300"].astype(int)

    ps = sorted(full["period"].unique())
    prev_map = {
        ps[i]: set(full.loc[(full["period"] == ps[i - 1]) & (full["csi300"] == 1), "review_code"])
        for i in range(1, len(ps))
    }
    sub = a[a["period"] > ps[0]].copy()
    sub["in_prev"] = [c in prev_map[p] for p, c in zip(sub["period"], sub["review_code"])]

    rows = []
    # 1. Conditional retention/entry probabilities by rank bin (2013-2020 official 240/360 buffer)
    bins = [180, 220, 230, 240, 250, 260, 280, 300, 320, 340, 350, 360, 370, 380, 420]
    sub["bin"] = pd.cut(sub["rank"], bins)
    for (b, in_prev), g in sub.groupby(["bin", "in_prev"], observed=True):
        rows.append(
            dict(
                section="buffer_prob",
                group="in_prev" if in_prev else "out_prev",
                rank_bin=str(b),
                cutoff=np.nan,
                p=np.nan,
                h=np.nan,
                n=len(g),
                prob=float(g["treatment"].mean()),
                A=np.nan,
                A_p=np.nan,
                RF=np.nan,
                B=np.nan,
                B_p=np.nan,
            )
        )
    # 2. Pooled all-A-share rank-300 RD check vs buffer-split 240 / 360 RD checks
    tests = [
        ("all_A_pool", a, 300, 1, 40.0, "em_pass", "w_free_fb"),
        ("all_A_pool", a, 300, 3, float(ART.loc[3, "h"]), "em_pass", "w_free_fb"),
        ("all_A_pool_trad", a, 300, 3, float(ART.loc[3, "h"]), "em_pass", "em_tradable"),
        ("out_prev_at_240", sub[~sub["in_prev"]], 240, 1, 45.0, "em_pass", "w_free_fb"),
        ("in_prev_at_360", sub[sub["in_prev"]], 360, 1, 45.0, "em_pass", "w_free_fb"),
    ]
    for grp, df, cut, p_ord, h_val, num, den in tests:
        w = df[df["rank"].between(cut - 100, cut + 100)].copy()
        w["x"] = cut - w["rank"]
        w["T"] = w["x"].ge(0).astype(int)
        w["holding"] = 100.0 * w[num] / w[den]
        r = estimate(w, 3, h_val, "rank", p_ord)
        rows.append(
            dict(
                section="rd_check",
                group=grp,
                rank_bin=f"[{cut-100},{cut+100}]",
                cutoff=cut,
                p=p_ord,
                h=h_val,
                n=r["eff_n"],
                prob=np.nan,
                A=r["A"],
                A_p=r["A_p"],
                RF=r["RF"],
                B=r["B"],
                B_p=r["B_p"],
            )
        )
    # 3. Also log 10-rank unconditional P(CSI300=1) around 280..320
    for r_lo in (281, 291, 301, 311):
        g = a[a["rank"].between(r_lo, r_lo + 9)]
        rows.append(
            dict(
                section="uncond_prob",
                group="all_A",
                rank_bin=f"[{r_lo},{r_lo+9}]",
                cutoff=300,
                p=np.nan,
                h=np.nan,
                n=len(g),
                prob=float(g["treatment"].mean()),
                A=np.nan,
                A_p=np.nan,
                RF=np.nan,
                B=np.nan,
                B_p=np.nan,
            )
        )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT, index=False, encoding="utf-8-sig", float_format="%.10g")
    print(f"Saved {OUT.relative_to(ROOT)} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
