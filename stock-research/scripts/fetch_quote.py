"""
拉取行情快照与历史数据。

用法：
  python fetch_quote.py 600519.SH
  python fetch_quote.py 00700.HK --history 60        # 近 60 个交易日
  python fetch_quote.py 600519.SH --field snapshot   # 只要快照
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
    with_retry,
)


def _ak():
    try:
        import akshare as ak
        return ak
    except ImportError:
        die("缺少依赖：pip install akshare")


def _snapshot_em(t: Ticker) -> dict:
    """主源：东财 push2 接口（akshare 包装）。"""
    ak = _ak()
    if t.market == "A":
        df = ak.stock_zh_a_spot_em()
        row = df[df["代码"] == t.raw_code]
        if row.empty:
            return {}
        r = row.iloc[0].to_dict()
        return {
            "name": r.get("名称"),
            "price": float(r.get("最新价") or 0),
            "pct": float(r.get("涨跌幅") or 0) / 100,
            "volume": float(r.get("成交量") or 0),
            "turnover": float(r.get("成交额") or 0),
            "pe_ttm": float(r.get("市盈率-动态") or 0),
            "pb": float(r.get("市净率") or 0),
            "mkt_cap": float(r.get("总市值") or 0),
            "_source": "eastmoney",
        }
    df = ak.stock_hk_spot_em()
    row = df[df["代码"] == t.raw_code]
    if row.empty:
        return {}
    r = row.iloc[0].to_dict()
    return {
        "name": r.get("名称"),
        "price": float(r.get("最新价") or 0),
        "pct": float(r.get("涨跌幅") or 0) / 100,
        "volume": float(r.get("成交量") or 0),
        "turnover": float(r.get("成交额") or 0),
        "_source": "eastmoney",
    }


def fetch_snapshot(t: Ticker) -> dict:
    """主源（东财）失败时自动回退到腾讯（qt.gtimg.cn）。"""
    # 主源：东财，带重试
    try:
        return _retried_snapshot_em(t)
    except Exception as e1:
        # 回退：腾讯 HTTP
        try:
            from _fallback_sources import qt_snapshot
            data = qt_snapshot(t.code)
            data["_fallback_reason"] = f"em_failed: {type(e1).__name__}"
            return data
        except Exception as e2:
            raise RuntimeError(f"all snapshot sources failed: em={e1!s} | qt={e2!s}")


_retried_snapshot_em = with_retry(tries=2, base_delay=0.8)(_snapshot_em)


def _history_em(t: Ticker, days: int) -> list[dict]:
    ak = _ak()
    if t.market == "A":
        df = ak.stock_zh_a_hist(symbol=t.raw_code, period="daily", adjust="qfq")
    else:
        df = ak.stock_hk_hist(symbol=t.raw_code, period="daily", adjust="qfq")
    if df is None or df.empty:
        return []
    df = df.tail(days).rename(columns={
        "日期": "date", "开盘": "open", "收盘": "close",
        "最高": "high", "最低": "low", "成交量": "volume",
        "成交额": "turnover", "涨跌幅": "pct",
    })
    cols = [c for c in ["date", "open", "close", "high", "low", "volume", "turnover", "pct"] if c in df.columns]
    df = df[cols]
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    return df.to_dict(orient="records")


def fetch_history(t: Ticker, days: int) -> list[dict]:
    """主源（东财）失败 → 回退腾讯 K 线。"""
    try:
        return _retried_history_em(t, days)
    except Exception:
        try:
            from _fallback_sources import qt_kline_daily
            return qt_kline_daily(t.code, days)
        except Exception:
            return []


_retried_history_em = with_retry(tries=2, base_delay=0.8)(_history_em)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ticker")
    ap.add_argument("--history", type=int, default=0)
    ap.add_argument("--field", choices=["snapshot", "history", "all"], default="all")
    ap.add_argument("--no-cache", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    ttl = float(cfg.get("data_sources", {}).get("cache_ttl_hours", {}).get("prices", 1))

    t = normalize_ticker(args.ticker)
    out: dict[str, Any] = {"ticker": t.code, "fetched_at": now_str()}

    if args.field in ("snapshot", "all"):
        ck = f"snapshot_{t.code}"
        snap = None if args.no_cache else cache_get("prices", ck, ttl)
        if snap is None:
            snap = fetch_snapshot(t)
            cache_put("prices", ck, snap)
        out["snapshot"] = snap

    if args.field in ("history", "all") and args.history > 0:
        ck = f"hist_{t.code}_{args.history}"
        hist = None if args.no_cache else cache_get("prices", ck, ttl)
        if hist is None:
            hist = fetch_history(t, args.history)
            cache_put("prices", ck, hist)
        out["history"] = hist

    emit(out)


if __name__ == "__main__":
    main()
