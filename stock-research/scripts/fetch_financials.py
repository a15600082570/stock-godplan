"""
拉取主要财务数据（A 股 + 港股）。

用法：
  python fetch_financials.py 600519.SH
  python fetch_financials.py 00700.HK --years 5
"""
from __future__ import annotations

import argparse
from typing import Any

import pandas as pd

from _common import (
    Ticker,
    cache_get,
    cache_put,
    die,
    emit,
    load_config,
    normalize_ticker,
    now_str,
)


def _ak():
    try:
        import akshare as ak
        return ak
    except ImportError:
        die("缺少依赖：pip install akshare")


def _safe_df(fn, *args, **kwargs) -> pd.DataFrame:
    try:
        df = fn(*args, **kwargs)
        if df is None:
            return pd.DataFrame()
        return df
    except Exception as e:
        return pd.DataFrame({"_error": [str(e)]})


def fetch_a(t: Ticker, years: int) -> dict:
    ak = _ak()
    code = t.raw_code
    out: dict[str, Any] = {}

    abstract = _safe_df(ak.stock_financial_abstract, symbol=code)
    if not abstract.empty and "_error" not in abstract.columns:
        out["key_indicators"] = abstract.head(years * 4).to_dict(orient="records")

    pieces = {
        "income": ak.stock_financial_report_sina,
        "balance": ak.stock_financial_report_sina,
        "cashflow": ak.stock_financial_report_sina,
    }
    types = {"income": "利润表", "balance": "资产负债表", "cashflow": "现金流量表"}
    sina_code = ("sh" if t.code.endswith(".SH") else "sz") + code
    for k, fn in pieces.items():
        df = _safe_df(fn, stock=sina_code, symbol=types[k])
        if not df.empty:
            out[k] = df.head(years * 4).to_dict(orient="records")

    return out


def fetch_hk(t: Ticker, years: int) -> dict:
    ak = _ak()
    code = t.raw_code
    out: dict[str, Any] = {}

    income = _safe_df(ak.stock_financial_hk_report_em, stock=code, symbol="利润表", indicator="年度")
    balance = _safe_df(ak.stock_financial_hk_report_em, stock=code, symbol="资产负债表", indicator="年度")
    cashflow = _safe_df(ak.stock_financial_hk_report_em, stock=code, symbol="现金流量表", indicator="年度")

    for k, df in [("income", income), ("balance", balance), ("cashflow", cashflow)]:
        if not df.empty:
            out[k] = df.head(years).to_dict(orient="records")

    indi = _safe_df(ak.stock_financial_hk_analysis_indicator_em, symbol=code, indicator="年度")
    if not indi.empty:
        out["key_indicators"] = indi.head(years).to_dict(orient="records")

    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ticker")
    ap.add_argument("--years", type=int, default=5)
    ap.add_argument("--no-cache", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    ttl = float(cfg.get("data_sources", {}).get("cache_ttl_hours", {}).get("financials", 24))

    t = normalize_ticker(args.ticker)
    ck = f"fin_{t.code}_{args.years}"
    data = None if args.no_cache else cache_get("financials", ck, ttl)
    if data is None:
        data = fetch_a(t, args.years) if t.market == "A" else fetch_hk(t, args.years)
        cache_put("financials", ck, data)

    emit({
        "ticker": t.code,
        "market": t.market,
        "years": args.years,
        "fetched_at": now_str(),
        "data": data,
    })


if __name__ == "__main__":
    main()
