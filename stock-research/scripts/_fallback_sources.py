"""
备用数据源：当东财 push2.* 接口断连时（RemoteDisconnected / RST），
直接走腾讯 / 新浪的轻量 HTTP 接口，绕开 akshare 内部的不稳定 host。

- 腾讯行情：http://qt.gtimg.cn/q=sh600519     （A 股 / 港股快照）
- 新浪指数：http://hq.sinajs.cn/list=sh000001 （指数快照）

这些接口已经稳定 10+ 年，返回纯文本，几乎不可能 502。
"""
from __future__ import annotations

import re
from typing import Optional

import requests

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 12_0) AppleWebKit/537.36 Chrome/126.0"
REFERER_SINA = "https://finance.sina.com.cn/"
TIMEOUT = 8


def _qt_get(symbols: list[str]) -> str:
    """调腾讯接口，symbols 形如 ['sh600519', 'sz002272', 'hk00700']。"""
    url = "http://qt.gtimg.cn/q=" + ",".join(symbols)
    r = requests.get(url, headers={"User-Agent": UA, "Referer": "https://gu.qq.com/"}, timeout=TIMEOUT)
    r.raise_for_status()
    r.encoding = "gbk"
    return r.text


def _sina_get(symbols: list[str]) -> str:
    """调新浪接口，symbols 形如 ['sh000001', 'sz399001']。"""
    url = "https://hq.sinajs.cn/list=" + ",".join(symbols)
    r = requests.get(url, headers={"User-Agent": UA, "Referer": REFERER_SINA}, timeout=TIMEOUT)
    r.raise_for_status()
    r.encoding = "gbk"
    return r.text


# ─────────────────────── 单只快照（腾讯优先） ───────────────────────

def qt_snapshot(ticker_code: str) -> dict:
    """ticker_code 形如 600519.SH / 002272.SZ / 00700.HK。"""
    sym = _to_qt_symbol(ticker_code)
    text = _qt_get([sym])
    return _parse_qt_one(text, sym)


def _to_qt_symbol(code: str) -> str:
    if code.endswith(".HK"):
        return "hk" + code.replace(".HK", "")
    if code.endswith(".SH"):
        return "sh" + code.replace(".SH", "")
    if code.endswith(".SZ"):
        return "sz" + code.replace(".SZ", "")
    raise ValueError(f"unknown code: {code}")


def _parse_qt_one(text: str, sym: str) -> dict:
    """
    腾讯返回：v_sh600519="1~贵州茅台~600519~1234.56~1200.00~1230.00~123456~..."
    字段（0-indexed）：
      0: 未知(标志)  1: 名称   2: 代码    3: 最新价  4: 昨收
      5: 今开       6: 成交量(手) 7: 外盘   8: 内盘
      30: 涨跌额    31: 涨跌幅(%)  32: 最高   33: 最低
      36: 成交额(万)  43: 振幅(%)   44: 总市值   45: 流通市值  46: PE-动态
      49: PB
    港股字段位置略有差异；为安全起见用 None-safe 处理
    """
    m = re.search(rf'v_{re.escape(sym)}="([^"]*)"', text)
    if not m:
        raise RuntimeError(f"无法解析腾讯返回: {text[:120]}")
    p = m.group(1).split("~")

    def _f(idx: int, scale: float = 1.0) -> float | None:
        if idx >= len(p) or not p[idx] or p[idx] == "-":
            return None
        try:
            return float(p[idx]) * scale
        except (ValueError, TypeError):
            return None

    return {
        "name": p[1] if len(p) > 1 else None,
        "price": _f(3),
        "prev_close": _f(4),
        "open": _f(5),
        "volume": _f(6, scale=100.0),     # 手 → 股
        "high": _f(33),
        "low": _f(34),
        "pct": (_f(32) or 0) / 100,        # 百分比 → 小数
        "turnover": _f(37, scale=10000),   # 万 → 元
        "mkt_cap": _f(45, scale=1e8),      # 总市值 (亿) → 元
        "pe_ttm": _f(39),
        "pb": _f(46),
        "_source": "qt.gtimg.cn",
    }


# ─────────────────────── 大盘指数（新浪优先） ───────────────────────

# 指数 → 新浪符号
SINA_INDICES_A = {
    "000001.SH": ("上证指数", "sh000001"),
    "399001.SZ": ("深证成指", "sz399001"),
    "399006.SZ": ("创业板指", "sz399006"),
    "000688.SH": ("科创50",   "sh000688"),
}
SINA_INDICES_HK = {
    # 港股指数走腾讯（新浪的港股指数 hkHSI 也可）
    "HSI":    ("恒生指数",       "hkHSI"),
    "HSCEI":  ("恒生中国企业指数", "hkHSCEI"),
    "HSTECH": ("恒生科技指数",    "hkHSTECH"),
}


def sina_index_a() -> list[dict]:
    out = []
    syms = [s for _, (_, s) in SINA_INDICES_A.items()]
    try:
        text = _sina_get(syms)
    except Exception as e:
        return [{"_error": f"sina_index_a: {e}", "_source": "sina"}]
    for code, (name, sym) in SINA_INDICES_A.items():
        m = re.search(rf'var hq_str_{re.escape(sym)}="([^"]*)"', text)
        if not m:
            out.append({"code": code, "name": name, "_error": "未解析到", "_source": "sina"})
            continue
        p = m.group(1).split(",")
        # 新浪指数字段：0=名 1=今开 2=昨收 3=最新 4=最高 5=最低 ...
        try:
            price = float(p[3]) if len(p) > 3 and p[3] else None
            prev = float(p[2]) if len(p) > 2 and p[2] else None
            pct = (price - prev) / prev if price and prev else None
            out.append({
                "code": code, "name": name,
                "price": price, "pct": pct,
                "_source": "sina",
            })
        except Exception as e:
            out.append({"code": code, "name": name, "_error": str(e), "_source": "sina"})
    return out


def qt_index_hk() -> list[dict]:
    out = []
    syms = [s for _, (_, s) in SINA_INDICES_HK.items()]
    try:
        text = _qt_get(syms)
    except Exception as e:
        return [{"_error": f"qt_index_hk: {e}", "_source": "qt"}]
    for code, (name, sym) in SINA_INDICES_HK.items():
        m = re.search(rf'v_{re.escape(sym)}="([^"]*)"', text)
        if not m:
            out.append({"code": code, "name": name, "_error": "未解析到", "_source": "qt"})
            continue
        p = m.group(1).split("~")
        try:
            price = float(p[3]) if len(p) > 3 and p[3] else None
            pct = float(p[32]) / 100 if len(p) > 32 and p[32] else None
            out.append({
                "code": code, "name": name,
                "price": price, "pct": pct,
                "_source": "qt",
            })
        except Exception as e:
            out.append({"code": code, "name": name, "_error": str(e), "_source": "qt"})
    return out


# ─────────────────────── 港股 K 线（腾讯） ───────────────────────

def qt_kline_daily(ticker_code: str, days: int = 60) -> list[dict]:
    """简单获取日 K 线（最近 days 天）。"""
    sym = _to_qt_symbol(ticker_code)
    market = "fqkline/get_day_full" if not sym.startswith("hk") else "kline/kline"
    url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,{days},qfq"
    try:
        r = requests.get(url, headers={"User-Agent": UA, "Referer": "https://gu.qq.com/"}, timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json()
        rows = (data.get("data", {}).get(sym, {}).get("qfqday")
                or data.get("data", {}).get(sym, {}).get("day", []))
        out = []
        for row in rows[-days:]:
            if len(row) < 6:
                continue
            try:
                out.append({
                    "date": row[0],
                    "open": float(row[1]),
                    "close": float(row[2]),
                    "high": float(row[3]),
                    "low": float(row[4]),
                    "volume": float(row[5]),
                })
            except (ValueError, TypeError):
                continue
        return out
    except Exception:
        return []


# ─────────────────────── 东财新闻搜索（绕开 akshare \u bug） ───────────────────────

import json as _json
import time as _time


def em_news_search(keyword: str, limit: int = 10) -> list[dict]:
    """
    直调东财搜索 API，避开 akshare 1.18 `stock_news_em` 的内部 regex bug。
    keyword 可以是代码或公司中文名。
    """
    url = "https://search-api-web.eastmoney.com/search/jsonp"
    cb = f"jQuery{int(_time.time() * 1000)}"
    payload = {
        "uid": "",
        "keyword": keyword,
        "type": ["cmsArticleWebOld"],
        "client": "web",
        "clientType": "web",
        "clientVersion": "curr",
        "param": {
            "cmsArticleWebOld": {
                "searchScope": "default",
                "sort": "default",
                "pageIndex": 1,
                "pageSize": max(limit, 5),
                "preTag": "<em>",
                "postTag": "</em>",
            }
        },
    }
    params = {"cb": cb, "param": _json.dumps(payload, ensure_ascii=False), "_": str(int(_time.time() * 1000))}
    headers = {
        "User-Agent": UA,
        "Referer": "https://so.eastmoney.com/",
        "Accept": "*/*",
    }

    r = requests.get(url, params=params, headers=headers, timeout=TIMEOUT)
    r.raise_for_status()
    text = r.text.strip()
    # 形如 jQueryxxx({"result": ...});
    m = re.match(r"[^(]+\((.+)\)\s*;?\s*$", text, re.DOTALL)
    if not m:
        raise RuntimeError(f"无法解析 jsonp: {text[:120]}")
    data = _json.loads(m.group(1))

    items = (data.get("result", {}) or {}).get("cmsArticleWebOld", []) or []
    tag_re = re.compile(r"<[^>]+>")
    out = []
    for it in items[:limit]:
        out.append({
            "title": tag_re.sub("", it.get("title", "") or ""),
            "content": tag_re.sub("", (it.get("content") or ""))[:300],
            "published_at": it.get("date") or it.get("showTime"),
            "source": it.get("mediaName") or it.get("source"),
            "url": it.get("url"),
            "_source": "em_search_jsonp",
            "_keyword": keyword,
        })
    return out


# ─────────────────────── 东财个股新闻（按代码直取，最稳） ───────────────────────

def _to_em_mtypecode(code: str) -> str:
    """A 股/港股代码 → 东财 mTypeAndCode 格式。
    - 上证 600xxx → 1.600xxx
    - 深证 0xx/3xx → 0.0xx/3xx
    - 港股 .HK → 116.xxxx
    """
    code = code.strip().upper()
    if code.endswith(".HK"):
        num = code.replace(".HK", "").zfill(5)
        return f"116.{num}"
    if code.endswith(".SH"):
        return f"1.{code.replace('.SH', '')}"
    if code.endswith(".SZ"):
        return f"0.{code.replace('.SZ', '')}"
    raise ValueError(f"unknown code: {code}")


def em_stock_news_by_code(code: str, limit: int = 10) -> list[dict]:
    """直调东财「个股新闻」接口，按股票代码精确取，不走关键词搜索。
    比 em_news_search 更稳：因为不依赖搜索引擎匹配，纯按代码 ID 取。
    """
    mcode = _to_em_mtypecode(code)
    cb = f"jQuery{int(_time.time() * 1000)}"
    url = "https://np-listapi.eastmoney.com/comm/wap/getListInfo"
    params = {
        "cb": cb,
        "client": "wap",
        "type": "4",
        "mTypeAndCode": mcode,
        "pageIndex": "1",
        "pageSize": str(max(limit, 10)),
        "callback": cb,
    }
    headers = {
        "User-Agent": UA,
        "Referer": "https://wap.eastmoney.com/",
        "Accept": "*/*",
    }
    r = requests.get(url, params=params, headers=headers, timeout=TIMEOUT)
    r.raise_for_status()
    text = r.text.strip()
    m = re.match(r"[^(]+\((.+)\)\s*;?\s*$", text, re.DOTALL)
    if not m:
        raise RuntimeError(f"无法解析 jsonp: {text[:120]}")
    data = _json.loads(m.group(1))

    items = (data.get("data", {}) or {}).get("list", []) or []
    out = []
    for it in items[:limit]:
        out.append({
            "title": (it.get("Art_Title") or "").strip(),
            "content": (it.get("Art_Abstract") or it.get("Art_Title") or "")[:300].strip(),
            "published_at": it.get("Art_ShowTime") or it.get("Art_CreateTime"),
            "source": it.get("Art_MediaName") or it.get("MediaName") or "东方财富",
            "url": it.get("Art_Url") or it.get("Art_UniqueUrl"),
            "_source": "em_stock_news_by_code",
            "_code": code,
        })
    return out


if __name__ == "__main__":
    import json, sys
    code = sys.argv[1] if len(sys.argv) > 1 else "002272.SZ"
    keyword = sys.argv[2] if len(sys.argv) > 2 else "川润股份"
    print(json.dumps({
        "snapshot": qt_snapshot(code),
        "a_indices": sina_index_a(),
        "hk_indices": qt_index_hk(),
        "kline_5": qt_kline_daily(code, 5),
        "news_by_code_first_3": em_stock_news_by_code(code, 3),
        "news_by_search_first_3": em_news_search(keyword, 3),
    }, ensure_ascii=False, indent=2, default=str))
