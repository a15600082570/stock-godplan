---
name: stock-rag
description: 「股神计划」研究资料 RAG 检索与智能导入模块（A股/港股）。当用户说"股神计划 + 研报/资料/知识库"，上传财报/研报/PDF文件，或单独提及研报、PDF、知识库、本地资料、上传文件、附件、总结这份文档、入库、导入、之前看过的、根据资料回答、引用某份报告、网页存档、行业白皮书等场景时触发；也用于在分析时主动检索本地知识库的相关上下文。
---

# 股神计划 · 研究资料检索与智能导入（Stock RAG）

依赖外部 Skill：[`claw-summarize-pro`](https://clawhub.ai/williamwang-wh/claw-summarize-pro)（提供 `summarize` CLI），用于长文档摘要。安装：`openclaw skills install claw-summarize-pro`。

## 1. 知识库结构

```
~/stock-research/knowledge-base/
├── pdfs/              # 券商研报、白皮书、年报 PDF
│   └── {ticker}/...   # 按公司归档；行业研报放 industry/{行业名}
├── web/               # 网页存档（Markdown + 原始 HTML）
│   └── {date}/{slug}.md
├── notes/             # 自己写的研究笔记
│   └── {ticker}/{YYYY-MM-DD}-{slug}.md
├── summaries/         # ← claw-summarize-pro 生成的结构化摘要（自动写入）
│   └── {ticker}/{YYYY-MM-DD}-{title}.md
└── index/
    ├── chroma/        # 向量库（chromadb 持久化）
    └── manifest.json  # 文档元数据索引
```

## 2. 元数据规范（manifest.json 中每条文档）

```json
{
  "id": "uuid",
  "path": "pdfs/00700.HK/2026Q1-tencent-haitong.pdf",
  "ticker": "00700.HK",      // 多标的用数组；行业则用 industry 字段
  "industry": null,
  "doc_type": "research|announcement|annual_report|note|web",
  "source": "海通证券 / 巨潮 / 雪球 / 我自己",
  "published_at": "2026-04-30",
  "ingested_at": "2026-05-01",
  "title": "腾讯 2026Q1 业绩点评",
  "tags": ["游戏", "广告", "AI"],
  "language": "zh"
}
```

## 3. 导入工具

### 3.1 智能导入（**首选 — 上传财报/研报/长文档时用**）

链路：**用户给一个文件/URL → `summarize` CLI 总结 → 摘要 + 原文同时入 Chroma**

```bash
# 财报 PDF（最常用）
python ~/stock-research/scripts/smart_ingest.py ~/Downloads/腾讯Q1研报.pdf \
  --ticker 00700.HK --source 海通证券

# 网页（雪球文章 / 巨潮公告 HTML）
python ~/stock-research/scripts/smart_ingest.py https://xueqiu.com/xxx --ticker 600519.SH

# 想先看摘要再决定要不要入库
python ~/stock-research/scripts/smart_ingest.py xxx.pdf --ticker 00700.HK --dry-run

# 不让 CLI 总结、自己写好摘要直接入库
python ~/stock-research/scripts/smart_ingest.py \
  --raw-summary "本季营收..." --title "腾讯Q1速读" --ticker 00700.HK
```

输出（JSON）字段：
- `summary_path` — 摘要 Markdown 落地路径
- `ingested.summary` / `ingested.raw` — 摘要 / 原文 各自的 Chroma 入库情况

**何时用智能导入 vs 普通导入**：
- 文档 > 5 页、内容密集（研报、年报、长访谈） → **smart_ingest**
- 已经是浓缩短笔记 / 短公告 / 微博体长度 → 普通 `rag_ingest`

### 3.2 普通导入（短文档、笔记）

| 来源 | 命令 |
|---|---|
| PDF | `python ~/stock-research/scripts/rag_ingest.py pdf <文件或目录> --ticker 00700.HK` |
| 网页 URL | `python ~/stock-research/scripts/rag_ingest.py url <url> --ticker 600519.SH` |
| 本地 Markdown 笔记 | `python ~/stock-research/scripts/rag_ingest.py md <文件> --ticker 600519.SH` |
| 批量目录 | `python ~/stock-research/scripts/rag_ingest.py dir <目录> --ticker auto` |

### 3.3 通用流程
1. 解析（PDF 用 `pypdf` + `pdfplumber`，网页用 `trafilatura`）
2. 智能导入：先调 `summarize` 生成结构化摘要，写入 `summaries/{ticker}/`
3. 切块（按标题层级，回退到 800 字符 / overlap 100）
4. 向量化（默认 `bge-small-zh-v1.5`，可在 config.yaml 配 OpenAI embedding）
5. 写入 Chroma + 更新 manifest，每条 chunk 带 `doc_kind: summary | raw`

## 3.4 检索时优先看摘要（multi-vector 思想）

- 先用 query 在 `doc_kind=summary` 上检索，命中后顺藤摸瓜回到对应 `doc_id` 的 `raw` chunk
- 这样长研报中的"无关碎片"不会污染主答案；摘要起到"目录索引"的作用

```python
# 伪代码
hits_summary = rag_search(query, filters={"doc_kind": "summary", "ticker": "00700.HK"})
related_raws = rag_search(query, filters={"doc_id": hits_summary[0].meta.doc_id, "doc_kind": "raw"})
```

## 4. 检索流程（被 fundamental / news / brief 主动调用）

```python
# 伪代码
results = rag_search(
    query="腾讯视频号广告 2026 第一季度",
    filters={"ticker": "00700.HK", "published_at>=": "2026-01-01"},
    top_k=8,
    mmr=True,
)
```

强制规则：
- **先按 ticker / industry / 时间过滤**，再做语义检索 — 避免跨公司污染
- 引用必须**带源文件路径 + 页码 / 段落**
- 检索结果置信度低（top1 score < 阈值）时，明确告诉用户"知识库无相关资料"，不要硬编

## 5. 输出格式（带引用）

```markdown
## 检索到的相关资料

> 共匹配 N 段，置信度 >= 0.78

### [1] 海通证券《腾讯 2026Q1 业绩点评》— p.3
> "视频号广告 eCPM 同比提升约 30%，但 GMV 增速放缓至 25%..."
路径：knowledge-base/pdfs/00700.HK/2026Q1-tencent-haitong.pdf

### [2] 我的笔记 2026-04-15
> "管理层在电话会强调..."
路径：knowledge-base/notes/00700.HK/2026-04-15-q1-call-notes.md
```

后续基于资料的分析必须明确**[#编号]** 引用对应来源段落。

## 6. 与其他 skill 的协作

- `stock-fundamental` 写报告前先调 RAG 找相关研报观点对比
- `stock-news-monitor` 看到重大事件时调 RAG 找历史相似事件
- `stock-watchlist` 季度复盘时调 RAG 找最新研报
- `stock-daily-brief` 推送前可注入 RAG 找到的当日相关研报摘要

## 7. 维护
- 每次导入后自动备份 manifest.json 到 `index/manifest.bak.json`
- 提供 `rag_ingest.py prune --before YYYY-MM-DD` 清理过旧资料
- 不导入需登录 / 付费内容；公开 PDF 才导入

## 7.5 用户上传文件的标准应答流程

1. 识别文件类型（PDF / URL / MD）和标的（从文件名 / 用户描述提取 ticker）
2. **先告诉用户即将做什么**（"我会先用 summarize 总结，然后把摘要 + 原文都入到 RAG"）
3. 跑 `smart_ingest.py`，把 stdout JSON 解析
4. **把摘要内容呈现给用户**（直接展示 `summary_path` 文件内容，不要省略）
5. 询问用户："是否要基于这份资料立即跑 `stock-fundamental` 出一份基本面分析？"
6. 如果用户上传时未指明 ticker，问清楚再入库（避免脏数据）

环境检查脚本会失败的常见原因：
- `summarize` 未安装 → 提示用户 `openclaw skills install claw-summarize-pro`
- 没有模型 API Key → 提示设置 `GEMINI_API_KEY` 等环境变量

## 8. 边界
- 引用来源不可隐去
- 不复述大段原文（每段 ≤ 80 字），避免版权问题
- 用户私人笔记不外推 / 不上传
