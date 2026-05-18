"""
扫描自选股：当日 / 5 日 / 30 日表现 + 简单异动信号。

用法：
  python scan_watchlist.py
  python scan_watchlist.py --group core
"""
from __future__ import annotations

import argparse
from typing import Any

from _common import die, emit, load_watchlist, normalize_ticker, now_str
from fetch_quote import fetch_history, fetch_snapshot


def _pct(seq: list[dict], days: int) -> float | None:
    if len(seq) < days + 1:
        return None
    a = seq[-days - 1]["close"]
    b = seq[-1]["close"]
    if not a:
        return None
    return (b - a) / a


def _scan_one(ticker: str) -> dict[str, Any]:
    t = normalize_ticker(ticker)
    snap = fetch_snapshot(t)
    hist = fetch_history(t, 60)

    out: dict[str, Any] = {
        "ticker": t.code,
        "name": snap.get("name"),
        "price": snap.get("price"),
        "pct_today": snap.get("pct"),
        "pct_5d": _pct(hist, 5),
        "pct_30d": _pct(hist, 30),
        "signals": [],
    }

    pct_today = snap.get("pct") or 0
    if pct_today <= -0.05:
        out["signals"].append({"level": "yellow", "type": "daily_drop", "value": pct_today})
    if pct_today <= -0.08 and t.market == "A":
        out["signals"].append({"level": "red", "type": "daily_crash_a", "value": pct_today})
    if pct_today <= -0.15 and t.market == "HK":
        out["signals"].append({"level": "red", "type": "daily_crash_hk", "value": pct_today})

    if hist and len(hist) >= 21:
        avg20 = sum((r.get("volume") or 0) for r in hist[-21:-1]) / 20
        v = (snap.get("volume") or 0)
        if avg20 > 0 and v > avg20 * 3:
            out["signals"].append({"level": "yellow", "type": "volume_surge", "value": v / avg20})

    if hist and len(hist) >= 60:
        highs60 = max(r["close"] for r in hist[-60:])
        if snap.get("price") and snap["price"] >= highs60:
            out["signals"].append({"level": "green", "type": "new_60d_high"})
        lows60 = min(r["close"] for r in hist[-60:])
        if snap.get("price") and snap["price"] <= lows60:
            out["signals"].append({"level": "red", "type": "new_60d_low"})

    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", default=None, help="只扫描某个分组")
    args = ap.parse_args()

    wl = load_watchlist()
    groups = wl.get("groups", {})
    if args.group:
        groups = {args.group: groups.get(args.group, {})}

    rows = []
    for gname, g in groups.items():
        for item in (g.get("items") or []):
            try:
                r = _scan_one(item["ticker"])
                r["group"] = gname
                r["thesis"] = item.get("thesis")
                rows.append(r)
            except Exception as e:
                rows.append({"ticker": item.get("ticker"), "group": gname, "_error": str(e)})

    emit({"scanned_at": now_str(), "count": len(rows), "items": rows})


if __name__ == "__main__":
    main()
