---
name: stock-godplan
description: 「股神计划」A股与港股研究主入口（路由器）+ 自动安装器。当用户说"股神计划"、"股神"、"股神计划测试"、"我的自选股"，或说"安装股神计划"、"配置股神计划环境"、"装一下股神计划"，或提到A股/港股代码（6位数字、5位数字带HK后缀、SH/SZ前缀）、公司中文/英文名、财报、公告、研报、新闻、自选股、盘前盘后、风险提示、估值、行业分析、港股通、北向资金等任一关键词时触发。首次使用前用户若没装 ~/stock-research 项目，先按 §0.1 自安装；之后理解意图并路由到对应子skill（stock-fundamental / stock-news-monitor / stock-watchlist / stock-risk-alert / stock-rag / stock-daily-brief）。
metadata:
  {
    "openclaw":
      {
        "homepage": "https://github.com/a15600082570/stock-godplan",
        "install":
          [
            {
              "id": "stock-godplan-env",
              "kind": "shell",
              "label": "Install stock-godplan environment (clone repo + Python deps + 6 sub-skills)",
              "command": "curl -fsSL https://raw.githubusercontent.com/a15600082570/stock-godplan/main/install.sh | bash",
              "platforms": ["darwin", "linux"]
            },
            {
              "id": "stock-godplan-env-win",
              "kind": "shell",
              "label": "Install stock-godplan environment (Windows)",
              "command": "powershell -NoProfile -ExecutionPolicy Bypass -Command \"iwr -useb https://raw.githubusercontent.com/a15600082570/stock-godplan/main/install.ps1 | iex\"",
              "platforms": ["win32"]
            }
          ]
      }
  }
---

# 股神计划（Stock Analysis Hub）

> 项目代号：**股神计划**
> 在 OpenClaw / Cursor 里只要说"股神计划 + 想做的事"就能进入本工作流。

这是 A 股与港股研究工作流的**主入口与路由器**。优先在此判断用户意图，再决定执行哪个子 skill 或直接处理。

## 0. 「股神计划」常用唤起方式

| 你这样说 | 实际触发 | 备注 |
|---|---|---|
| **"安装股神计划" / "装一下股神计划环境"** | §0.1 自安装流程 | 首次部署用，跑 install.sh 拉项目代码 + 装依赖 |
| **"股神计划 测试一下" / "试试链路"** | `stock-daily-brief` 测试模式 | **不跑数据脚本**，直接回 100 字内的测试消息 |
| "股神计划盘后总结" / "股神计划日报" | `stock-daily-brief`（post_market） | |
| "股神计划盘前简报" | `stock-daily-brief`（pre_market） | |
| "股神计划 看一下 600519" | `stock-fundamental` + 当日新闻 | |
| "股神计划 把 09988.HK 加入自选" | `stock-watchlist` | |
| "股神计划 风险扫一遍" | `stock-risk-alert` | |
| "股神计划 周报 推送" | `stock-daily-brief`（weekly + 多 channel 推送） | |
| "股神计划 根据资料分析XX" | `stock-rag` | |
| 直接说股票代码 / 财经术语 | 走下方意图路由表 | |

## 0.1 首次安装 / 环境部署（"安装股神计划"触发）

如果用户说"安装股神计划"、"配置股神计划环境"、"装一下股神计划"，或者**你在执行业务时发现 `~/stock-research/` 目录不存在 / 缺关键脚本（如 `build_brief.py`）**，先跑自安装流程：

```bash
# 检测系统
case "$(uname -s)" in
  Darwin|Linux)
    curl -fsSL https://raw.githubusercontent.com/a15600082570/stock-godplan/main/install.sh | bash
    ;;
  MINGW*|MSYS*|CYGWIN*)
    powershell -NoProfile -ExecutionPolicy Bypass -Command "iwr -useb https://raw.githubusercontent.com/a15600082570/stock-godplan/main/install.ps1 | iex"
    ;;
  *)
    echo "未知系统，请手动从 https://github.com/a15600082570/stock-godplan 安装"
    ;;
esac
```

**安装流程会自动完成**：
1. 从 GitHub clone 最新代码到临时目录
2. 把 `stock-research/` 部署到 `~/stock-research/`
3. 把 6 个子 skill 部署到 `~/.agents/skills/` 并同步到 `~/.openclaw/skills/`
4. 建 Python venv + 装 `requirements.txt`

**装完后告诉用户**：
- 项目位置：`~/stock-research/`
- 编辑自选股：`~/stock-research/watchlist.yaml`
- 配置可选推送 channel：`~/stock-research/config.yaml`
- **重启 OpenClaw 客户端** → 飞书等 channel 重新登录
- 然后可以说"股神计划 盘后总结"测试

## 0.5 触发上下文：你在哪里被唤起？

- **在任一 channel 会话里被用户直接唤起**（飞书/WhatsApp/Slack/Discord/Telegram 等） → 你的回复**自动送回原 channel**，不要再调外部工具/webhook 发送
- **被 `run_brief.sh`（cron）唤起** → prompt 里会带"数据上下文"和明确指令；按 cron 模式执行
- **在 OpenClaw TUI / Cursor 里测试** → 跑完脚本写文件即可，不主动推送

不确定时，**问清楚**比"乱推一通"好。

## 1. 意图路由表

| 用户意图关键词 | 路由到 |
|---|---|
| 财报、年报、季报、业绩、ROE、毛利率、估值、PE、PB、PEG | `stock-fundamental` |
| 新闻、公告、消息、突发、解读、影响 | `stock-news-monitor` |
| 自选股、跟踪、持仓、组合、watchlist | `stock-watchlist` |
| 风险、异动、停牌、商誉、质押、退市、ST、爆雷 | `stock-risk-alert` |
| 研报、PDF、知识库、检索、之前看过的、根据资料 | `stock-rag` |
| **上传文件、附件、把这份PDF入库、总结这份研报、智能导入** | `stock-rag` 走 `smart_ingest.py`（依赖 `claw-summarize-pro`） |
| 日报、盘前简报、盘后总结、每天、定时、推送 | `stock-daily-brief` |
| 含糊问询（"看看XX"、"分析XX"） | 默认综合：先用 `stock-fundamental` + `stock-news-monitor`，必要时叠加 `stock-rag` |

## 1.5 与外部 Skill 的依赖

- `claw-summarize-pro`（ClawHub）：长文档总结。安装 `openclaw skills install claw-summarize-pro`，并设置模型 API Key（`GEMINI_API_KEY` / `OPENAI_API_KEY` 等）。
  - 被 `stock-rag` 的 `smart_ingest.py` 调用
  - 当用户上传财报/研报/网页时强烈推荐

## 2. 工作目录约定（所有子 skill 共用）

```
~/stock-research/
├── config.yaml             # 全局配置（market 时段、token、可选的 channels 推送列表等）
├── watchlist.yaml          # 自选股清单（A股 / 港股）
├── data/                   # 数据缓存（行情、财报、新闻）
├── knowledge-base/         # RAG 资料（PDF、网页、笔记）
├── reports/YYYY-MM-DD/     # 当日生成的报告
└── scripts/                # Python 数据脚本（AKShare 等）
```

如目录或文件不存在，**先创建再继续**，不要直接报错。

## 3. 市场常识（务必遵守）

### A 股
- 交易时段：09:30–11:30 / 13:00–15:00（北京时间）
- T+1 结算；涨跌幅 ±10%（主板）/ ±20%（创业板、科创板）/ ±5%（ST）
- 代码规则：`6` 开头沪市主板、`688` 科创板、`0/3` 开头深市、`30` 创业板
- 财报披露窗口：年报 4 月底、半年报 8 月底、一/三季报 4 月底 / 10 月底
- 资金面看：北向资金、两融余额

### 港股
- 交易时段：09:30–12:00 / 13:00–16:00（港交所时间，与北京时间一致）
- T+0 / T+2 交收；无涨跌幅限制
- 代码规则：5 位数字补零，如 `00700`（腾讯）；带 `.HK` 后缀
- 财报：通常财年结束后 4 个月内（多为 3 月年报、8 月中报）
- 资金面看：南向资金、港股通持股、做空数据（HKEX 每日披露）

### 跨市场
- AH 溢价：同一公司 A 股 / H 股的价差，溢价 > 130% 通常意味 H 股相对低估
- 汇率：HKD / CNY 影响南向投资者的实际收益
- 关注美股 ADR 表现对应港股的预期映射（如阿里、京东、网易）

## 4. 数据源优先级

| 类型 | 首选 | 备选 |
|---|---|---|
| 行情/财务 | `akshare`（免 token） | `tushare`（需 token，A 股更全） |
| A 股公告原文 | 巨潮资讯网 cninfo.com.cn | 东方财富 F10 |
| 港股公告原文 | 披露易 hkexnews.hk | AAStocks |
| 财经新闻 | 东方财富、财联社、新浪财经 | 雪球、彭博中文 |
| 研报 | 用户本地 PDF（走 `stock-rag`） | 慧博、东财研报中心 |

**所有数据都要标注获取时间**：`数据截至 YYYY-MM-DD HH:MM`。

## 5. 通用工作流

不论被路由到哪个子 skill，都遵循：

1. **解析标的**：把"腾讯/0700/00700.HK"统一成规范代码（A 股 `600519.SH`、港股 `00700.HK`）
2. **查目录**：先去 `~/stock-research/data/` 找缓存，过期再调 API
3. **拉数据**：调用 `~/stock-research/scripts/` 下的 Python 脚本（见各子 skill）
4. **结构化分析**：按各子 skill 的模板输出 Markdown
5. **写盘**：报告写入 `~/stock-research/reports/YYYY-MM-DD/{ticker}-{type}.md`
6. **可选推送**：若是定时任务（cron）触发，由 `push_to_channels.py` 按 `config.yaml` 的 channels 列表推送（飞书 / Slack / WhatsApp / 自定义 webhook 任一组合）；对话场景**不要**主动推送，OpenClaw 会自动 reply 到原 channel

## 6. 输出通用结构

任何分析输出至少包含以下 5 块：

```markdown
# {标的名称}（{规范代码}）— {分析类型}
> 数据截至：YYYY-MM-DD HH:MM | 来源：xxx

## 核心结论
（一句话，结论先行）

## 关键数据
（表格优先）

## 详细分析
（分点）

## 风险提示
（必填，不能省）

## 个人备注
本内容供用户个人研究和决策辅助使用。预测涉及不确定性，仅作参考。
```

## 7. 全局边界（**只为个人使用**，已放开预测/判断限制）

### ✅ 鼓励做的
- ✅ **明确给出操作判断**（强买入/买入/持有/减仓/卖出/观望，6 档）
- ✅ **明确给出投资周期**（短线 1-5 日 / 中线 1-3 月 / 长线 6 月+）
- ✅ **预测涨跌幅区间 + 置信度**（如 "未来 5 日 +3%~+8%，置信度 60%"）
- ✅ **必须用 § 8 的「📊 操作建议块」模板输出**，强制结构化，避免模糊话术
- ✅ **始终列出"判断依据"和"主要风险点"**，让用户能反推你的逻辑
- ✅ **数据缺失时降低置信度或写"暂不判断"**，不要硬给

### ❌ 仍然禁止
- ❌ **不编造数据**：API 失败就明确说"数据获取失败"，不要瞎填
- ❌ **不抓取需登录或付费的内容**
- ❌ **不存储账户、持仓金额、密码等敏感信息**到任何文件
- ❌ **不给"必涨/必跌"等确定性话术**——必须带置信度
- ❌ **不喊单**——不主动鼓动加杠杆、ALL IN、追涨杀跌

## 8. 「📊 操作建议块」统一模板（所有 skill 输出操作意见时必须用此格式）

```markdown
**📊 操作建议**
- 判断：{强买入 🟢🟢 / 买入 🟢 / 持有 🟡 / 减仓 🟠 / 卖出 🔴 / 观望 ⚪}
- 周期：{短线 1-5 日 / 中线 1-3 月 / 长线 6 月+}
- 涨跌预测：未来 {N} 日预计 {+X%~+Y%} / {-X%~-Y%}（置信度 {高 / 中 / 低，或 0-100%}）
- 依据：
  - {数据点 1，如"放量涨停 + 龙虎榜机构净买入"}
  - {数据点 2，如"近 30 日 +20%，趋势向上"}
- 风险点：
  - {风险 1，如"PE-TTM 为负，业绩亏损"}
  - {风险 2，如"次新涨幅累计较大，回调风险"}
```

**置信度参考标准**：
| 置信度 | 适用情况 |
|---|---|
| 高 (>70%) | 多项明确数据点支撑 + 趋势/基本面共振 |
| 中 (40-70%) | 部分数据支撑，存在反向因素 |
| 低 (<40%) | 数据不全 / 信号矛盾 / 短期波动大 |
| 暂不判断 | 数据获取失败或样本不足，必须诚实写出 |

## 8. 何时需要询问用户

- 标的有歧义时（如"小米"，要不要含 `01810.HK` 和子公司）
- 时间窗口未指定时（季度 / 年度 / 近 N 日）
- 是否要主动推送（cron 之外）未指定时
