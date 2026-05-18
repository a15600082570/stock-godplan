"""
RAG 资料导入：PDF / 网页 / Markdown 笔记 → Chroma 向量库

用法：
  python rag_ingest.py pdf  ~/Downloads/腾讯研报.pdf  --ticker 00700.HK --source 海通证券
  python rag_ingest.py url  https://xueqiu.com/xxx    --ticker 600519.SH
  python rag_ingest.py md   ~/notes/茅台-渠道笔记.md  --ticker 600519.SH
  python rag_ingest.py dir  ~/Downloads/research/     --ticker auto

  python rag_ingest.py search "腾讯视频号 eCPM" --ticker 00700.HK --top 5
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

from _common import KB, die, emit, load_config, today_str


MANIFEST = KB / "index" / "manifest.json"


def load_manifest() -> list[dict]:
    if not MANIFEST.exists():
        return []
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def save_manifest(items: list[dict]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    bak = MANIFEST.with_suffix(".bak.json")
    if MANIFEST.exists():
        bak.write_text(MANIFEST.read_text(encoding="utf-8"), encoding="utf-8")
    MANIFEST.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    text = text.replace("\r\n", "\n").strip()
    if not text:
        return []
    out, i = [], 0
    while i < len(text):
        out.append(text[i : i + size])
        i += size - overlap
    return out


def parse_pdf(p: Path) -> str:
    try:
        import pdfplumber
        chunks = []
        with pdfplumber.open(p) as pdf:
            for page in pdf.pages:
                t = page.extract_text() or ""
                chunks.append(t)
        return "\n\n".join(chunks)
    except ImportError:
        die("缺少依赖：pip install pdfplumber")


def parse_url(url: str) -> tuple[str, str]:
    try:
        import trafilatura
    except ImportError:
        die("缺少依赖：pip install trafilatura")
    downloaded = trafilatura.fetch_url(url)
    if not downloaded:
        die(f"网页拉取失败：{url}")
    text = trafilatura.extract(downloaded, include_comments=False, include_tables=True) or ""
    meta = trafilatura.extract_metadata(downloaded)
    title = (meta.title if meta else None) or url
    return title, text


def get_chroma():
    try:
        import chromadb
    except ImportError:
        die("缺少依赖：pip install chromadb sentence-transformers")
    client = chromadb.PersistentClient(path=str(KB / "index" / "chroma"))
    return client.get_or_create_collection(
        name="stock_research",
        metadata={"hnsw:space": "cosine"},
    )


def get_embedder():
    cfg = load_config().get("rag", {})
    model = cfg.get("embedding_model", "bge-small-zh-v1.5")
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        die("缺少依赖：pip install sentence-transformers")
    name = "BAAI/bge-small-zh-v1.5" if model.startswith("bge") else model
    return SentenceTransformer(name)


def ingest_one(*, path: str | None, url: str | None, kind: str,
               ticker: str | None, source: str | None) -> dict:
    cfg = load_config().get("rag", {})
    size = int(cfg.get("chunk_size", 800))
    overlap = int(cfg.get("chunk_overlap", 100))

    if kind == "pdf":
        p = Path(path).expanduser().resolve()
        text = parse_pdf(p)
        title = p.stem
        store_path = str(p)
    elif kind == "md":
        p = Path(path).expanduser().resolve()
        text = p.read_text(encoding="utf-8")
        title = p.stem
        store_path = str(p)
    elif kind == "url":
        title, text = parse_url(url)
        store_path = url
        date = today_str()
        slug = hashlib.md5(url.encode()).hexdigest()[:10]
        web_dir = KB / "web" / date
        web_dir.mkdir(parents=True, exist_ok=True)
        (web_dir / f"{slug}.md").write_text(f"# {title}\n\nSource: {url}\n\n{text}", encoding="utf-8")
    else:
        die(f"不支持的类型：{kind}")

    chunks = chunk_text(text, size, overlap)
    if not chunks:
        return {"path": store_path, "chunks": 0, "skipped": True}

    embedder = get_embedder()
    coll = get_chroma()
    vectors = embedder.encode(chunks, normalize_embeddings=True).tolist()

    doc_id = str(uuid.uuid4())
    ids = [f"{doc_id}::{i}" for i in range(len(chunks))]
    metas = [{
        "doc_id": doc_id,
        "ticker": ticker or "",
        "source": source or "",
        "title": title,
        "path": store_path,
        "kind": kind,
        "chunk_idx": i,
    } for i in range(len(chunks))]

    coll.add(ids=ids, documents=chunks, embeddings=vectors, metadatas=metas)

    manifest = load_manifest()
    manifest.append({
        "id": doc_id,
        "path": store_path,
        "ticker": ticker,
        "source": source,
        "title": title,
        "kind": kind,
        "ingested_at": datetime.now().isoformat(timespec="seconds"),
        "chunks": len(chunks),
    })
    save_manifest(manifest)

    return {"id": doc_id, "title": title, "chunks": len(chunks), "path": store_path}


def cmd_pdf(args):
    emit(ingest_one(path=args.target, url=None, kind="pdf",
                    ticker=args.ticker, source=args.source))


def cmd_md(args):
    emit(ingest_one(path=args.target, url=None, kind="md",
                    ticker=args.ticker, source=args.source))


def cmd_url(args):
    emit(ingest_one(path=None, url=args.target, kind="url",
                    ticker=args.ticker, source=args.source))


def cmd_dir(args):
    base = Path(args.target).expanduser().resolve()
    out = []
    for p in base.rglob("*"):
        if p.suffix.lower() == ".pdf":
            out.append(ingest_one(path=str(p), url=None, kind="pdf",
                                  ticker=None if args.ticker == "auto" else args.ticker,
                                  source=args.source))
        elif p.suffix.lower() in (".md", ".markdown"):
            out.append(ingest_one(path=str(p), url=None, kind="md",
                                  ticker=None if args.ticker == "auto" else args.ticker,
                                  source=args.source))
    emit({"ingested": len(out), "items": out})


def cmd_search(args):
    coll = get_chroma()
    embedder = get_embedder()
    cfg = load_config().get("rag", {})
    qv = embedder.encode([args.query], normalize_embeddings=True).tolist()
    where = {"ticker": args.ticker} if args.ticker else None
    res = coll.query(query_embeddings=qv, n_results=args.top, where=where)
    items = []
    for i, doc in enumerate(res.get("documents", [[]])[0]):
        items.append({
            "rank": i + 1,
            "score": 1 - res["distances"][0][i] if res.get("distances") else None,
            "snippet": doc[:300],
            "meta": res["metadatas"][0][i],
        })
    emit({"query": args.query, "results": items})


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    for kind in ("pdf", "md", "url"):
        sp = sub.add_parser(kind)
        sp.add_argument("target")
        sp.add_argument("--ticker", default=None)
        sp.add_argument("--source", default=None)
        sp.set_defaults(func={"pdf": cmd_pdf, "md": cmd_md, "url": cmd_url}[kind])

    sp = sub.add_parser("dir")
    sp.add_argument("target")
    sp.add_argument("--ticker", default="auto")
    sp.add_argument("--source", default=None)
    sp.set_defaults(func=cmd_dir)

    sp = sub.add_parser("search")
    sp.add_argument("query")
    sp.add_argument("--ticker", default=None)
    sp.add_argument("--top", type=int, default=5)
    sp.set_defaults(func=cmd_search)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
