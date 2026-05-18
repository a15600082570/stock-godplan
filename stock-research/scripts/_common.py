"""
通用工具：路径、配置、缓存、ticker 归一化、跨平台。
所有 fetch_* / scan_* 脚本都从这里导入。
"""
from __future__ import annotations

import functools
import json
import os
import random
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

import yaml

ROOT = Path(os.path.expanduser("~/stock-research"))
DATA = ROOT / "data"
REPORTS = ROOT / "reports"
KB = ROOT / "knowledge-base"


def load_config() -> dict:
    p = ROOT / "config.yaml"
    if not p.exists():
        return {}
    with open(p, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_watchlist() -> dict:
    p = ROOT / "watchlist.yaml"
    if not p.exists():
        return {"groups": {}}
    with open(p, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {"groups": {}}


# ───────────── ticker 归一化 ─────────────

@dataclass
class Ticker:
    code: str          # 规范代码：600519.SH / 00700.HK
    market: str        # "A" or "HK"
    raw_code: str      # 仅数字部分，AKShare 风格

    @property
    def ak_symbol(self) -> str:
        """AKShare 行情接口需要的 symbol。"""
        return self.raw_code


def _infer_a_suffix(num: str) -> str:
    """A 股代码 → .SH 或 .SZ。
    6xx / 9xx → 上交所；00x / 002 / 003 / 30x → 深交所；688 / 689 科创板归沪。
    """
    if num.startswith(("6", "9")):
        return ".SH"
    return ".SZ"


def normalize_ticker(s: str) -> Ticker:
    """
    鲁棒识别：
      600519 / 600519.SH / sh600519 / SH600519
      002272 / 002272.SZ / sz002272
      00700 / 00700.HK / 700.HK / 700  → 港股
    """
    s = (s or "").strip().upper().replace(" ", "")

    # 1) 显式 .HK 后缀
    if s.endswith(".HK"):
        body = s[:-3]
        if body.isdigit():
            num = body.zfill(5)
            return Ticker(code=f"{num}.HK", market="HK", raw_code=num)

    # 2) A 股：可带 .SH/.SZ 后缀 或 SH/SZ 前缀
    m = re.match(r"^(?:(SH|SZ))?(\d{6})(?:\.(SH|SZ))?$", s)
    if m:
        prefix, num, suffix = m.group(1), m.group(2), m.group(3)
        suf = "." + (suffix or prefix) if (suffix or prefix) else _infer_a_suffix(num)
        return Ticker(code=f"{num}{suf}", market="A", raw_code=num)

    # 3) 纯数字 ≤ 5 位 → 港股
    if s.isdigit() and 1 <= len(s) <= 5:
        num = s.zfill(5)
        return Ticker(code=f"{num}.HK", market="HK", raw_code=num)

    raise ValueError(f"无法识别的代码：{s}")


# ───────────── 缓存 ─────────────

def cache_path(category: str, key: str) -> Path:
    p = DATA / category
    p.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.\-]", "_", key)
    return p / f"{safe}.json"


def cache_get(category: str, key: str, ttl_hours: float) -> Any | None:
    p = cache_path(category, key)
    if not p.exists():
        return None
    age = time.time() - p.stat().st_mtime
    if age > ttl_hours * 3600:
        return None
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def cache_put(category: str, key: str, data: Any) -> Path:
    p = cache_path(category, key)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    return p


# ───────────── 时间戳 ─────────────

def now_str(fmt: str = "%Y-%m-%d %H:%M") -> str:
    return datetime.now().strftime(fmt)


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def report_dir(date: str | None = None) -> Path:
    d = date or today_str()
    p = REPORTS / d
    p.mkdir(parents=True, exist_ok=True)
    return p


# ───────────── 输出 ─────────────

# ───────────── 网络重试装饰器 ─────────────

def with_retry(
    *,
    tries: int = 3,
    base_delay: float = 0.8,
    backoff: float = 1.8,
    retry_on: tuple = (Exception,),
    not_retry_on: tuple = (KeyboardInterrupt, SystemExit),
    log_prefix: str = "",
) -> Callable:
    """指数退避重试装饰器，专治 RemoteDisconnected / ConnectionError / ProxyError。"""
    def deco(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            last_exc = None
            for i in range(tries):
                try:
                    return fn(*args, **kwargs)
                except not_retry_on:
                    raise
                except retry_on as e:
                    last_exc = e
                    if i == tries - 1:
                        break
                    delay = base_delay * (backoff ** i) + random.uniform(0, 0.3)
                    print(f"[retry{log_prefix}] {fn.__name__} 第{i+1}/{tries}次失败：{type(e).__name__}: {str(e)[:80]}，{delay:.1f}s 后重试",
                          file=sys.stderr)
                    time.sleep(delay)
            raise last_exc  # type: ignore[misc]
        return wrapper
    return deco


def emit(payload: dict | list | str, *, as_json: bool = True) -> None:
    """统一输出 JSON 给 Agent 消费。"""
    if as_json and not isinstance(payload, str):
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        print(payload)


def die(msg: str, code: int = 1) -> None:
    print(json.dumps({"error": msg}, ensure_ascii=False), file=sys.stderr)
    sys.exit(code)
