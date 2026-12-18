"""Optional online confirmation of the archived BaoStock cross-check. Never alters the index used."""
import argparse
import socket
from time import sleep
import baostock as bs
import pandas as pd
from fetch_market import PERIODS, TRADES
from prepare import SRC, DIAG


def fetch():
    socket.setdefaulttimeout(30)
    session = bs.login()
    if session.error_code != '0':
        raise ConnectionError(session.error_msg)
    parts = []
    try:
        for period, date in zip(PERIODS, TRADES):
            for n, get in [(300, bs.query_hs300_stocks), (500, bs.query_zz500_stocks)]:
                r = get(date=date)
                if r.error_code != '0':
                    raise RuntimeError(r.error_msg)
                a = r.get_data()
                assert len(a) == n and a.code.nunique() == n, (date, n, len(a))
                a = a.assign(period=period, csi300=int(n == 300), code=a.code.str[-6:], query_date=date)
                parts.append(a[['period', 'csi300', 'code', 'query_date', 'updateDate']])
                sleep(.25)
            print(date, 'OK', flush=True)
    finally:
        bs.logout()
    return pd.concat(parts, ignore_index=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='Write the reviewed snapshot in a separate project copy.')
    args = parser.parse_args()
    new = fetch()
    dest = SRC / 'baostock_check.parquet'
    if dest.exists():
        old = pd.read_parquet(dest)
        comp = old.merge(new, how='outer', indicator=True, validate='one_to_one')
        diff = comp[comp._merge != 'both']
        print('Exact matches including query and update dates:', len(comp) - len(diff))
        if len(diff):
            diff.to_csv(DIAG/'baostock_updated.csv', index=False)
            print('New data differ. Review baostock_updated.csv before changing this snapshot.')
    if args.refresh or not dest.exists():
        new.to_parquet(dest, index=False)
