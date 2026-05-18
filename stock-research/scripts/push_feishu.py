"""
飞书自定义机器人 webhook 推送（备用方案）。
正常流程是 Agent 通过 OpenClaw 已连的飞书 MCP 推送；
本脚本只在 MCP 不可用 / 调度场景手动调用时使用。

用法：
  python push_feishu.py --title "盘后简报" --md-file ~/stock-research/reports/2026-05-14/post-market.md
  python push_feishu.py --text "🚨 风险预警 ..."
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import sys
import time
from pathlib import Path

import requests

from _common import die, load_config


def _sign(secret: str, ts: int) -> str:
    s = f"{ts}\n{secret}"
    h = hmac.new(secret.encode("utf-8"), digestmod=hashlib.sha256)
    h.update(s.encode("utf-8"))
    return base64.b64encode(h.digest()).decode("utf-8")


def post(url: str, payload: dict, secret: str = "") -> dict:
    if secret:
        ts = int(time.time())
        payload = {**payload, "timestamp": ts, "sign": _sign(secret, ts)}
    r = requests.post(url, json=payload, timeout=15)
    r.raise_for_status()
    return r.json()


def build_md_card(title: str, md_text: str) -> dict:
    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": "blue",
            },
            "elements": [
                {"tag": "markdown", "content": md_text},
            ],
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", default="股票研究简报")
    ap.add_argument("--text", default=None)
    ap.add_argument("--md-file", default=None)
    args = ap.parse_args()

    cfg = load_config().get("feishu", {})
    url = cfg.get("webhook_url") or ""
    secret = cfg.get("webhook_secret") or ""
    if not url:
        die("config.yaml feishu.webhook_url 未配置；建议优先用 OpenClaw 飞书 MCP 推送。")

    if args.md_file:
        text = Path(args.md_file).expanduser().read_text(encoding="utf-8")
    elif args.text:
        text = args.text
    else:
        text = sys.stdin.read()

    payload = build_md_card(args.title, text)
    res = post(url, payload, secret)
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
