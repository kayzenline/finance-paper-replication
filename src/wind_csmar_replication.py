"""Reproducible adapter for the local Wind/CSMAR raw archive (data/原始数据.zip).

This script does NOT redistribute or overwrite the public offline snapshot under
data/sources/. Anyone holding the commercial archive locally can run it to
rebuild aggregate diff audits and Table 1 / Figure 1 / Appendix 9 comparisons.

Usage:
    .venv/bin/python src/wind_csmar_replication.py
    .venv/bin/python src/wind_csmar_replication.py --archive /path/to/原始数据.zip
"""
import argparse
import pathlib
import shutil
import zipfile

import numpy as np
import pandas as pd

from model import APP, ARTICLE, H, REF_FIG, plot_stats, rank_panel, rd
from prepare import DIAG, ROOT, SRC

PERIOD_MAP = {
    '2013H2': '2013-12-31', '2014H1': '2014-06-30', '2014H2': '2014-12-31',
    '2015H1': '2015-06-30', '2015H2': '2015-12-31', '2016H1': '2016-06-30',
    '2016H2': '2016-12-31', '2017H1': '2017-06-30', '2017H2': '2017-12-31',
    '2018H1': '2018-06-30', '2018H2': '2018-12-31', '2019H1': '2019-06-30',
    '2019H2': '2019-12-31', '2020H1': '2020-06-30', '2020H2': '2020-12-31',
}
PSET = set(PERIOD_MAP.keys())


def extract_if_needed(archive_path, extract_dir):
    base = extract_dir / '原始数据'
    expected = [
        base / '股票交易数据/TRDNEW_Daly.csv',
        base / '基金持仓数据/被动指数基金持仓/passive_shares.csv',
        base / '基金持仓数据/指数增强基金持仓/enhanced_shares.csv',
        base / '指数身份数据/CSI300.xlsx',
        base / '总股本数据/totalshare_all.xlsx',
    ]
    if all(p.is_file() for p in expected):
        return base
    if not archive_path.is_file():
        raise FileNotFoundError(
            f'Raw archive not found: {archive_path}. '
            'Place the local Wind/CSMAR export there (gitignored) and re-run.'
        )
    extract_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as z:
        for info in z.infolist():
            name = info.filename
            if not (info.flag_bits & 0x800):
                try:
                    name = name.encode('cp437').decode('gbk')
                except Exception:
                    pass
            dest = (extract_dir / name).resolve()
            if not str(dest).startswith(str(extract_dir.resolve())):
                raise ValueError(f'Unsafe archive member path: {name}')
            if info.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, dest.open('wb') as dst:
                    shutil.copyfileobj(src, dst)
    return base


def load_slices(base, cache_dir):
    cache_dir.mkdir(parents=True, exist_ok=True)
    files = {
        'csmar': cache_dir / 'csmar_daily_2012_2020.parquet',
        'csi': cache_dir / 'wind_csi300_15.parquet',
        'ts': cache_dir / 'wind_shares_15.parquet',
        'ps': cache_dir / 'wind_passive_15.parquet',
        'es': cache_dir / 'wind_enhanced_15.parquet',
    }
    if all(p.is_file() for p in files.values()):
        return {k: pd.read_parquet(p) for k, p in files.items()}

    chunks = []
    for ch in pd.read_csv(
        base / '股票交易数据/TRDNEW_Daly.csv',
        encoding='utf-8-sig',
        chunksize=500000,
        dtype={'Stkcd': str},
        low_memory=False,
    ):
        sub = ch[ch['Trddt'] <= '2020-12-31'].copy()
        if len(sub):
            sub['code'] = sub['Stkcd'].str.zfill(6)
            chunks.append(sub[[
                'code', 'Stknme', 'Trddt', 'Markettype', 'Trdsta',
                'Dnshrtrd', 'Dnvaltrd', 'Dsmvosd', 'Dsmvtl3', 'Listdt', 'Delistdt',
            ]])
    csmar = pd.concat(chunks, ignore_index=True)
    csmar['date'] = pd.to_datetime(csmar['Trddt'])
    csmar.to_parquet(files['csmar'], index=False)

    csi = pd.read_excel(base / '指数身份数据/CSI300.xlsx')
    csi = csi[csi['event'].isin(PSET)].copy()
    csi['period'] = csi['event'].map(PERIOD_MAP)
    csi['code'] = csi['代码'].str[:6]
    csi.to_parquet(files['csi'], index=False)

    ts = pd.read_excel(base / '总股本数据/totalshare_all.xlsx')
    ts = ts[ts['调样期'].isin(PSET)].copy()
    ts['period'] = ts['调样期'].map(PERIOD_MAP)
    ts['code'] = ts['代码'].str[:6]
    ts.to_parquet(files['ts'], index=False)

    ps = pd.read_csv(
        base / '基金持仓数据/被动指数基金持仓/passive_shares.csv',
        encoding='utf-8-sig', low_memory=False,
    )
    ps = ps[ps['调样期'].isin(PSET)].copy()
    ps['period'] = ps['调样期'].map(PERIOD_MAP)
    ps['code'] = ps['股票代码'].str[:6]
    ps['fund'] = ps['代码'].str[:6]
    ps.to_parquet(files['ps'], index=False)

    es = pd.read_csv(
        base / '基金持仓数据/指数增强基金持仓/enhanced_shares.csv',
        encoding='utf-8-sig', low_memory=False,
    )
    es = es[es['调样期'].isin(PSET)].copy()
    es['period'] = es['调样期'].map(PERIOD_MAP)
    es['code'] = es['股票代码'].str[:6]
    es['fund'] = es['代码'].str[:6]
    es.to_parquet(files['es'], index=False)

    return {'csmar': csmar, 'csi': csi, 'ts': ts, 'ps': ps, 'es': es}


def build_pool(data):
    from explore import load_panel
    old_u = load_panel()
    csmar = data['csmar']
    ts = data['ts'].copy()
    ps = data['ps'].copy()
    es = data['es'].copy()

    pool_codes = set(old_u['code']).union(set(old_u['review_code']))
    cs = csmar[csmar['code'].isin(pool_codes)].copy()
    cs['dsmvtl3_yuan'] = cs['Dsmvtl3'] * 1000.0
    cs['dsmvosd_yuan'] = cs['Dsmvosd'] * 1000.0
    cs['traded'] = cs['Dnshrtrd'] > 0
    cal = cs.groupby('date').size()
    cal = cal[cal >= 100].index.sort_values()

    rows = []
    for t, g in old_u.groupby('period', sort=True):
        dt = pd.Timestamp(t)
        end = dt - pd.offsets.MonthEnd(2)
        paper_end = end.replace(day=30)
        start = end - pd.offsets.MonthEnd(12) + pd.Timedelta(days=1)
        prev = dt - pd.offsets.MonthEnd()
        a = cs[(cs['code'].isin(set(g['review_code']))) & (cs['date'] <= dt)].copy()
        short = a[a['date'].between(start, end)]
        sp = short[short['date'] <= paper_end]
        extra = cal[(cal >= start) & (cal <= end)]
        prior = a[a['date'] < start].groupby('code').tail(1)
        grid = pd.concat([prior, short[short['traded']]])
        px = grid.pivot(index='date', columns='code', values='dsmvtl3_yuan')
        filled = px.reindex(px.index.union(extra)).sort_index().ffill().loc[extra]

        lag = a[a['date'] <= prev].sort_values('date').groupby('code').tail(1).set_index('code')
        st_rev = set(short.loc[short['Trdsta'] != 1, 'code'])
        st_rep = set(a.sort_values('date').groupby('code').tail(1).loc[lambda x: x['Trdsta'] != 1, 'code'])

        tmp = g[[
            'period', 'symbol', 'code', 'review_code', 'csi300',
            'mvA30_carry', 'a_calendar_live31', 'float_lag',
            'total', 'ashares', 'tradable', 'freefloat',
            'unique_passive', 'unique_broad',
        ]].copy()
        tmp['cs_cf30'] = tmp['review_code'].map(filled.loc[:paper_end].mean())
        tmp['cs_os30'] = tmp['review_code'].map(sp.groupby('code')['dsmvosd_yuan'].mean())
        tmp['cs_float_lag'] = tmp['review_code'].map(lag['dsmvosd_yuan'])
        tmp['cs_st_rev'] = tmp['review_code'].isin(st_rev)
        tmp['cs_st_rep'] = tmp['code'].isin(st_rep)
        for col in ('cs_cf30', 'cs_os30'):
            tmp[col] = tmp[col].fillna(tmp['review_code'].map(filled.mean())).fillna(tmp['cs_float_lag'])
        rows.append(tmp)
    panel = pd.concat(rows, ignore_index=True)

    ts['w_total'] = ts['总股本（万股）'] * 1e4
    ts['w_circ'] = ts['流通股本（万股）'] * 1e4
    ts['w_acirc'] = ts['A股流通股本（万股）'] * 1e4
    ts['w_free'] = ts['自由流通股本（万股）'] * 1e4
    panel = panel.merge(ts[['period', 'code', 'w_total', 'w_circ', 'w_acirc', 'w_free']], on=['period', 'code'], how='left')

    ps['held'] = ps['持股数量万股'] * 1e4
    es['held'] = es['持股数量万股'] * 1e4
    wp_nl = ps[ps['是否ETF联接基金'] == '否'].groupby(['period', 'code'], as_index=False).agg(
        w_passive=('held', 'sum'), w_pct_circ=('持股占流通股比', 'sum'), w_nfunds=('fund', 'nunique')
    )
    wp_all = ps.groupby(['period', 'code'], as_index=False).agg(w_passive_all=('held', 'sum'))
    we = es.groupby(['period', 'code'], as_index=False).agg(w_enhanced=('held', 'sum'))
    panel = (
        panel.merge(wp_nl, on=['period', 'code'], how='left')
             .merge(wp_all, on=['period', 'code'], how='left')
             .merge(we, on=['period', 'code'], how='left')
    )
    for col in ('w_passive', 'w_pct_circ', 'w_nfunds', 'w_passive_all', 'w_enhanced'):
        panel[col] = panel[col].fillna(0.0)
    panel['w_broad'] = panel['w_passive'] + panel['w_enhanced']

    # Backfill the 740 missing delisted-firm rows with public snapshot values (tested separately from complete-only).
    panel['w_total_fb'] = panel['w_total'].fillna(panel['total'])
    panel['w_circ_fb'] = panel['w_circ'].fillna(panel['tradable'])
    panel['w_acirc_fb'] = panel['w_acirc'].fillna(panel['tradable'])
    panel['w_free_fb'] = panel['w_free'].where(panel['w_free'] > 0, panel['freefloat']).where(lambda s: s > 0, panel['tradable'])
    return panel


def run_diff_audit(data, panel):
    old_m = pd.read_parquet(SRC / 'members.parquet')
    old_e = pd.read_parquet(SRC / 'share_events.parquet').sort_values(['code', 'date'])
    old_f = pd.read_parquet(SRC / 'fund_status.parquet')
    old_h = pd.read_parquet(SRC / 'holdings.parquet')
    is_use = old_e.drop_duplicates('code', keep='last').set_index('code')['IS_USE']

    csi = data['csi']
    w300 = csi[csi['CSI300'] == 1][['period', 'code']].copy()
    o300 = old_m[old_m['csi300'] == 1][['period', 'code']].copy()
    mg = w300.merge(o300, on=['period', 'code'], how='outer', indicator=True)

    s = rank_panel(panel, 'mvA30_carry')
    miss_pool = panel[panel['w_total'].isna()]
    miss_samp = s[s['w_total'].isna()]
    ok_free = s['w_free'].gt(0) & s['freefloat'].gt(0) & s['freefloat'].le(s['tradable'])
    r_free = s.loc[ok_free, 'w_free'] / s.loc[ok_free, 'freefloat'] - 1
    r_acirc = s.loc[s['w_acirc'].gt(0), 'w_acirc'] / s.loc[s['w_acirc'].gt(0), 'tradable'] - 1
    r_tot = s.loc[s['w_total'].gt(0), 'w_total'] / s.loc[s['w_total'].gt(0), 'total'] - 1
    r_wp = s['w_passive'] / s['unique_passive']

    em_nl = old_f[(old_f['kind'] == 'passive') & (~old_f['feeder'])]
    wp_nl = data['ps'][data['ps']['是否ETF联接基金'] == '否'].drop_duplicates(['period', 'fund'])
    em_pairs = set(zip(em_nl['period'], em_nl['fund']))
    wp_pairs = set(zip(wp_nl['period'], wp_nl['fund']))
    em_only = em_nl[em_nl.apply(lambda r: (r['period'], r['fund']) in (em_pairs - wp_pairs), axis=1)]

    w18 = data['ps'][(data['ps']['period'] == '2018-12-31') & (data['ps']['是否ETF联接基金'] == '否')]
    h18 = old_h[(old_h['period'] == '2018-12-31') & (old_h['kind'] == 'passive')]
    chk18 = w18.merge(h18[['fund', 'code', 'held']], on=['fund', 'code'], how='inner')
    diff18 = (chk18['持股数量万股'] * 1e4 - chk18['held']).abs()

    r_old = panel.sort_values(['period', 'mvA30_carry', 'code'], ascending=[True, False, True]).copy()
    r_old['rk_old'] = r_old.groupby('period').cumcount() + 1
    r_cs = panel.sort_values(['period', 'cs_cf30', 'code'], ascending=[True, False, True]).copy()
    r_cs['rk_cs'] = r_cs.groupby('period').cumcount() + 1
    jj = r_old[['period', 'code', 'ashares', 'total', 'rk_old']].merge(r_cs[['period', 'code', 'rk_cs']], on=['period', 'code'])
    nd = jj[(jj['ashares'] == jj['total']) & jj['rk_old'].between(295, 305)]

    rows = [
        ('csi300_exact_match', int((mg['_merge'] == 'both').sum()), 4500, '唯一差异为 2015-12-31 的 000024/001979'),
        ('shares_missing_pool_12000', len(miss_pool), 12000, f"其中 IS_USE=0 已退市 {int((miss_pool['code'].map(is_use) == '0').sum())} 条"),
        ('shares_missing_sample_3000', len(miss_samp), 3000, '全部为当前已退市股票'),
        ('w_total_vs_em_gt1pct', int((r_tot.abs() > 0.01).sum()), int(s['w_total'].notna().sum()), f"中位差 {100 * r_tot.median():+.4f}%"),
        ('w_acirc_vs_em_gt1pct', int((r_acirc.abs() > 0.01).sum()), int(s['w_acirc'].notna().sum()), f"中位差 {100 * r_acirc.median():+.4f}%"),
        ('w_circ_ne_w_acirc_sample', int((s['w_circ'] != s['w_acirc']).sum()), 3000, '流通股本含 B 股'),
        ('w_free_vs_em_gt1pct', int((r_free.abs() > 0.01).sum()), int(ok_free.sum()), f"差>20% 共 {int((r_free.abs() > 0.20).sum())} 条；Wind 0 条超限"),
        ('w_free_median_vs_acirc_pct', round(100 * (s.loc[s['w_free'].gt(0), 'w_free'] / s.loc[s['w_free'].gt(0), 'w_acirc'] - 1).median(), 4), int(s['w_free'].notna().sum()), '自由流通股本中位数相对 A 股流通股本变化(%)'),
        ('fund_pairs_em_nonlink', len(em_pairs), len(em_pairs), f"重叠 {len(em_pairs & wp_pairs)}，东财独有 {len(em_pairs - wp_pairs)}（分级提示 {int(em_only['split_hint'].sum())}）"),
        ('fund_pairs_wind_nonlink', len(wp_pairs), len(wp_pairs), f"Wind 独有 {len(wp_pairs - em_pairs)}（多为港股通/恒生指数基金）"),
        ('holdings_2018h2_exact_le100sh', int((diff18 <= 100).sum()), len(chk18), '重叠持仓 100% 在万股四舍五入精度内'),
        ('w_passive_over_em_mean', round(float(r_wp.mean()), 4), 3000, f"最小 {r_wp.min():.4f}，最大 {r_wp.max():.4f}，全部 < 1"),
        ('enhanced_name_contains_link', int(data['es']['名称'].str.contains('联接', na=False).sum()), len(data['es']), 'enhanced_shares.csv 中名称含“联接”行数'),
        ('csmar_dsmvtl3_jump_over300', int(((jj['rk_old'] > 300) & (jj['rk_cs'] <= 300)).sum()), 12000, f"295-305 名非两地股名次平均后移 {nd['rk_cs'].sub(nd['rk_old']).mean():.2f} 位"),
        ('csmar_st_rev_pool_12000', int(panel['cs_st_rev'].sum()), 12000, f"报告日 ST {int(panel['cs_st_rep'].sum())} 条"),
        ('csmar_st_rev_sample_3000', int(s['cs_st_rev'].sum()), 3000, f"报告日 ST {int(s['cs_st_rep'].sum())} 条（2018-12-31 002147）"),
    ]
    return pd.DataFrame(rows, columns=['metric', 'value', 'denominator', 'note'])


def run_models(panel):
    specs = [
        ('v1.1_public_baseline', 'mvA30_carry', 'unique_passive', 'tradable', 'float_lag', 'rank', False, None),
        ('wind_dsmvtl3_acirc_fb', 'cs_cf30', 'w_passive', 'w_acirc_fb', 'cs_float_lag', 'rank', False, None),
        ('wind_dsmvosd_acirc_fb', 'cs_os30', 'w_passive', 'w_acirc_fb', 'cs_float_lag', 'rank', False, None),
        ('wind_acirc_fb', 'mvA30_carry', 'w_passive', 'w_acirc_fb', 'float_lag', 'rank', False, None),
        ('wind_circ_fb', 'mvA30_carry', 'w_passive', 'w_circ_fb', 'float_lag', 'rank', False, None),
        ('wind_total_fb', 'mvA30_carry', 'w_passive', 'w_total_fb', 'float_lag', 'rank', False, None),
        ('wind_free_fb', 'mvA30_carry', 'w_passive', 'w_free_fb', 'float_lag', 'rank', False, None),
        ('wind_broad_free_fb', 'mvA30_carry', 'w_broad', 'w_free_fb', 'float_lag', 'rank', False, None),
        ('wind_free_complete_only', 'mvA30_carry', 'w_passive', 'w_free', 'float_lag', 'rank', True, None),
        ('wind_broad_free_complete_only', 'mvA30_carry', 'w_broad', 'w_free', 'float_lag', 'rank', True, None),
        ('hybrid_em_pass_wind_acirc_fb', 'mvA30_carry', 'unique_passive', 'w_acirc_fb', 'float_lag', 'rank', False, None),
        ('hybrid_em_pass_wind_free_fb', 'mvA30_carry', 'unique_passive', 'w_free_fb', 'float_lag', 'rank', False, None),
        ('hybrid_em_pass_wind_free_only', 'mvA30_carry', 'unique_passive', 'w_free', 'float_lag', 'rank', True, None),
        ('cal_gap_em_pass_wind_free_fb', 'a_calendar_live31', 'unique_passive', 'w_free_fb', 'float_lag', 'gap', False, None),
        ('v1.1_drop_csmar_st_rep', 'mvA30_carry', 'unique_passive', 'tradable', 'float_lag', 'rank', False, 'rep'),
        ('v1.1_drop_csmar_st_rev', 'mvA30_carry', 'unique_passive', 'tradable', 'float_lag', 'rank', False, 'rev'),
    ]
    rows = []
    full3 = []
    for label, metric, num, den, fl, bd, drop_na, drop_st in specs:
        a = rank_panel(panel, metric).copy()
        a['float_lag'] = a[fl]
        if drop_st == 'rep':
            a = a[~a['cs_st_rep']].copy()
        elif drop_st == 'rev':
            a = a[~a['cs_st_rev']].copy()
        if drop_na:
            a = a[a[den].gt(0)].copy()
        a['holding'] = 100.0 * a[num] / a[den]
        sub44 = a.loc[a['rank'].between(257, 344), 'holding']
        pts, _, fit = plot_stats(a, p=3, kernel='tri', h=100)
        mae = float(np.mean(np.abs(pts.holding.to_numpy() - REF_FIG.paper_y.to_numpy())))
        for rule, h in (('fixed', H[3]), ('mserd', None)):
            res = rd(a, col=3, h=h, p=3, boundary=bd, kernel='tri', vce='cr1')
            rows.append(dict(
                spec=label, metric=metric, num=num, den=den, boundary=bd, rule=rule,
                n=len(a), n44=int(a['rank'].between(257, 344).sum()),
                mean44=float(sub44.mean()), sd44=float(sub44.std()),
                min44=float(sub44.min()), max44=float(sub44.max()),
                fig_jump=float(fit['jump']), bin_mae=mae,
                h=float(res['h']), eff_n=int(res['eff_n']),
                A=float(res['A']), A_z=float(res['A_z']), A_p=float(res['A_p']),
                B=float(res['B']), B_z=float(res['B_z']), B_p=float(res['B_p']),
                RF=float(res['RF']),
            ))
        if label in ('v1.1_public_baseline', 'wind_acirc_fb', 'wind_free_fb', 'wind_broad_free_fb', 'hybrid_em_pass_wind_free_fb'):
            for col in (1, 2, 3):
                for rule, h in (('fixed', H[col]), ('mserd', None)):
                    res = rd(a, col=col, h=h, p=3, boundary=bd, kernel='tri', vce='cr1')
                    full3.append(dict(
                        spec=label, col=col, rule=rule, h=float(res['h']), eff_n=int(res['eff_n']),
                        A=float(res['A']), A_z=float(res['A_z']), A_p=float(res['A_p']),
                        B=float(res['B']), B_z=float(res['B_z']), B_p=float(res['B_p']),
                        RF=float(res['RF']),
                        paper_A=float(ARTICLE.loc[col, 'A']),
                        paper_B=float(ARTICLE.loc[col, 'B']),
                    ))
    return pd.DataFrame(rows), pd.DataFrame(full3)


def run_appendix9(panel):
    rows = []
    for label, num, den in (
        ('wind_acirc_fb', 'w_passive', 'w_acirc_fb'),
        ('wind_broad_free_fb', 'w_broad', 'w_free_fb'),
        ('hybrid_em_pass_wind_free_fb', 'unique_passive', 'w_free_fb'),
    ):
        a = rank_panel(panel, 'mvA30_carry').copy()
        a['holding'] = 100.0 * a[num] / a[den]
        for p, ref in APP.iterrows():
            res = rd(a, col=3, p=int(p), h=float(ref.h), boundary='rank', kernel='tri', vce='cr1')
            rows.append(dict(
                spec=label, p=int(p), h=float(ref.h),
                A=float(res['A']), A_p=float(res['A_p']), paper_A=float(ref.A),
                B=float(res['B']), B_p=float(res['B_p']), paper_B=float(ref.B),
            ))
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=pathlib.Path, default=ROOT / 'data/原始数据.zip')
    parser.add_argument('--extract-dir', type=pathlib.Path, default=ROOT / 'tmp/raw_data')
    parser.add_argument('--cache-dir', type=pathlib.Path, default=ROOT / 'tmp/raw_data_analysis')
    args = parser.parse_args()

    base = extract_if_needed(args.archive, args.extract_dir)
    data = load_slices(base, args.cache_dir)
    panel = build_pool(data)

    diff_df = run_diff_audit(data, panel)
    summary_df, table1_df = run_models(panel)
    app9_df = run_appendix9(panel)

    diff_df.to_csv(DIAG / 'wind_csmar_diff_audit.csv', index=False, encoding='utf-8-sig', float_format='%.10g')
    summary_df.to_csv(DIAG / 'wind_csmar_summary.csv', index=False, encoding='utf-8-sig', float_format='%.10g')
    table1_df.to_csv(DIAG / 'wind_csmar_table1.csv', index=False, encoding='utf-8-sig', float_format='%.10g')
    app9_df.to_csv(DIAG / 'wind_csmar_appendix9.csv', index=False, encoding='utf-8-sig', float_format='%.10g')

    print('=== DIFF AUDIT ===')
    print(diff_df.to_string(index=False))
    print('\n=== COL (3) FIXED h=44.985 ===')
    fx = summary_df[summary_df['rule'] == 'fixed']
    print(fx[['spec', 'n', 'mean44', 'sd44', 'max44', 'fig_jump', 'bin_mae', 'A', 'B', 'B_p']].round(4).to_string(index=False))
    print('\n=== APPENDIX 9 ===')
    print(app9_df.round(4).to_string(index=False))


if __name__ == '__main__':
    main()
