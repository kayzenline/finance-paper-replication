"""Reproducible data-cleaning audit and sensitivity checks for Figure 1 and Table 1.

Reads only the verified offline snapshot and v1.1.0 derived/diagnostic tables.
Never modifies sample_3000, table1, or any v1.1.0 primary output.

Usage:
    .venv/bin/python src/cleaning_audit.py
"""
from pathlib import Path
import numpy as np
import pandas as pd

from explore import load_panel
from model import (
    ARTICLE,
    DENOM,
    H,
    HOLDER,
    PRIMARY,
    REF_FIG,
    outcome,
    plot_stats,
    rank_panel,
    rd,
)
from prepare import DIAG, SRC


def _safe_plot_metrics(a):
    dots, _, fit = plot_stats(a, p=3, kernel='tri', h=100)
    err = dots.holding.to_numpy() - REF_FIG.paper_y.to_numpy()
    return dict(
        fig_left=float(fit['left']),
        fig_right=float(fit['right']),
        fig_jump=float(fit['jump']),
        bin_mae=float(np.mean(np.abs(err))),
    )


def _winsorize(series, lo=0.01, hi=0.99):
    ql, qh = series.quantile([lo, hi])
    return series.clip(lower=ql, upper=qh)


def build_pool_flags(u):
    """Attach deterministic stock-period cleaning flags to the 12,000-row pool."""
    e = pd.read_parquet(SRC / 'share_events.parquet').sort_values(['code', 'date'])
    is_use_map = e.drop_duplicates('code', keep='last').set_index('code')['IS_USE']

    d = pd.read_parquet(SRC / 'daily.parquet')
    first_trade = d.groupby('code')['date'].min()

    out = u.copy()
    start_dt = pd.to_datetime(out['start'])
    paper_end_dt = pd.to_datetime(out['paper_end'])
    first_dt = out['review_code'].map(first_trade)

    out['is_use_current'] = out['code'].map(is_use_map)
    out['delisted_later'] = out['is_use_current'].eq('0')
    out['chinext'] = out['code'].str.startswith('300')
    out['star'] = out['code'].str.startswith('688')
    out['dual_non_a'] = out['ashares'] < out['total']
    out['has_restricted_a'] = out['tradable'] < out['ashares']
    out['freefloat_invalid'] = ~(out['freefloat'].gt(0) & out['freefloat'].le(out['tradable']))
    out['ntrade_lt120'] = out['n_trade'] < 120
    out['ntrade_lt180'] = out['n_trade'] < 180
    out['trade_ratio_lt50'] = (out['n_trade'] / out['n_calendar']) < 0.5
    out['trade_ratio_lt80'] = (out['n_trade'] / out['n_calendar']) < 0.8
    out['lag_stale_gt30'] = out['lag_stale'] > 30
    out['ipo_in_review'] = first_dt > start_dt
    out['ipo_lt90d_end'] = (paper_end_dt - first_dt).dt.days < 90
    out['ipo_lt365d_end'] = (paper_end_dt - first_dt).dt.days < 365
    out['ipo_lt365d_start'] = (start_dt - first_dt).dt.days < 365
    out['holding_base_pct'] = 100.0 * out[HOLDER] / out[DENOM]
    out['holding_zero'] = out[HOLDER] <= 0
    out['holding_gt5'] = out['holding_base_pct'] > 5.0
    out['holding_gt10'] = out['holding_base_pct'] > 10.0
    out['direct_funds_lt15'] = out['direct_funds'] < 15
    return out


def attach_sample_audit_flags(sample):
    """Attach v1.1.0 sample-level field-audit flags keyed by (period, symbol)."""
    exc = pd.read_csv(DIAG / 'reported_field_exceptions.csv', encoding='utf-8-sig')[
        ['period', 'symbol', 'ratio_flag', 'price_flag']
    ]
    ts = pd.read_csv(DIAG / 'tradable_source.csv', encoding='utf-8-sig')[
        ['period', 'symbol', 'over_1pct', 'over_issued_1bp']
    ].rename(columns={'over_1pct': 'share_gap_1pct'})

    out = sample.merge(exc, on=['period', 'symbol'], how='left', validate='one_to_one')
    out = out.merge(ts, on=['period', 'symbol'], how='left', validate='one_to_one')
    for col in ('ratio_flag', 'price_flag', 'share_gap_1pct', 'over_issued_1bp'):
        out[col] = out[col].fillna(False).astype(bool)
    return out


def rank_subset(u_sub, metric=PRIMARY, selection='pool', width=100):
    """Rank a pre-filtered pool without asserting exactly 200 rows per period."""
    a = u_sub.sort_values(['period', metric, 'code'], ascending=[True, False, True]).copy()
    assert a[metric].gt(0).all(), metric
    a['mv'] = a[metric]
    a['overall'] = a.groupby('period').cumcount() + 1
    if selection == 'pool':
        a['rank'] = a['overall']
    elif selection == 'tails':
        within = a.groupby(['period', 'csi300']).cumcount() + 1
        a = a[((a.csi300 == 1) & (within > 300 - width)) | ((a.csi300 == 0) & (within <= width))].copy()
        a['rank'] = a.groupby('period').cumcount() + 301 - width
    else:
        raise ValueError(selection)
    a = a[a['rank'].between(301 - width, 300 + width)].copy()
    a['x'] = 300 - a['rank']
    a['T'] = (a['x'] >= 0).astype(int)
    a['x_plot'] = -a['x']
    return a.reset_index(drop=True)


def evaluate(label, category, description, a, breaks_n3000=None):
    """Estimate col (3) with both paper fixed bandwidth (44.985) and sample mserd."""
    n = len(a)
    n44 = int(a['rank'].between(257, 344).sum())
    if breaks_n3000 is None:
        breaks_n3000 = (n != 3000) or (n44 != 1320)
    sub44 = a.loc[a['rank'].between(257, 344), 'holding']
    fig = _safe_plot_metrics(a)
    rows = []
    for rule, h in (('fixed', H[3]), ('mserd', None)):
        try:
            fit = rd(a, col=3, h=h, p=3, boundary='rank', kernel='tri', vce='cr1')
            err = ''
        except Exception as exc:
            fit = {k: np.nan for k in ('h', 'eff_n', 'firms', 'A', 'A_se', 'A_z', 'A_p', 'B', 'B_se', 'B_z', 'B_p', 'RF')}
            err = f'{type(exc).__name__}: {exc}'
        rows.append(dict(
            variant=label,
            category=category,
            description=description,
            rule=rule,
            n=n,
            n44=n44,
            breaks_N3000=bool(breaks_n3000),
            mean44=float(sub44.mean()),
            sd44=float(sub44.std()),
            h=float(fit['h']),
            eff_n=fit['eff_n'],
            firms=fit['firms'],
            A=float(fit['A']),
            A_z=float(fit['A_z']),
            A_p=float(fit['A_p']),
            B=float(fit['B']),
            B_se=float(fit['B_se']),
            B_z=float(fit['B_z']),
            B_p=float(fit['B_p']),
            RF=float(fit['RF']),
            delta_A_paper=float(fit['A'] - ARTICLE.loc[3, 'A']),
            delta_B_paper=float(fit['B'] - ARTICLE.loc[3, 'B']),
            **fig,
            error=err,
        ))
    return rows


def main():
    u = build_pool_flags(load_panel())
    base_raw = rank_panel(u, PRIMARY)
    base_flagged = attach_sample_audit_flags(outcome(base_raw, HOLDER, DENOM))
    assert len(u) == 12000 and len(base_flagged) == 3000

    # 1. Summary table of cleaning flags in pool vs sample
    flag_defs = [
        ('delisted_later', '当前已退市（IS_USE=0，事后前视标记）', 'pool', '保留（避免幸存者偏差）'),
        ('chinext', '创业板（300xxx）', 'pool', '保留（中证成分股本身含符合条件的创业板）'),
        ('star', '科创板（688xxx）', 'pool', '保留（2020年末纳入）'),
        ('dual_non_a', '含非A股股本（ashares < total，如A+H/A+B）', 'pool', '保留（主方案按A股总股本排名、流通A股作分母）'),
        ('has_restricted_a', '含限售A股（tradable < ashares）', 'pool', '保留（分母已取流通A股）'),
        ('freefloat_invalid', '自由流通代理无效（缺失/非正/大于流通A股）', 'pool', '保留（主方案不用该字段）'),
        ('ntrade_lt120', '考察期实际交易日数 < 120', 'pool', '保留（停牌日沿用最近市值）'),
        ('ntrade_lt180', '考察期实际交易日数 < 180', 'pool', '保留（停牌日沿用最近市值）'),
        ('trade_ratio_lt50', '考察期交易日占比 < 50%', 'pool', '保留（停牌日沿用最近市值）'),
        ('trade_ratio_lt80', '考察期交易日占比 < 80%', 'pool', '保留（停牌日沿用最近市值）'),
        ('lag_stale_gt30', '上月末流通市值报价距月末 > 30 天', 'pool', '保留（沿用最近收盘价）'),
        ('ipo_in_review', '上市晚于考察期起始日', 'pool', '保留（上市前为空，上市后计入）'),
        ('ipo_lt90d_end', '距考察期截止上市不足 90 天', 'pool', '保留'),
        ('ipo_lt365d_start', '距考察期起始上市不足 365 天', 'pool', '保留'),
        ('ipo_lt365d_end', '距考察期截止上市不足 365 天', 'pool', '保留'),
        ('holding_zero', '去重被动指数基金持股数为 0', 'pool', '保留（实测为 0 条）'),
        ('holding_gt5', '流通A股口径持股比例 > 5%', 'pool', '保留（未缩尾/剔除）'),
        ('holding_gt10', '流通A股口径持股比例 > 10%', 'pool', '保留（未缩尾/剔除）'),
        ('direct_funds_lt15', '直接持股组合数 < 15', 'pool', '保留'),
        ('ratio_flag', '披露比例与自算差 > 0.001 pct（主样本审计）', 'sample', '保留（仅核验标记）'),
        ('price_flag', '持仓市值折算价与收盘价差 > 0.005 元（主样本审计）', 'sample', '保留（仅核验标记）'),
        ('share_gap_1pct', '反推流通股数与股本表差 > 1%（主样本审计）', 'sample', '保留（仅核验标记）'),
        ('over_issued_1bp', '反推流通股数超过A股总股本 0.01%（主样本审计）', 'sample', '保留（仅核验标记）'),
    ]
    summary_rows = []
    for col, desc, scope, handling in flag_defs:
        pool_n = int(u[col].sum()) if scope == 'pool' else np.nan
        pool_pct = 100.0 * pool_n / len(u) if scope == 'pool' else np.nan
        samp_n = int(base_flagged[col].sum())
        samp_n44 = int(base_flagged.loc[base_flagged['rank'].between(257, 344), col].sum())
        summary_rows.append(dict(
            flag=col,
            description=desc,
            scope=scope,
            pool_12000_n=pool_n,
            pool_12000_pct=pool_pct,
            sample_3000_n=samp_n,
            sample_3000_pct=100.0 * samp_n / len(base_flagged),
            window_44_n=samp_n44,
            baseline_handling=handling,
        ))
    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(DIAG / 'cleaning_summary.csv', index=False, encoding='utf-8-sig', float_format='%.6g')

    # Save row-level flags for reproducibility
    flag_cols = [c for c, _, _, _ in flag_defs]
    base_flagged[['period', 'symbol', 'rank', 'csi300', 'n_trade', 'n_calendar', 'lag_stale', 'holding', 'direct_funds', *flag_cols]].to_csv(
        DIAG / 'cleaning_flags_sample.csv', index=False, encoding='utf-8-sig', float_format='%.10g'
    )

    # 2. Sensitivity estimates (col 3, fixed h=44.985 AND sample mserd)
    results = []
    results.extend(evaluate('baseline', 'baseline', '主方案：mvA30_carry + unique_passive + tradable + rank', base_flagged))

    # 2a. Pre-rank exclusion (filter 12,000 pool before ranking into 201..400)
    pre_specs = [
        ('pre_drop_delisted_later', 'delisted_later', '排名前剔除当前已退市股（幸存者偏差诊断）'),
        ('pre_drop_chinext', 'chinext', '排名前剔除创业板（300xxx）'),
        ('pre_drop_star', 'star', '排名前剔除科创板（688xxx）'),
        ('pre_drop_dual_nonA', 'dual_non_a', '排名前剔除含非A股股本股票（如A+H/A+B）'),
        ('pre_drop_ntrade_lt120', 'ntrade_lt120', '排名前剔除考察期交易日 < 120 股票'),
        ('pre_drop_ntrade_lt180', 'ntrade_lt180', '排名前剔除考察期交易日 < 180 股票'),
        ('pre_drop_ipo_in_review', 'ipo_in_review', '排名前剔除考察期起始后上市新股'),
        ('pre_drop_ipo_lt365d_end', 'ipo_lt365d_end', '排名前剔除截止前上市不满 1 年股票'),
        ('pre_drop_lag_stale_gt30', 'lag_stale_gt30', '排名前剔除上月末报价滞后 > 30 天股票'),
        ('pre_drop_freefloat_invalid', 'freefloat_invalid', '排名前剔除自由流通字段无效股票（分母仍用流通A股）'),
    ]
    for label, flag, desc in pre_specs:
        sub = u.loc[~u[flag]].copy()
        a = outcome(rank_subset(sub, PRIMARY), HOLDER, DENOM)
        results.extend(evaluate(label, 'pre_rank_filter', desc, a))

    # 2b. Post-rank exclusion (filter inside the 3,000-row window; violates N=3000)
    post_specs = [
        ('post_drop_delisted_later', 'delisted_later', '窗口内剔除当前已退市股（幸存者偏差诊断）'),
        ('post_drop_chinext', 'chinext', '窗口内剔除创业板（300xxx）'),
        ('post_drop_star', 'star', '窗口内剔除科创板（688xxx）'),
        ('post_drop_dual_nonA', 'dual_non_a', '窗口内剔除含非A股股本股票'),
        ('post_drop_ntrade_lt120', 'ntrade_lt120', '窗口内剔除考察期交易日 < 120 股票'),
        ('post_drop_ntrade_lt180', 'ntrade_lt180', '窗口内剔除考察期交易日 < 180 股票'),
        ('post_drop_ipo_in_review', 'ipo_in_review', '窗口内剔除考察期起始后上市新股'),
        ('post_drop_lag_stale_gt30', 'lag_stale_gt30', '窗口内剔除上月末报价滞后 > 30 天股票'),
        ('post_drop_ratio_flag', 'ratio_flag', '窗口内剔除披露比例差 > 0.001 pct 记录'),
        ('post_drop_price_flag', 'price_flag', '窗口内剔除折算价差 > 0.005 元记录'),
        ('post_drop_share_gap_1pct', 'share_gap_1pct', '窗口内剔除反推流通股数差 > 1% 记录'),
        ('post_drop_freefloat_invalid', 'freefloat_invalid', '窗口内剔除自由流通字段无效记录（分母仍用流通A股）'),
    ]
    for label, flag, desc in post_specs:
        a = base_flagged.loc[~base_flagged[flag]].copy()
        results.extend(evaluate(label, 'post_rank_filter', desc, a))

    # 2c. Winsorization & trimming
    for label, lo, hi, desc in [
        ('winsor_y_1_99', 0.01, 0.99, 'Holding% 全局 1%/99% 缩尾'),
        ('winsor_y_2_98', 0.02, 0.98, 'Holding% 全局 2%/98% 缩尾'),
        ('winsor_y_5_95', 0.05, 0.95, 'Holding% 全局 5%/95% 缩尾'),
    ]:
        a = base_flagged.copy()
        a['holding'] = _winsorize(a['holding'], lo, hi)
        results.extend(evaluate(label, 'winsor_trim', desc, a))

    a_wp = base_flagged.copy()
    a_wp['holding'] = a_wp.groupby('period')['holding'].transform(lambda s: _winsorize(s, 0.01, 0.99))
    results.extend(evaluate('winsor_y_1_99_by_period', 'winsor_trim', 'Holding% 分期 1%/99% 缩尾', a_wp))

    a_wc = base_flagged.copy()
    for col in ('holding', 'mv', 'float_lag'):
        a_wc[col] = _winsorize(a_wc[col], 0.01, 0.99)
    results.extend(evaluate('winsor_y_ctrl_1_99', 'winsor_trim', 'Holding%、MV、FloatMV 全局 1%/99% 缩尾', a_wc))

    ql, qh = base_flagged['holding'].quantile([0.01, 0.99])
    a_trim = base_flagged.loc[base_flagged['holding'].between(ql, qh)].copy()
    results.extend(evaluate('trim_y_1_99', 'winsor_trim', 'Holding% 截尾剔除前后 1%（破坏 N=3000）', a_trim))

    # 2d. Fund-numerator cleaning variants (tradable denominator, N=3000)
    for label, num, desc in [
        ('num_incl_feeder', 'incl_feeder', '保留 ETF 联接基金（对照原文显式剔除要求）'),
        ('num_unique_broad', 'unique_broad', '去重被动 + 增强指数基金'),
        ('num_p_etf', 'p_etf', '仅 ETF（不含普通指数基金）'),
        ('num_latest_names', 'passive', '未做历史报告标题核对，仅用最新基金简称剔除联接'),
        ('num_title_non_enh', 'title_non_enh', '按历史报告标题关键词识别非增强指数基金'),
    ]:
        a = outcome(base_raw, num, DENOM)
        results.extend(evaluate(label, 'fund_cleaning', desc, a))

    # 2e. Review-window & ranking cleaning variants (tradable denominator, N=3000)
    for label, metric, sel, desc in [
        ('rank_end31', 'mvA31_carry', 'pool', '10月截止改为 10 月 31 日（贴合中证官方）'),
        ('rank_total_cap', 'mv30_carry', 'pool', '改用公司总市值（含非A股）排序'),
        ('rank_limit60', 'a_limit60_30', 'pool', '停牌最多沿用 60 个交易日市值'),
        ('rank_trade_only', 'mvA30', 'pool', '仅用实际交易日均值（停牌不填充）'),
        ('rank_calendar_live31', 'a_calendar_live31', 'pool', '自然日均值 + 实时股本 + 10 月 31 日'),
        ('rank_mean_capped30', 'a_mean_capped30', 'pool', '先月均再年均（停牌月沿用上月）'),
        ('rank_pre12', 'mv_pre12', 'pool', '改用调样前完整 12 个月（至 5/11 月末）'),
        ('selection_tails', PRIMARY, 'tails', '诊断：两指数内部分别排序（消除交叉）'),
    ]:
        a = outcome(rank_panel(u, metric, selection=sel), HOLDER, DENOM)
        results.extend(evaluate(label, 'ranking_cleaning', desc, a))

    sens_df = pd.DataFrame(results)
    sens_df.to_csv(DIAG / 'cleaning_sensitivity.csv', index=False, encoding='utf-8-sig', float_format='%.10g')

    print('=== CLEANING SUMMARY (selected non-zero flags) ===')
    print(summary_df[['flag', 'pool_12000_n', 'sample_3000_n', 'window_44_n']].to_string(index=False))
    print('\n=== STAR (688xxx) IN SAMPLE_3000 ===')
    print(base_flagged.loc[base_flagged['star'], ['period', 'symbol', 'rank', 'csi300', 'n_trade', 'holding']].to_string(index=False))
    print('\n=== TOP 5 HOLDING% IN SAMPLE_3000 ===')
    print(base_flagged.nlargest(5, 'holding')[['period', 'symbol', 'rank', 'csi300', 'unique_passive', 'tradable', 'holding', 'direct_funds']].to_string(index=False))
    print('\n=== KEY SENSITIVITY RESULTS (fixed h=44.985) ===')
    fx = sens_df[sens_df['rule'] == 'fixed']
    print(fx[['variant', 'n', 'n44', 'mean44', 'A', 'B', 'B_p', 'fig_jump']].round(4).to_string(index=False))
    print('\n=== KEY SENSITIVITY RESULTS (mserd auto h) ===')
    ms = sens_df[sens_df['rule'] == 'mserd']
    print(ms[['variant', 'n', 'h', 'A', 'B', 'B_p']].round(4).to_string(index=False))


if __name__ == '__main__':
    main()
