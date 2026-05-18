# 股神计划（Stock Research Workflow）

OpenClaw / Cursor Agent 上的多 Skill + RAG + 自动化 A 股 / 港股研究系统。
**唤起方式**：在 OpenClaw 里直接说「股神计划 + 你想做的事」，例如：

- "股神计划 看一下茅台今天表现"
- "股神计划 跑一下盘后总结"
- "股神计划 把腾讯加入自选"
- "股神计划 风险扫一遍"

> 💬 **channel 无关**：你在哪个 channel（飞书 / WhatsApp / Slack / Discord / Telegram 等）和 OpenClaw 对话，回复就回到那个 channel。本工程不绑定任何 channel。

## 1. 总览

```
┌─────────────────────────────────────────────────────────────┐
│  ~/.agents/skills/  (7 个 Skill，由主入口 stock-analysis 路由) │
│   ├── stock-analysis        ← 主入口 / 路由 / 全局规则        │
│   ├── stock-fundamental     ← 财报与基本面                    │
│   ├── stock-news-monitor    ← 新闻 + 公告解读                │
│   ├── stock-watchlist       ← 自选股长期跟踪                 │
│   ├── stock-risk-alert      ← 风险与异动                     │
│   ├── stock-rag             ← 研报 / 笔记 RAG 检索            │
│   └── stock-daily-brief     ← 自动化日报 → 多 channel 推送   │
└─────────────────────────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│  ~/stock-research/  (本地数据 + 脚本 + 报告 + 知识库)          │
│   ├── config.yaml         全局配置                            │
│   ├── watchlist.yaml      自选股清单                          │
│   ├── data/               行情/财报/新闻 缓存                  │
│   ├── knowledge-base/     PDF / 网页 / 笔记 + Chroma 向量库   │
│   ├── reports/YYYY-MM-DD/ 每日报告                            │
│   └── scripts/            Python 数据脚本 + 跨平台调度入口     │
└─────────────────────────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│  自动化触发：cron (mac/linux) / Task Scheduler (windows)      │
│  推送：对话场景由 OpenClaw 自动 reply；cron 场景由 push_to_channels.py 按 config 推 │
└─────────────────────────────────────────────────────────────┘
```

## 2. 安装

### 2.1 Python 依赖

```bash
# 推荐用 venv，避免污染系统
cd ~/stock-research
python3 -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

第一次跑 RAG 时会自动下载 `bge-small-zh-v1.5`（约 100MB），耐心等。

### 2.2 验证

```bash
cd ~/stock-research/scripts
python fetch_quote.py 600519.SH
python fetch_quote.py 00700.HK --history 30
python scan_watchlist.py
```

每条命令应该输出 JSON。第一次会拉网络，后续走缓存。

## 3. 日常使用（在 Cursor / OpenClaw 里）

带上「股神计划」前缀触发最稳，也可以直接说关键词，主入口 `stock-analysis` 都会自动路由：

| 你说的 | 路由到 |
|---|---|
| "股神计划 看看茅台 2025 年报" | `stock-fundamental` |
| "股神计划 腾讯今天有什么消息" | `stock-news-monitor` |
| "股神计划 把 09988.HK 加入自选" | `stock-watchlist` |
| "股神计划 扫一下自选股风险" | `stock-risk-alert` |
| "股神计划 根据研报分析腾讯视频号" | `stock-rag` |
| "股神计划 跑一下盘后总结" | `stock-daily-brief` |

## 4. RAG 知识库

### 4.1 智能导入（推荐 — 长财报/研报必用）

链路：**文件/URL → `summarize` 总结 → 摘要 + 原文同时入 Chroma**

依赖：[`claw-summarize-pro`](https://clawhub.ai/williamwang-wh/claw-summarize-pro)（ClawHub 上的官方摘要 skill，三项审计 Pass）。

```bash
# 一次性安装（你的 OpenClaw 已经支持 skills install）
openclaw skills install claw-summarize-pro
export GEMINI_API_KEY="..."        # 任选一个供应商：GEMINI / OPENAI / ANTHROPIC / XAI

# 财报 PDF
python scripts/smart_ingest.py ~/Downloads/腾讯Q1研报.pdf --ticker 00700.HK --source 海通证券

# 网页
python scripts/smart_ingest.py https://xueqiu.com/xxxxx --ticker 600519.SH --source 雪球

# 先看摘要，不入库
python scripts/smart_ingest.py xxx.pdf --ticker 00700.HK --dry-run
```

或在 Cursor / OpenClaw 里直接拖个 PDF 进来说"**股神计划 把这份入库**"，会自动走 smart_ingest。

### 4.2 普通导入（短文档、笔记）

```bash
python scripts/rag_ingest.py md ~/notes/茅台-渠道笔记.md --ticker 600519.SH
python scripts/rag_ingest.py dir ~/Downloads/research/ --ticker auto
```

### 4.3 检索

```bash
python scripts/rag_ingest.py search "腾讯视频号 eCPM" --ticker 00700.HK --top 5
```

或者直接在 Cursor 里说："根据我之前导入的资料，分析一下腾讯视频号商业化进度。"

## 5. 自动化（按时间触发）

工作流：**调度器 → `run_brief.sh/ps1` → `build_brief.py` 拉数据 → `push_to_channels.py` 按 `config.yaml` 的 `channels:` 列表推送（飞书/Slack/Discord/钉钉/企微/Telegram/任意 webhook）**

### 5.1 macOS / Linux（cron）

```bash
crontab -e
# 把 ~/stock-research/scripts/scheduler/crontab.example 的内容粘贴进去
crontab -l   # 验证
```

默认时间表：
- 工作日 08:30 — 盘前简报
- 工作日 15:30 — A 股盘后总结
- 工作日 16:30 — 港股盘后追加
- 周一 08:00 — 风险周扫
- 周日 10:00 — 周报

### 5.2 Windows（Task Scheduler）

```powershell
# 以管理员身份打开 PowerShell
cd $env:USERPROFILE\stock-research\scripts\scheduler
Set-ExecutionPolicy -Scope Process Bypass
.\install_windows_tasks.ps1
```

会自动注册 5 个 `StockResearch_*` 任务。打开「任务计划程序」可以管理。

### 5.3 多 channel 推送（cron 场景）

`push_to_channels.py` 支持以下 channel 类型（任意组合，全部可选）：

| type | 说明 | 必填字段 |
|---|---|---|
| `feishu_webhook` | 飞书自定义机器人 | `url`（+ 可选 `secret`） |
| `slack_webhook` | Slack incoming webhook | `url` |
| `discord_webhook` | Discord webhook | `url` |
| `dingtalk_webhook` | 钉钉自定义机器人 | `url`（+ 可选 `secret`） |
| `wecom_webhook` | 企业微信群机器人 | `url` |
| `telegram_bot` | Telegram Bot API | `token`, `chat_id` |
| `generic_webhook` | 任意 JSON POST 接收方 | `url`（+ 可选 `headers`） |

**配置示例**（`config.yaml`）：
```yaml
channels:
  - name: my-feishu-group
    type: feishu_webhook
    enabled: true
    url: "${FEISHU_WEBHOOK_URL}"     # 推荐用环境变量，别硬编码进 git
    secret: "${FEISHU_WEBHOOK_SECRET}"
  - name: my-slack
    type: slack_webhook
    enabled: true
    url: "${SLACK_WEBHOOK_URL}"
```

**安全**：所有 `url`/`token` 支持 `${ENV_NAME}` 环境变量插值，避免泄露。

**测试**：
```bash
# 干跑：不真发，看哪些 channel 会被调用
python scripts/push_to_channels.py reports/2026-05-18/brief-context-post_market.md --dry-run

# 只推某一个
python scripts/push_to_channels.py xxx.md --only my-feishu-group
```

### 5.4 对话场景（不需要配置 channel）

如果你只在 OpenClaw 客户端里手动触发（不用 cron），**完全不需要配 channel** —— OpenClaw 会自动 reply 到原 channel：

两种方式，**自动选择**：

在飞书 / WhatsApp / Slack / Discord 任一 channel 里对机器人说"股神计划 跑一下盘后总结"，它会直接 reply 到当前对话。

如果某次想发到额外的 channel（哪怕你当前在飞书对话），可以让 Agent 调用 `push_to_channels.py --only <name>`。
   命令行手动测：
   ```bash
   # 旧的飞书专用脚本仍保留作向后兼容（推荐新代码用 push_to_channels.py）
   echo "测试消息" | python scripts/push_feishu.py --title "测试"
   ```

## 6. 自选股管理

直接编辑 `watchlist.yaml`，格式见文件内示例。或者在 Cursor 里说「把 XX 加入观察池」，`stock-watchlist` skill 会改写文件。

## 7. 目录写入规则

- 报告路径：`reports/YYYY-MM-DD/{ticker}-{type}.md`
- 数据缓存：`data/{prices|financials|news|announcements}/`
- 知识库：`knowledge-base/{pdfs|web|notes}/`
- 日志：`data/logs/brief-YYYYMMDD.log`

## 8. 常见问题

**Q：AKShare 拉港股数据偶尔失败？**
A：东财源会限流。脚本已经有缓存，重跑一次通常 OK；可在 `config.yaml` 调长 `cache_ttl_hours.prices`。

**Q：港股新闻数据少？**
A：AKShare 免费源对港股新闻覆盖一般，建议把港股研报 PDF 导入 RAG 弥补。

**Q：可以加 Tushare 吗？**
A：可以。`config.yaml` 里填 `tushare_token`，`fetch_financials.py` 后续可以加 Tushare 分支（暂未实现，留作扩展点）。

**Q：怎么不让推送消息打扰太频繁？**
A：`stock-risk-alert` 默认只在 🔴 高风险时推；日报合并成 1 条卡片；同一信号 24h 内去重（见 `stock-daily-brief` SKILL）。

**Q：我只想用 WhatsApp / Slack，不想用飞书？**
A：在 `config.yaml` 里把 `feishu_webhook` 那段 `enabled: false`，把你要的 channel `enabled: true` 即可。skill 完全 channel-agnostic，不需要改任何代码。

## 9. 红线 / 合规

- 不输出具体买卖建议
- 报告必带「数据时间 + 来源 + 免责声明」
- 不抓取需登录 / 付费内容
- 不存账户、持仓金额到本地

---

修改建议或新增能力，直接改对应 `~/.agents/skills/<name>/SKILL.md`。
