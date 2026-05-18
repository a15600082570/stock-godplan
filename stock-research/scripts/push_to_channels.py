"""
push_to_channels.py — 多 channel 通用推送

设计：
- 不持有任何业务逻辑，只做"把一段 Markdown 推送到 config.yaml 的 channels 列表"
- 支持飞书自定义机器人 / Slack / Discord / 钉钉 / 企业微信 / Telegram / 通用 webhook
- url/token 支持 ${ENV_NAME} 读环境变量，避免硬编码到 git
- 支持 --dry-run 干跑（只打印不真发）
- 任一 channel 失败不影响其他 channel

用法：
  python push_to_channels.py <markdown_file>          # 推送 markdown 文件到所有 enabled channel
  python push_to_channels.py <markdown_file> --dry-run  # 干跑
  python push_to_channels.py <markdown_file> --only my-feishu-group  # 只推送指定 channel
  echo "msg" | python push_to_channels.py -          # 从 stdin 读

配置示例见 config.yaml 的 channels: 节。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests
import yaml

PROJ_DIR = Path.home() / "stock-research"
CONFIG_PATH = PROJ_DIR / "config.yaml"
LOG_DIR = PROJ_DIR / "data" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

TIMEOUT = 10
ENV_RE = re.compile(r"\$\{([A-Z_][A-Z0-9_]*)\}")


def expand_env(value: str | None) -> str:
    """${ENV_NAME} → 实际值；未设置则返回 ''"""
    if not value or not isinstance(value, str):
        return value or ""
    return ENV_RE.sub(lambda m: os.environ.get(m.group(1), ""), value)


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}


def log(line: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    msg = f"[{ts}] {line}"
    print(msg, file=sys.stderr)
    log_file = LOG_DIR / f"push-{time.strftime('%Y%m%d')}.log"
    with log_file.open("a", encoding="utf-8") as f:
        f.write(msg + "\n")


# ───────────────────────── channel adapters ─────────────────────────

def push_feishu_webhook(cfg: dict, md: str) -> tuple[bool, str]:
    """飞书自定义机器人 markdown 卡片"""
    url = expand_env(cfg.get("url"))
    secret = expand_env(cfg.get("secret"))
    if not url:
        return False, "missing url"

    payload: dict[str, Any] = {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "elements": [{"tag": "markdown", "content": md}],
        },
    }
    if secret:
        ts = str(int(time.time()))
        sign_str = f"{ts}\n{secret}"
        sign = base64.b64encode(hmac.new(sign_str.encode(), digestmod=hashlib.sha256).digest()).decode()
        payload["timestamp"] = ts
        payload["sign"] = sign
    r = requests.post(url, json=payload, timeout=TIMEOUT)
    ok = r.status_code == 200 and (r.json().get("StatusCode") == 0 or r.json().get("code") == 0)
    return ok, f"HTTP {r.status_code} {r.text[:200]}"


def push_slack_webhook(cfg: dict, md: str) -> tuple[bool, str]:
    url = expand_env(cfg.get("url"))
    if not url:
        return False, "missing url"
    r = requests.post(url, json={"text": md, "mrkdwn": True}, timeout=TIMEOUT)
    return r.status_code == 200, f"HTTP {r.status_code} {r.text[:200]}"


def push_discord_webhook(cfg: dict, md: str) -> tuple[bool, str]:
    url = expand_env(cfg.get("url"))
    if not url:
        return False, "missing url"
    # Discord 限制 2000 字符
    if len(md) > 1950:
        md = md[:1950] + "\n…（截断）"
    r = requests.post(url, json={"content": md}, timeout=TIMEOUT)
    return r.status_code in (200, 204), f"HTTP {r.status_code} {r.text[:200]}"


def push_dingtalk_webhook(cfg: dict, md: str) -> tuple[bool, str]:
    url = expand_env(cfg.get("url"))
    secret = expand_env(cfg.get("secret"))
    if not url:
        return False, "missing url"
    if secret:
        ts = str(round(time.time() * 1000))
        sign_str = f"{ts}\n{secret}"
        sign = base64.b64encode(hmac.new(secret.encode(), sign_str.encode(), digestmod=hashlib.sha256).digest()).decode()
        url = url + ("&" if "?" in url else "?") + urlencode({"timestamp": ts, "sign": sign})
    payload = {"msgtype": "markdown", "markdown": {"title": "股神计划", "text": md}}
    r = requests.post(url, json=payload, timeout=TIMEOUT)
    ok = r.status_code == 200 and r.json().get("errcode") == 0
    return ok, f"HTTP {r.status_code} {r.text[:200]}"


def push_wecom_webhook(cfg: dict, md: str) -> tuple[bool, str]:
    """企业微信群机器人"""
    url = expand_env(cfg.get("url"))
    if not url:
        return False, "missing url"
    payload = {"msgtype": "markdown", "markdown": {"content": md}}
    r = requests.post(url, json=payload, timeout=TIMEOUT)
    ok = r.status_code == 200 and r.json().get("errcode") == 0
    return ok, f"HTTP {r.status_code} {r.text[:200]}"


def push_telegram_bot(cfg: dict, md: str) -> tuple[bool, str]:
    token = expand_env(cfg.get("token"))
    chat_id = expand_env(cfg.get("chat_id"))
    if not token or not chat_id:
        return False, "missing token/chat_id"
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    # Telegram 限制 4096 字符
    if len(md) > 4000:
        md = md[:4000] + "\n…（截断）"
    payload = {"chat_id": chat_id, "text": md, "parse_mode": "Markdown", "disable_web_page_preview": True}
    r = requests.post(url, json=payload, timeout=TIMEOUT)
    ok = r.status_code == 200 and r.json().get("ok") is True
    return ok, f"HTTP {r.status_code} {r.text[:200]}"


def push_generic_webhook(cfg: dict, md: str) -> tuple[bool, str]:
    """通用 JSON POST，body = {text, markdown, title, ts}"""
    url = expand_env(cfg.get("url"))
    if not url:
        return False, "missing url"
    headers = {k: expand_env(v) for k, v in (cfg.get("headers") or {}).items()}
    headers.setdefault("Content-Type", "application/json")
    payload = {
        "text": md,
        "markdown": md,
        "title": "股神计划",
        "ts": int(time.time()),
    }
    r = requests.post(url, json=payload, headers=headers, timeout=TIMEOUT)
    return 200 <= r.status_code < 300, f"HTTP {r.status_code} {r.text[:200]}"


ADAPTERS = {
    "feishu_webhook": push_feishu_webhook,
    "slack_webhook": push_slack_webhook,
    "discord_webhook": push_discord_webhook,
    "dingtalk_webhook": push_dingtalk_webhook,
    "wecom_webhook": push_wecom_webhook,
    "telegram_bot": push_telegram_bot,
    "generic_webhook": push_generic_webhook,
}


# ───────────────────────── main ─────────────────────────

def main():
    ap = argparse.ArgumentParser(description="多 channel 通用推送")
    ap.add_argument("source", help="markdown 文件路径，或 '-' 表示从 stdin 读")
    ap.add_argument("--dry-run", action="store_true", help="干跑：只打印不真发")
    ap.add_argument("--only", help="只推送指定 channel name（多个用逗号分隔）")
    args = ap.parse_args()

    # 读消息
    if args.source == "-":
        md = sys.stdin.read()
    else:
        md = Path(args.source).expanduser().read_text(encoding="utf-8")

    # 截断（按 config）
    cfg_root = load_config()
    max_chars = ((cfg_root.get("reports") or {}).get("channel_msg_max_chars")) or 1800
    if len(md) > max_chars:
        md = md[:max_chars] + f"\n\n…（已截断至 {max_chars} 字，完整内容见本地报告）"

    channels = cfg_root.get("channels") or []
    if not channels:
        log("⚠ config.yaml 里没有配置任何 channel，跳过推送")
        return

    only_set = set((args.only or "").split(",")) if args.only else None

    pushed, failed, skipped = 0, 0, 0
    for ch in channels:
        name = ch.get("name") or "?"
        ch_type = ch.get("type")
        enabled = ch.get("enabled", False)

        if only_set and name not in only_set:
            skipped += 1
            continue
        if not enabled and not only_set:
            skipped += 1
            continue

        adapter = ADAPTERS.get(ch_type)
        if not adapter:
            log(f"✗ [{name}] 未知 channel type: {ch_type}")
            failed += 1
            continue

        if args.dry_run:
            log(f"[dry-run] would push to [{name}]({ch_type})")
            pushed += 1
            continue

        try:
            ok, msg = adapter(ch, md)
            if ok:
                log(f"✓ [{name}]({ch_type}) → {msg[:80]}")
                pushed += 1
            else:
                log(f"✗ [{name}]({ch_type}) → {msg[:200]}")
                failed += 1
        except Exception as e:
            log(f"✗ [{name}]({ch_type}) exception: {e}")
            failed += 1

    log(f"完成：推送 {pushed} · 失败 {failed} · 跳过 {skipped}")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
