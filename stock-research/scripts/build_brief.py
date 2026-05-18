"""
日报数据编排器（核心修复点）

之前的问题：Agent 在被 cron 调起时只看 skill 描述就开始写日报，
经常用 LLM 自带知识编市场新闻、跳过逐只自选股拉数据 → 日报跟个股无关。

现在改为：cron → 本脚本 → 把【所有真实数据】打成一个 JSON / Markdown 上下文
        → Agent 拿到这份"既成事实"再写文案 + 推飞书。
Agent 不再负责数据获取，只负责"把这堆数据写成人话"。

用法：
  python build_brief.py post_market
  python build_brief.py pre_market
  python build_brief.py weekly
  python build_brief.py risk_weekly

输出：
  ~/stock-research/reports/{date}/brief-context-{mode}.json   ← 给 Agent 读
  ~/stock-research/reports/{date}/brief-context-{mode}.md     ← 人可读
"""
from __future__ import annotations

import argparse
import json
import sys
import traceback
from datetime import datetime
from pathlib import Path

from _common import emit, load_watchlist, normalize_ticker, now_str, report_dir, today_str
from fetch_market import fetch_flows, fetch_indices
from fetch_news import fetch_announcements_a, fetch_news_a, fetch_news_hk
from fetch_quote import fetch_history, fetch_snapshot


# ─────────────────────── 单只股票数据收集 ───────────────────────

def _pct(seq: list[dict], days: int) -> float | None:
    if len(seq) < days + 1:
        return None
    a = seq[-days - 1].get("close")
    b = seq[-1].get("close")
    if not a:
        return None
    return (b - a) / a


def _safe(fn, *a, **kw):
    """所有数据源调用都要包裹：失败不中止，记录 _error。"""
    try:
        return fn(*a, **kw), None
    except Exception as e:
        return None, f"{fn.__name__}: {e}"


def _signals(snap: dict, hist: list[dict], market: str) -> list[dict]:
    out = []
    pct = snap.get("pct") or 0
    if pct <= -0.05:
        out.append({"level": "yellow", "type": "daily_drop", "value": pct})
    if pct <= -0.08 and market == "A":
        out.append({"level": "red", "type": "daily_crash_a", "value": pct})
    if pct <= -0.15 and market == "HK":
        out.append({"level": "red", "type": "daily_crash_hk", "value": pct})
    if hist and len(hist) >= 21:
        avg20 = sum((r.get("volume") or 0) for r in hist[-21:-1]) / 20
        v = snap.get("volume") or 0
        if avg20 > 0 and v > avg20 * 3:
            out.append({"level": "yellow", "type": "volume_surge", "value": round(v / avg20, 2)})
    if hist and len(hist) >= 60:
        highs60 = max(r["close"] for r in hist[-60:])
        lows60 = min(r["close"] for r in hist[-60:])
        if snap.get("price") and snap["price"] >= highs60:
            out.append({"level": "green", "type": "new_60d_high"})
        if snap.get("price") and snap["price"] <= lows60:
            out.append({"level": "red", "type": "new_60d_low"})
    return out


def collect_one(item: dict, news_limit: int = 8, ann_limit: int = 5) -> dict:
    t = normalize_ticker(item["ticker"])
    errors: list[str] = []

    snap, e = _safe(fetch_snapshot, t)
    if e: errors.append(e)
    snap = snap or {}

    hist, e = _safe(fetch_history, t, 60)
    if e: errors.append(e)
    hist = hist or []

    if t.market == "A":
        news, e = _safe(fetch_news_a, t.raw_code, news_limit)
        if e: errors.append(e)
        ann, e = _safe(fetch_announcements_a, t.raw_code, ann_limit)
        if e: errors.append(e)
    else:
        news, e = _safe(fetch_news_hk, t.raw_code, news_limit, item.get("name"))
        if e: errors.append(e)
        ann = []

    return {
        "ticker": t.code,
        "market": t.market,
        "name": item.get("name") or snap.get("name"),
        "thesis": item.get("thesis"),
        "watch_points": item.get("watch_points", []),
        "price": snap.get("price"),
        "pct_today": snap.get("pct"),
        "pct_5d": _pct(hist, 5),
        "pct_30d": _pct(hist, 30),
        "volume": snap.get("volume"),
        "turnover": snap.get("turnover"),
        "pe_ttm": snap.get("pe_ttm"),
        "pb": snap.get("pb"),
        "mkt_cap": snap.get("mkt_cap"),
        "signals": _signals(snap, hist, t.market),
        "news": news or [],
        "announcements": ann or [],
        "_errors": errors,
    }


# ─────────────────────── 各模式编排 ───────────────────────

def collect_market() -> dict:
    indices, e1 = _safe(fetch_indices)
    flows, e2 = _safe(fetch_flows)
    return {
        "indices": indices or {},
        "flows": flows or {},
        "_errors": [e for e in [e1, e2] if e],
    }


def build(mode: str) -> dict:
    wl = load_watchlist()
    groups = wl.get("groups", {})

    per_stock: list[dict] = []
    for gname, g in groups.items():
        for item in (g.get("items") or []):
            try:
                r = collect_one(item)
                r["group"] = gname
                per_stock.append(r)
            except Exception as ex:
                per_stock.append({
                    "ticker": item.get("ticker"),
                    "group": gname,
                    "_fatal": f"{ex}\n{traceback.format_exc(limit=2)}",
                })

    high = [s for s in per_stock if any(x.get("level") == "red" for x in s.get("signals", []))]
    mid = [s for s in per_stock if any(x.get("level") == "yellow" for x in s.get("signals", []))]

    ctx = {
        "mode": mode,
        "generated_at": now_str(),
        "date": today_str(),
        "watchlist_count": len(per_stock),
        "market": collect_market(),
        "per_stock": per_stock,
        "high_risk": [s["ticker"] for s in high],
        "yellow_signals": [s["ticker"] for s in mid],
        "data_coverage": {
            "stocks_total": len(per_stock),
            "stocks_with_news": sum(
                1 for s in per_stock
                if any(not n.get("_error") and n.get("_status") != "no_news" for n in (s.get("news") or []))
            ),
            "stocks_with_announcements": sum(1 for s in per_stock if s.get("announcements")),
            "stocks_with_errors": sum(1 for s in per_stock if s.get("_errors")),
        },
    }
    return ctx


# ─────────────────────── 人可读版（给 Agent 当 prompt 上下文最好用 MD） ───────────────────────

def to_markdown(ctx: dict) -> str:
    lines: list[str] = []
    L = lines.append

    L(f"# 日报数据上下文 · {ctx['mode']}")
    L(f"> 生成时间：{ctx['generated_at']} | 自选股数：{ctx['watchlist_count']}")
    L("")
    L("## 🔴 输出三条铁律（输出前必须自检，不满足重写）")
    L("")
    L("```")
    L("铁律 1（必填操作建议）：每只股票末尾必须含「📊 操作建议」段（判断/周期/涨跌预测/依据/风险点）")
    L("铁律 2（保留链接）：公告/新闻必须用 [标题](url) 格式，URL 从下方「📋 消息·公告/新闻渲染块」原样复制")
    L("铁律 3（四段顺序）：每只股票按「信号 → 新闻 → 公告 → 📊操作建议」四段输出，缺一不可")
    L("```")
    L("")
    L("❌ 反例（违反铁律 1+2）：「公告（5条，4/25）：业绩说明会、定增自查…」（缺链接、缺操作建议）")
    L("✅ 正例：见 stock-daily-brief skill §3 模板，或本文件末尾「📋 渲染块」直接复制粘贴")
    L("")
    L('**数据来源**：AKShare / 巨潮 / 东财。禁止用 LLM 自带知识编造任何新闻或财务数据。**禁止用旧话术「仅作研究记录，不构成投资建议」**，改用「个人研究记录，预测涉及不确定性，仅供参考」。')
    L("")

    # 数据覆盖率
    dc = ctx["data_coverage"]
    L(f"## 数据覆盖度自检")
    L(f"- 总自选股：{dc['stocks_total']}")
    L(f"- 拉到新闻的：{dc['stocks_with_news']}")
    L(f"- 拉到公告的：{dc['stocks_with_announcements']}")
    L(f"- 有数据错误的：{dc['stocks_with_errors']}（详见各只 `_errors` 字段）")
    L("")

    # 大盘
    L("## 大盘")
    for x in (ctx["market"].get("indices") or {}).get("a_share", []):
        if "_error" in x:
            L(f"- ⚠ A股指数获取失败：{x['_error']}")
            continue
        L(f"- {x['name']} {x['price']:.2f} ({x['pct']*100:+.2f}%)")
    for x in (ctx["market"].get("indices") or {}).get("hk", []):
        if "_error" in x:
            L(f"- ⚠ 港股指数获取失败：{x['_error']}")
            continue
        L(f"- {x['name']} {x['price']:.2f} ({x['pct']*100:+.2f}%)")
    L("")

    # 逐只自选股（关键！）
    L("## 自选股逐只明细（写日报必须每只都覆盖到）")
    for s in ctx["per_stock"]:
        L("")
        L(f"### {s.get('name') or s['ticker']}（{s['ticker']}）· {s.get('group','')}")
        if s.get("_fatal"):
            L(f"- ❌ 致命错误：{s['_fatal']}")
            continue
        price = s.get("price")
        pct = s.get("pct_today")
        if price is not None and pct is not None:
            L(f"- 现价 {price} ({pct*100:+.2f}%) | 5日 {(s.get('pct_5d') or 0)*100:+.2f}% | 30日 {(s.get('pct_30d') or 0)*100:+.2f}%")
        if s.get("pe_ttm"):
            L(f"- PE-TTM {s['pe_ttm']} | PB {s.get('pb')} | 市值 {s.get('mkt_cap')}")
        if s.get("thesis"):
            L(f"- 投资逻辑：{s['thesis']}")
        if s.get("watch_points"):
            L(f"- 关注点：{', '.join(s['watch_points'])}")
        if s.get("signals"):
            L(f"- 异动信号：{json.dumps(s['signals'], ensure_ascii=False)}")
        news_list = s.get("news") or []
        real_news = [n for n in news_list if not n.get("_error") and n.get("_status") != "no_news"]
        no_news_marker = any(n.get("_status") == "no_news" for n in news_list)
        news_errors = [n for n in news_list if n.get("_error")]

        if real_news:
            L(f"- 最近新闻 ({len(real_news)} 条)：")
            for n in real_news[:5]:
                date = n.get('published_at', '-')
                title = (n.get('title') or '-').strip()
                src = n.get('source', '-')
                url = n.get('url') or ''
                title_md = f"[{title}]({url})" if url else title
                L(f"    - [{date}] {title_md} — {src}")
        elif no_news_marker:
            L(f"- 最近新闻：今日暂无相关新闻（数据源已尝试，无内容）")
        elif news_errors:
            L(f"- 最近新闻：⚠ 拉取失败")
            for n in news_errors[:3]:
                L(f"    - {n.get('_source','?')}: {n.get('_error','-')[:120]}")
        else:
            L(f"- 最近新闻：无")
        if s.get("announcements"):
            L(f"- 最近公告 ({len(s['announcements'])} 条)：")
            for a in s["announcements"][:5]:
                date = a.get('published_at', '-')
                title = (a.get('title') or '-').strip()
                url = a.get('url') or ''
                title_md = f"[{title}]({url})" if url else title
                L(f"    - [{date}] {title_md}")
        if s.get("_errors"):
            L(f"- ⚠ 数据获取错误：{s['_errors']}")
    L("")

    # 风险汇总
    L("## 风险汇总")
    L(f"- 🔴 高风险：{ctx['high_risk'] or '无'}")
    L(f"- 🟡 黄色信号：{ctx['yellow_signals'] or '无'}")
    L("")

    # ─────────────────────────────────────────────────────────────
    # 飞书消息·公告/新闻预渲染块（Agent 必须原样复制粘贴，禁止压缩）
    # ─────────────────────────────────────────────────────────────
    L("---")
    L("")
    L("## 📋 飞书消息·公告/新闻渲染块（写消息时把 ```代码块``` 之间的内容原样粘贴到飞书消息里，不要重写、不要压缩、不要剥链接）")
    L("")
    for s in ctx["per_stock"]:
        if s.get("_fatal"):
            continue
        name = s.get("name") or s["ticker"]
        L(f"### {name}（{s['ticker']}）·【公告/新闻区块·原样复制】")
        L("```")
        # 新闻块
        news_list = s.get("news") or []
        real_news = [n for n in news_list if not n.get("_error") and n.get("_status") != "no_news"]
        no_news_marker = any(n.get("_status") == "no_news" for n in news_list)
        news_errors = [n for n in news_list if n.get("_error")]

        if real_news:
            L(f"新闻（{len(real_news)} 条）：")
            for n in real_news[:5]:
                date = n.get('published_at', '-')
                title = (n.get('title') or '-').strip()
                src = n.get('source', '-')
                url = n.get('url') or ''
                title_md = f"[{title}]({url})" if url else title
                L(f"- [{date}] {title_md} — {src}")
            if len(real_news) > 5:
                L(f"- … 等共 {len(real_news)} 条")
        elif no_news_marker:
            L("新闻：今日暂无")
        elif news_errors:
            L("新闻：⚠ 拉取失败")
        else:
            L("新闻：无")

        # 公告块
        anns = s.get("announcements") or []
        valid_anns = [a for a in anns if a.get("title")]
        if valid_anns:
            L(f"公告（{len(valid_anns)} 条）：")
            for a in valid_anns[:5]:
                date = a.get('published_at', '-')
                title = (a.get('title') or '-').strip()
                url = a.get('url') or ''
                title_md = f"[{title}]({url})" if url else title
                L(f"- [{date}] {title_md}")
            if len(valid_anns) > 5:
                L(f"- … 等共 {len(valid_anns)} 条")
        else:
            L("公告：无")
        L("```")
        L("")

    return "\n".join(lines)


# ─────────────────────── main ───────────────────────

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["pre_market", "post_market", "weekly", "risk_weekly"])
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--stdout", action="store_true", help="同时把 JSON 打到 stdout")
    args = ap.parse_args()

    ctx = build(args.mode)
    out_dir = Path(args.out_dir).expanduser() if args.out_dir else report_dir()
    json_path = out_dir / f"brief-context-{args.mode}.json"
    md_path = out_dir / f"brief-context-{args.mode}.md"

    json_path.write_text(json.dumps(ctx, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    md_path.write_text(to_markdown(ctx), encoding="utf-8")

    summary = {
        "mode": args.mode,
        "json": str(json_path),
        "md": str(md_path),
        "coverage": ctx["data_coverage"],
        "high_risk_count": len(ctx["high_risk"]),
        "yellow_signal_count": len(ctx["yellow_signals"]),
    }
    if args.stdout:
        emit(ctx)
    else:
        emit(summary)


if __name__ == "__main__":
    main()
