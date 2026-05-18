"""
拉取大盘指数 + 北向 / 南向资金。

用法：
  python fetch_market.py
  python fetch_market.py --part indices
"""
from __future__ import annotations

import argparse

from _common import die, emit, now_str, with_retry

INDICES_A = {
    "000001.SH": ("上证指数", "sh000001"),
    "399001.SZ": ("深证成指", "sz399001"),
    "399006.SZ": ("创业板指", "sz399006"),
    "000688.SH": ("科创50",   "sh000688"),
}
INDICES_HK = {
    "HSI": "恒生指数",
    "HSCEI": "恒生中国企业指数",
    "HSTECH": "恒生科技指数",
}


def _ak():
    try:
        import akshare as ak
        return ak
    except ImportError:
        die("缺少依赖：pip install akshare")


@with_retry(tries=3, base_delay=1.0)
def _index_spot_a():
    return _ak().stock_zh_index_spot_em(symbol="沪深重要指数")


@with_retry(tries=3, base_delay=1.0)
def _index_spot_hk():
    return _ak().stock_hk_index_spot_em()


@with_retry(tries=3, base_delay=1.0)
def _flows_summary():
    return _ak().stock_hsgt_fund_flow_summary_em()


def fetch_indices() -> dict:
    """A 股 + 港股大盘指数：东财主源 → 新浪/腾讯回退。"""
    out = {"a_share": [], "hk": []}

    # A 股
    em_failed = False
    try:
        df = _index_spot_a()
        for code, (name, _) in INDICES_A.items():
            row = df[df["名称"] == name]
            if not row.empty:
                r = row.iloc[0]
                out["a_share"].append({
                    "code": code, "name": name,
                    "price": float(r.get("最新价") or 0),
                    "pct": float(r.get("涨跌幅") or 0) / 100,
                    "_source": "eastmoney",
                })
    except Exception as e:
        em_failed = True
        out["a_share"].append({"_error": str(e)[:120], "_source": "eastmoney"})

    if em_failed or not [x for x in out["a_share"] if "price" in x]:
        try:
            from _fallback_sources import sina_index_a
            sina = sina_index_a()
            real_ones = [x for x in sina if x.get("price")]
            if real_ones:
                out["a_share"] = real_ones  # 直接替换，不要混杂
        except Exception as e:
            out["a_share"].append({"_error": f"sina_fallback: {e}", "_source": "sina"})

    # 港股
    em_failed_hk = False
    try:
        df = _index_spot_hk()
        for code, name in INDICES_HK.items():
            row = df[df["名称"].str.contains(name, na=False)]
            if not row.empty:
                r = row.iloc[0]
                out["hk"].append({
                    "code": code, "name": name,
                    "price": float(r.get("最新价") or 0),
                    "pct": float(r.get("涨跌幅") or 0) / 100,
                    "_source": "eastmoney",
                })
    except Exception as e:
        em_failed_hk = True
        out["hk"].append({"_error": str(e)[:120], "_source": "eastmoney"})

    if em_failed_hk or not [x for x in out["hk"] if "price" in x]:
        try:
            from _fallback_sources import qt_index_hk
            qt = qt_index_hk()
            real_ones = [x for x in qt if x.get("price")]
            if real_ones:
                out["hk"] = real_ones
        except Exception as e:
            out["hk"].append({"_error": f"qt_fallback: {e}", "_source": "qt"})

    return out


def fetch_flows() -> dict:
    out = {}
    try:
        df = _flows_summary()
        out["hsgt_summary"] = df.tail(5).to_dict(orient="records")
    except Exception as e:
        out["hsgt_summary"] = [{"_error": str(e)}]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=["indices", "flows", "all"], default="all")
    args = ap.parse_args()

    out = {"fetched_at": now_str()}
    if args.part in ("indices", "all"):
        out["indices"] = fetch_indices()
    if args.part in ("flows", "all"):
        out["flows"] = fetch_flows()

    emit(out)


if __name__ == "__main__":
    main()
