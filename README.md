# 🦞 股神计划（Stock God Plan）

OpenClaw 上的 **A 股 + 港股**多 skill 研究系统：自选股监控、新闻公告、风险预警、自动化日报、操作建议、多 channel 推送。

> 📺 你在飞书 / Slack / WhatsApp / Discord / Telegram 任一 channel 跟 OpenClaw 对话即可使用，无需手动编辑代码。

---

## 🎯 一键安装（推荐）

### Mac / Linux

```bash
curl -fsSL https://raw.githubusercontent.com/a15600082570/stock-godplan/main/install.sh | bash
```

### Windows（PowerShell）

```powershell
iwr -useb https://raw.githubusercontent.com/a15600082570/stock-godplan/main/install.ps1 | iex
```

> 把 `a15600082570` 改成你 fork 后的 GitHub 用户名。

安装完成后：
1. **重启 OpenClaw 客户端**
2. 在 OpenClaw 客户端里**重新登录飞书**（或其他 channel）
3. 在飞书对机器人说：「**股神计划，盘后总结**」

---

## 🦞 让龙虾自动装（更炫）

如果你已装 [`clawhub`](https://clawhub.com)：

```bash
openclaw skills install stock-godplan
```

然后在 OpenClaw 对话里说：

> **"安装股神计划环境"**

龙虾会自己跑上面的 install.sh，全程不需要你输任何命令。

---

## 📦 系统组成

```
┌──────────────────────────────────────────────────────────────┐
│  ~/.agents/skills/  （7 个 Skill，主入口 stock-godplan 路由） │
│   ├── stock-godplan        主入口 / 路由 / 全局规则           │
│   ├── stock-fundamental    财报与基本面                       │
│   ├── stock-news-monitor   新闻 + 公告解读                    │
│   ├── stock-watchlist      自选股长期跟踪                     │
│   ├── stock-risk-alert     风险与异动                         │
│   ├── stock-rag            研报 / 笔记 RAG 检索               │
│   └── stock-daily-brief    自动化日报 → 多 channel 推送       │
└──────────────────────────────────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────┐
│  ~/stock-research/  （本地 Python 项目）                       │
│   ├── config.yaml          全局配置（含可选 channels 列表）    │
│   ├── watchlist.yaml       自选股清单                          │
│   ├── data/                行情/财报/新闻缓存                  │
│   ├── reports/             日报输出                            │
│   ├── knowledge-base/      RAG 知识库（PDF / 网页 / 笔记）     │
│   └── scripts/             数据脚本 + cron + 多 channel 推送   │
└──────────────────────────────────────────────────────────────┘
```

---

## 💬 使用示例（在任一 channel 对 OpenClaw 说）

| 你说 | 触发哪个 skill |
|---|---|
| "股神计划 看一下茅台今天表现" | 综合调用 |
| "股神计划 跑一下盘后总结" | `stock-daily-brief` |
| "股神计划 把腾讯加入自选" | `stock-watchlist` |
| "股神计划 风险扫一遍" | `stock-risk-alert` |
| "股神计划 根据研报分析腾讯视频号" | `stock-rag` |
| "安装股神计划环境" | 跑 install.sh 自动布置 |

---

## ⚙️ 配置自选股

```bash
$EDITOR ~/stock-research/watchlist.yaml
```

格式：

```yaml
watchlist:
  - code: "002272.SZ"     # A 股
    name: "川润股份"
    group: core
    thesis: "（待补充投资逻辑）"
    watch_points:
      - 主营业务订单情况
      - 行业景气度
      - 财务质量

  - code: "00700.HK"      # 港股
    name: "腾讯控股"
    group: core
    thesis: "数字内容生态 + AI 应用"
    watch_points:
      - 游戏收入
      - 微信视频号商业化
      - 海外业务
```

---

## 📡 多 channel 推送（可选，cron 用）

「股神计划」**对话场景下完全 channel-agnostic** —— 你在哪个 channel 触发，回复就回到那个 channel。

如果想配置 **cron 定时任务自动推送到指定 channel**，编辑 `~/stock-research/config.yaml`：

```yaml
channels:
  - name: my-feishu-group
    type: feishu_webhook
    enabled: true
    url: "${FEISHU_WEBHOOK_URL}"
    secret: "${FEISHU_WEBHOOK_SECRET}"

  - name: my-slack
    type: slack_webhook
    enabled: true
    url: "${SLACK_WEBHOOK_URL}"
```

支持的 channel 类型：

| type | 说明 |
|---|---|
| `feishu_webhook` | 飞书自定义机器人 |
| `slack_webhook` | Slack incoming webhook |
| `discord_webhook` | Discord webhook |
| `dingtalk_webhook` | 钉钉自定义机器人 |
| `wecom_webhook` | 企业微信群机器人 |
| `telegram_bot` | Telegram Bot API |
| `generic_webhook` | 任意 JSON POST 接收方 |

测试：
```bash
~/stock-research/.venv/bin/python ~/stock-research/scripts/push_to_channels.py \
  ~/stock-research/reports/$(date +%Y-%m-%d)/brief-context-post_market.md --dry-run
```

设置 cron（Mac/Linux）：
```bash
crontab -e
# 加一行：A 股每天 15:30 收盘后跑
30 15 * * 1-5 /bin/bash $HOME/stock-research/scripts/run_brief.sh post_market >> $HOME/stock-research/data/logs/cron.log 2>&1
```

Windows 任务计划：
```powershell
# 管理员 PowerShell
~\stock-research\scripts\scheduler\install_windows_tasks.ps1
```

---

## 🔧 前置依赖

| 必需 | 检查命令 |
|---|---|
| Git | `git --version` |
| Python ≥ 3.10 | `python3 --version` |
| OpenClaw 客户端 | `openclaw --version` |

可选：
- `claw-summarize-pro` skill（用于 RAG 文档自动摘要）：`openclaw skills install claw-summarize-pro`

---

## 🎨 输出示例

成功配置后，飞书消息长这样（杂志栏目风）：

```
# 📊 股神计划 · 盘后总结

**2026-05-18** · 数据截至 14:49

> 💡 核心观点
> 今日 A 股震荡整理，川润股份放量涨停。但量比 60+ 异常 + PE 为负，
> 建议短线减仓观望。

---

#### 📈 大盘速览
A 股：上证 4122.35 ⬇-0.32% · 深成 15486.84 ⬇-0.48% ...
港股：恒指 89449.22 ⬇-1.45% · 恒科 5410.67 ⬇-2.24%

---

#### 🎯 川润股份 · 002272.SZ

> 🟢⬆ +9.98%（涨停）· 5日 +4.99% · 30日 +20.53%
> 现价 20.61 元 · PE-TTM -359.38 · PB 6.85 · 市值 99.9 亿

🔔 异动信号
> 🟡 放量上涨 —— 成交量放大 61.39 倍

📑 公告（5 条）
- [2026-04-25] [关于召开2025年度业绩说明会的公告](http://www.cninfo.com.cn/...)
- [2026-04-25] [关于2026年度向特定对象发行A股股票之房地产业务专项自查报告](http://...)
- ...

📊 操作建议
> 🟠 减仓 · 周期：短线 1-5 日
>
> 涨跌预测：未来 5 日 -8%~+3%（置信度 中）
>
> 依据：
> - 量比 61.39 倍异常放大，明显投机资金参与
> - 近 30 日累计 +20.53%，处于次新高位
> - PE-TTM -359.38，业绩亏损无基本面支撑
>
> 风险点：
> - 业绩亏损，缺乏基本面支撑
> - 涨幅累计较大，回调风险高
> - 量能透支，次日易高开低走

---

#### ⚠ 风险预警（1）
> 🟡 川润股份 — 放量异动 · 成交量放大 61.39 倍

> ⚠ 个人研究记录，预测涉及不确定性，仅供参考。
```

---

## 🛣️ Roadmap / 已知限制

- 港股新闻覆盖度弱（AKShare 限制）
- 北向 / 南向资金流暂依赖东财，偶尔抖动
- RAG 向量库默认本地 ChromaDB（也可切 OpenAI Embedding）
- LLM 上下文窗口需 ≥ 16k token（推荐 DeepSeek / Kimi / GPT-4o-mini）

---

## 📄 License

MIT。仅作研究与个人辅助使用，预测涉及不确定性，**不构成投资建议**。
