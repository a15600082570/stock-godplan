"""
拉取个股新闻 + 公告（A 股 + 港股）

修复点（v2）：
  - 港股新闻：不再硬塞 5 位代码到 A 股接口，改为
      a) 通过 ak.stock_hk_security_profile_em 获取公司中文名
      b) 用公司中文名做关键词新闻搜索（财联社 telegraph + 东财关键词）
  - A 股公告：从 stock_notice_report("全部")+filter 改为 cninfo 按代码直查
  - 所有失败都返回 [{_error, _source}]，便于上游 build_brief 体现"覆盖度"

用法：
  python fetch_news.py 600519.SH
  python fetch_news.py 00700.HK --limit 10 --name 腾讯控股
  python fetch_news.py 600519.SH --kind announcement
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from typing import Iterable

import pandas as pd

from _common import (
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


def _df_to_records(df: pd.DataFrame, rename: dict, keep: Iterable[str]) -> list[dict]:
    if df is None or df.empty:
        return []
    df = df.rename(columns=rename)
    cols = [c for c in keep if c in df.columns]
    return df[cols].to_dict(orient="records")


# ─────────────────────── A 股 ───────────────────────

@with_retry(tries=3, base_delay=1.0,
            not_retry_on=(KeyboardInterrupt, SystemExit, ValueError, SyntaxError))
def _stock_news_em(symbol: str):
    return _ak().stock_news_em(symbol=symbol)


def fetch_news_a(code: str, limit: int) -> list[dict]:
    r"""A 股个股新闻
    三层兜底（按稳定性排序）：
      1. 东财个股新闻接口（按代码直取，最稳）   - em_stock_news_by_code
      2. 东财搜索 search-api-web JSONP（按词搜） - em_news_search
      3. 全部失败 → 返回 [{_status: "暂无新闻"}]（不走 akshare，已知有 \u bug）
    """
    errors: list[dict] = []
    name = _a_company_name(code)

    # 第 1 层：按代码直取（最稳）
    try:
        from _fallback_sources import em_stock_news_by_code
        rec = em_stock_news_by_code(code, limit)
        if rec:
            return rec[:limit]
        errors.append({"_source": "em_stock_news_by_code", "_note": "返回空"})
    except Exception as e:
        errors.append({"_source": "em_stock_news_by_code", "_error": str(e)[:200]})

    # 第 2 层：按关键词搜
    try:
        from _fallback_sources import em_news_search
        keywords = [k for k in (name, code) if k]
        for kw in keywords:
            try:
                rec = em_news_search(kw, limit)
                if rec:
                    return rec[:limit]
            except Exception as e:
                errors.append({"_source": f"em_news_search({kw})", "_error": str(e)[:200]})
    except Exception as e:
        errors.append({"_source": "em_news_search", "_error": str(e)[:200]})

    # 第 3 层：明确返回「暂无新闻」状态（区别于"拉取失败"）
    return [{
        "_status": "no_news",
        "title": "（今日暂无相关新闻）",
        "_source": "all_sources_empty",
        "_attempts": errors,
    }]


def _a_company_name(code: str) -> str | None:
    """A 股代码 → 中文简称。
    优先 1：从 watchlist.yaml 拿（最快，0 网络请求）
    优先 2：腾讯 qt.gtimg.cn（最稳）
    优先 3：东财全市场 spot
    """
    # 1) watchlist
    try:
        from _common import load_watchlist
        wl = load_watchlist()
        for g in (wl.get("groups") or {}).values():
            for it in (g.get("items") or []):
                tk = (it.get("ticker") or "").upper()
                if tk.startswith(code) or tk.endswith(f".{code}"):
                    return it.get("name")
                # 全代码匹配
                if tk.replace(".SH", "").replace(".SZ", "") == code:
                    return it.get("name")
    except Exception:
        pass

    # 2) 腾讯
    try:
        from _fallback_sources import qt_snapshot
        suf = ".SH" if code.startswith(("6", "9")) else ".SZ"
        snap = qt_snapshot(code + suf)
        if snap.get("name"):
            return snap["name"]
    except Exception:
        pass

    # 3) 东财
    try:
        ak = _ak()
        df = ak.stock_zh_a_spot_em()
        if df is None or df.empty:
            return None
        row = df[df["代码"] == code]
        if not row.empty and "名称" in row.columns:
            return str(row["名称"].iloc[0])
    except Exception:
        pass
    return None


@with_retry(tries=3, base_delay=1.0)
def _cninfo_announcements(code: str, start_date: str, end_date: str):
    return _ak().stock_zh_a_disclosure_report_cninfo(
        symbol=code, market="沪深京", category="",
        start_date=start_date, end_date=end_date,
    )


def fetch_announcements_a(code: str, limit: int) -> list[dict]:
    """A 股公告：用 cninfo（巨潮）按代码直查最近 90 天。"""
    ak = _ak()
    out: list[dict] = []
    end = datetime.now().date()
    start = end - timedelta(days=90)

    # 首选：cninfo（最权威，按代码直查）
    try:
        df = _cninfo_announcements(code, start.strftime("%Y%m%d"), end.strftime("%Y%m%d"))
        rec = _df_to_records(
            df,
            {"代码": "code", "简称": "name", "公告标题": "title",
             "公告时间": "published_at", "公告链接": "url"},
            ["title", "published_at", "url", "name"],
        )
        for r in rec[:limit]:
            r["_source"] = "cninfo"
        return rec[:limit]
    except Exception as e:
        out.append({"_error": str(e), "_source": "cninfo"})

    # 回退：东财
    try:
        df = ak.stock_notice_report(symbol="全部", date=end.strftime("%Y%m%d"))
        df = df[df["代码"] == code] if not df.empty else df
        rec = _df_to_records(
            df, {"公告标题": "title", "公告日期": "published_at"},
            ["title", "published_at"],
        )
        for r in rec[:limit]:
            r["_source"] = "eastmoney"
        return rec[:limit] or out
    except Exception as e:
        out.append({"_error": str(e), "_source": "eastmoney"})

    return out


# ─────────────────────── 港股 ───────────────────────

def _hk_company_name(code: str) -> str | None:
    """5 位港股代码 → 中文公司简称。"""
    ak = _ak()
    for fn in (
        lambda: ak.stock_hk_security_profile_em(symbol=code),
        lambda: ak.stock_hk_spot_em(),
    ):
        try:
            df = fn()
            if df is None or df.empty:
                continue
            if "证券简称" in df.columns:
                v = df["证券简称"].iloc[0]
                if v: return str(v)
            if "代码" in df.columns and "名称" in df.columns:
                row = df[df["代码"] == code]
                if not row.empty:
                    return str(row["名称"].iloc[0])
        except Exception:
            continue
    return None


def fetch_news_hk(code: str, limit: int, name: str | None = None) -> list[dict]:
    """
    港股新闻：AKShare 没有按代码直查的港股新闻接口；
    策略 = 拿到中文简称 → 用东财全市场新闻接口按关键词搜。
    """
    ak = _ak()
    company = name or _hk_company_name(code)
    if not company:
        return [{
            "_error": f"无法获取 {code} 的公司中文名",
            "_source": "hk_company_name",
            "_hint": "在 watchlist.yaml 里给该 ticker 加 name 字段后重试",
        }]

    out: list[dict] = []

    # 源 1：东财全市场新闻 by keyword
    try:
        df = ak.stock_news_em(symbol=company)
        rec = _df_to_records(
            df,
            {"关键词": "keyword", "新闻标题": "title", "新闻内容": "content",
             "发布时间": "published_at", "文章来源": "source", "新闻链接": "url"},
            ["title", "content", "published_at", "source", "url"],
        )
        for r in rec:
            r["_source"] = "eastmoney_keyword"
            r["_keyword"] = company
        out.extend(rec)
    except Exception as e:
        out.append({"_error": str(e), "_source": "eastmoney_keyword", "_keyword": company})

    # 源 2：财联社电报关键词（如果接口存在 — AKShare 不同版本字段不同）
    try:
        df = ak.stock_zh_a_alerts_cls()  # 财联社 A 股快讯（也包含中港相关）
        if df is not None and not df.empty and "内容" in df.columns:
            hits = df[df["内容"].str.contains(company, na=False)].head(limit)
            for r in hits.to_dict(orient="records"):
                out.append({
                    "title": r.get("内容", "")[:60],
                    "content": r.get("内容"),
                    "published_at": r.get("发布时间"),
                    "source": "财联社",
                    "_source": "cls_telegraph",
                    "_keyword": company,
                })
    except Exception:
        pass  # 这个源失败不打扰

    # 去重 by title
    seen, dedup = set(), []
    for r in out:
        t = r.get("title")
        if not t or t in seen:
            continue
        seen.add(t)
        dedup.append(r)

    if not dedup:
        return [{
            "_error": "所有港股新闻源均无数据",
            "_source": "all",
            "_keyword": company,
            "_hint": "港股新闻覆盖有限，建议把研报 PDF 用 smart_ingest 入到 RAG 作为补充",
        }]

    return dedup[:limit]


# ─────────────────────── main ───────────────────────

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ticker")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--name", default=None, help="港股可显式传中文名，避免反查")
    ap.add_argument("--kind", choices=["news", "announcement", "both"], default="both")
    ap.add_argument("--no-cache", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    ttl_news = float(cfg.get("data_sources", {}).get("cache_ttl_hours", {}).get("news", 0.5))
    ttl_ann = float(cfg.get("data_sources", {}).get("cache_ttl_hours", {}).get("announcements", 6))

    t = normalize_ticker(args.ticker)
    out = {"ticker": t.code, "fetched_at": now_str()}

    if args.kind in ("news", "both"):
        ck = f"news_{t.code}_{args.limit}"
        d = None if args.no_cache else cache_get("news", ck, ttl_news)
        if d is None:
            d = (fetch_news_a(t.raw_code, args.limit)
                 if t.market == "A"
                 else fetch_news_hk(t.raw_code, args.limit, args.name))
            cache_put("news", ck, d)
        out["news"] = d

    if args.kind in ("announcement", "both"):
        ck = f"ann_{t.code}_{args.limit}"
        d = None if args.no_cache else cache_get("announcements", ck, ttl_ann)
        if d is None:
            if t.market == "A":
                d = fetch_announcements_a(t.raw_code, args.limit)
            else:
                d = [{
                    "_note": "港股公告原文：https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=zh",
                    "_source": "hkex",
                }]
            cache_put("announcements", ck, d)
        out["announcements"] = d

    emit(out)


if __name__ == "__main__":
    main()
