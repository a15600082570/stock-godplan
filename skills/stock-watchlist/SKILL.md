---
name: stock-watchlist
description: 「股神计划」自选股长期跟踪模块（A股/港股）。当用户说"股神计划 + 自选/跟踪/组合"，或单独提及自选股、关注股、跟踪、watchlist、组合、持仓观察、加入/移除股票、长期看XX、把XX加入跟踪等场景时触发。
---

# 股神计划 · 自选股长期跟踪（Stock Watchlist）

## 1. 数据存储

**单一数据源** = `~/stock-research/watchlist.yaml`

格式示例：

```yaml
version: 1
updated_at: 2026-05-14
groups:
  core:
    description: "核心持仓（深度研究）"
    items:
      - ticker: 600519.SH
        name: 贵州茅台
        added: 2025-01-10
        thesis: "高端白酒龙头，品牌护城河，关注消费复苏与渠道库存"
        watch_points:
          - 直营占比变化
          - 经销商发货价
          - i 茅台日活
        review_cycle: quarterly  # quarterly / monthly / weekly
      - ticker: 00700.HK
        name: 腾讯控股
        added: 2024-08-01
        thesis: "游戏 + 广告 + 视频号商业化 + AI Capex"
        watch_points:
          - 游戏流水（DnF Mobile / 元梦）
          - 视频号广告 eCPM
          - 回购节奏
        review_cycle: quarterly
  observe:
    description: "观察池（待入核心）"
    items: []
  industry:
    description: "行业代表（不一定持有，但跟踪行业脉搏）"
    items: []
```

不存在则**创建空模板**再让用户填。

## 2. 核心操作

### 2.1 加入自选

用户说"把 XX 加入自选 / 跟踪"时：

1. 解析标的归一为规范代码
2. 询问归到哪个 `group`（默认 `observe`）
3. 询问 `thesis`（一句话投资逻辑）和 `watch_points`（3 条以内）
4. 写回 `watchlist.yaml`，更新 `updated_at`

### 2.2 移除自选

要求用户确认，并把移除的条目追加到 `~/stock-research/data/watchlist-archive.yaml`，不要直接丢弃。

### 2.3 全量扫描（日报/周报使用）

```bash
python ~/stock-research/scripts/scan_watchlist.py
```

输出每只股票的：
- 当日涨跌幅 / 近 5 日 / 近 30 日
- 是否触发预设警报（见 `stock-risk-alert`）
- 最近一条新闻 / 公告标题
- 距离下一次财报披露天数

### 2.4 周期复盘

按 `review_cycle` 提醒到期复盘：
- `weekly`：每周日跑
- `monthly`：每月最后一个交易日
- `quarterly`：财报披露后 7 天内

复盘内容：
1. 这段时间股价表现 vs 大盘 / 行业
2. `watch_points` 变化情况
3. 新催化剂 / 新风险
4. 投资逻辑是否仍成立 — 不成立则建议**移到 observe 或剔除**

## 3. 输出模板（扫描日报）

```markdown
# 自选股扫描 — {date}
> 共 N 只 | 数据截至 HH:MM

## 涨跌速览
| 代码 | 名称 | 现价 | 当日% | 5日% | 30日% | 较自己买入% |
|---|---|---|---|---|---|---|

## 异常提示
- 🔴 {ticker} 触发：单日跌 > 5%
- 🟡 {ticker} 触发：成交量 > 5 日均量 2 倍
- 🟢 {ticker} 触发：突破 60 日新高

## 财报临近（30 天内）
- {ticker} 预计 YYYY-MM-DD 披露 {Q3 季报}

## 投资逻辑跟踪
### {核心持仓的 thesis 是否仍成立}
- {watch_points 简评}

## 风险提示
- xxx

## 📊 操作建议（每只必填，用 stock-godplan §8 模板）
| 代码 | 名称 | 判断 | 周期 | 涨跌预测 | 置信度 |
|---|---|---|---|---|---|
| 002272.SZ | 川润股份 | 持有 🟡 | 短线 | +0%~+5% | 中 |
| ... | ... | ... | ... | ... | ... |

详细依据和风险点见每只股票的「操作建议」展开段。

## 个人备注
预测涉及不确定性，仅供个人研究参考。
```

## 4. 跨平台路径处理

- Mac/Linux：`~/stock-research/`
- Windows：`%USERPROFILE%\stock-research\`
- 在脚本里统一用 `pathlib.Path.home() / "stock-research"`

## 5. 推送给 channel 时

只推送"异常提示 + 财报临近"两块，避免信息过载。channel 由调用方（OpenClaw 对话上下文 或 cron 的 `push_to_channels.py`）决定，本 skill 不关心目标 channel 是飞书 / Slack / WhatsApp 等。
