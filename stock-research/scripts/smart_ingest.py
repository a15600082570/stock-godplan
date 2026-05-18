"""
智能导入：长文档 → summarize CLI 总结 → 同时入 RAG（原文 + 总结两份）

依赖：
  1) ClawHub 的 claw-summarize-pro：openclaw skills install claw-summarize-pro
  2) 模型 API Key：export GEMINI_API_KEY=... (或 OPENAI_API_KEY 等)

用法：
  python smart_ingest.py ~/Downloads/腾讯Q1研报.pdf --ticker 00700.HK --source 海通证券
  python smart_ingest.py https://xueqiu.com/xxx --ticker 600519.SH
  python smart_ingest.py ~/notes/调研.md --ticker 600519.SH --length long

  # 只总结不入库（先看摘要再决定）：
  python smart_ingest.py xxx.pdf --ticker 00700.HK --dry-run

  # 已有摘要文本，只入库（跳过 summarize）：
  python smart_ingest.py --raw-summary "摘要文本..." --title "腾讯Q1点评" --ticker 00700.HK
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from _common import KB, REPORTS, die, emit, load_config, today_str
from rag_ingest import ingest_one, get_chroma, get_embedder


SUMMARY_DIR = KB / "summaries"


def has_summarize_cli() -> bool:
    return shutil.which("summarize") is not None


def run_summarize(target: str, *, length: str = "long", model: str | None = None,
                  extract_only: bool = False) -> dict:
    """调用 claw-summarize-pro 的 summarize CLI，返回 JSON。"""
    if not has_summarize_cli():
        die("未找到 summarize CLI。请先：openclaw skills install claw-summarize-pro")

    cmd = ["summarize", target, "--json", "--length", length]
    if model:
        cmd += ["--model", model]
    if extract_only:
        cmd += ["--extract-only"]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        die(f"summarize 超时（>5min）：{target}")

    if proc.returncode != 0:
        die(f"summarize 失败：{proc.stderr.strip() or proc.stdout.strip()}")

    out = (proc.stdout or "").strip()
    if not out:
        die("summarize 输出为空")

    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return {"summary": out, "title": None, "meta": {}}


def write_summary_md(*, ticker: str | None, title: str, source: str | None,
                     orig_path: str, summary_text: str) -> Path:
    safe_ticker = (ticker or "_misc").replace("/", "_")
    folder = SUMMARY_DIR / safe_ticker
    folder.mkdir(parents=True, exist_ok=True)
    date = today_str()
    safe_title = "".join(c for c in title if c.isalnum() or c in " -_")[:60].strip() or "summary"
    p = folder / f"{date}-{safe_title}.md"

    header = (
        f"# {title}\n\n"
        f"- 标的：{ticker or '-'}\n"
        f"- 来源：{source or '-'}\n"
        f"- 原始文档：{orig_path}\n"
        f"- 摘要生成时间：{datetime.now().isoformat(timespec='seconds')}\n"
        f"- 总结工具：claw-summarize-pro\n\n---\n\n"
    )
    p.write_text(header + summary_text, encoding="utf-8")
    return p


def ingest_pair(*, target: str, kind: str, ticker: str | None, source: str | None,
                length: str, model: str | None, dry_run: bool) -> dict:
    """同时入两份：原文（细粒度 chunk）+ 总结（粗粒度索引）。"""
    sm = run_summarize(target, length=length, model=model)
    summary_text = sm.get("summary") or sm.get("text") or ""
    title = sm.get("title") or Path(target).stem if kind != "url" else (sm.get("title") or target)

    if not summary_text:
        die("摘要内容为空，未入库")

    summary_md = write_summary_md(
        ticker=ticker, title=title, source=source,
        orig_path=target, summary_text=summary_text,
    )

    if dry_run:
        return {"dry_run": True, "summary_path": str(summary_md), "preview": summary_text[:500]}

    ingested_summary = ingest_one(
        path=str(summary_md), url=None, kind="md",
        ticker=ticker, source=(source or "summarize"),
    )
    ingested_summary["doc_kind"] = "summary"

    ingested_raw = ingest_one(
        path=target if kind != "url" else None,
        url=target if kind == "url" else None,
        kind=kind, ticker=ticker, source=source,
    )
    ingested_raw["doc_kind"] = "raw"

    return {
        "ticker": ticker,
        "title": title,
        "summary_path": str(summary_md),
        "ingested": {"summary": ingested_summary, "raw": ingested_raw},
    }


def detect_kind(target: str) -> str:
    if target.startswith(("http://", "https://")):
        return "url"
    p = Path(target).expanduser()
    suf = p.suffix.lower()
    if suf == ".pdf":
        return "pdf"
    if suf in (".md", ".markdown", ".txt"):
        return "md"
    die(f"暂不支持的文件类型：{suf}（支持 pdf/md/txt/url）")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target", nargs="?", help="文件路径或 URL")
    ap.add_argument("--ticker", default=None)
    ap.add_argument("--source", default=None)
    ap.add_argument("--length", default="long",
                    help="short|medium|long|xl|xxl|<chars>")
    ap.add_argument("--model", default=None,
                    help="如 google/gemini-3-flash-preview / openai/gpt-4o-mini")
    ap.add_argument("--dry-run", action="store_true", help="只生成摘要，不入库")
    ap.add_argument("--raw-summary", default=None,
                    help="跳过 summarize，直接把这段文本作为摘要入库")
    ap.add_argument("--title", default=None, help="配合 --raw-summary")
    args = ap.parse_args()

    if args.raw_summary:
        title = args.title or "manual-summary"
        p = write_summary_md(
            ticker=args.ticker, title=title, source=args.source or "manual",
            orig_path="(manual)", summary_text=args.raw_summary,
        )
        if args.dry_run:
            emit({"dry_run": True, "summary_path": str(p)})
            return
        res = ingest_one(path=str(p), url=None, kind="md",
                         ticker=args.ticker, source=args.source or "manual")
        res["doc_kind"] = "summary"
        emit(res)
        return

    if not args.target:
        die("缺少 target（文件路径或 URL）；或用 --raw-summary 直接传摘要文本")

    kind = detect_kind(args.target)
    res = ingest_pair(
        target=args.target, kind=kind,
        ticker=args.ticker, source=args.source,
        length=args.length, model=args.model,
        dry_run=args.dry_run,
    )
    emit(res)


if __name__ == "__main__":
    main()
