#!/usr/bin/env bash
# 「股神计划」cron 调度入口（channel-agnostic）
#
# 流程：
#   ① sync_skills.sh         同步 skill 实体到 ~/.openclaw/skills/
#   ② build_brief.py {mode}  拉真数据，生成 reports/{date}/brief-context-{mode}.md
#   ③ push_to_channels.py    按 config.yaml 的 channels: 列表推送（飞书/Slack/Discord/钉钉/企微/Telegram/任意 webhook）
#
# 不再写死任何 channel。要改推送目标，只改 ~/stock-research/config.yaml。
#
# 用法：
#   ./run_brief.sh                 # 默认 post_market
#   ./run_brief.sh pre_market
#   ./run_brief.sh post_market --only my-feishu-group   # 临时只推某个 channel
#   ./run_brief.sh post_market --dry-run                # 干跑

set -euo pipefail

MODE="${1:-post_market}"
shift || true
EXTRA_PUSH_ARGS="$*"

ROOT="$HOME/stock-research"
LOG_DIR="$ROOT/data/logs"
mkdir -p "$LOG_DIR"
LOG="$LOG_DIR/brief-$(date +%Y%m%d).log"

DATE=$(date +%Y-%m-%d)
REPORTS_DIR="$ROOT/reports/$DATE"
mkdir -p "$REPORTS_DIR"
CTX_MD="$REPORTS_DIR/brief-context-${MODE}.md"

echo "[$(date '+%F %T')] mode=$MODE start" >> "$LOG"

# ── ⓪ 同步 skill 实体到 ~/.openclaw/skills/（OpenClaw 不加载软链） ──
if [ -x "$ROOT/scripts/sync_skills.sh" ]; then
  "$ROOT/scripts/sync_skills.sh" >/dev/null 2>&1 || true
fi

# Python 解释器：优先 venv
if [ -x "$ROOT/.venv/bin/python" ]; then
  PY="$ROOT/.venv/bin/python"
else
  PY="$(command -v python3 || command -v python)"
fi

# ── ① 跑数据编排器 ──
echo "[$(date '+%F %T')] step1: build_brief.py" >> "$LOG"
if ! "$PY" "$ROOT/scripts/build_brief.py" "$MODE" >> "$LOG" 2>&1; then
  echo "[$(date '+%F %T')] ❌ build_brief failed, abort" >> "$LOG"
  exit 1
fi
if [ ! -f "$CTX_MD" ]; then
  echo "[$(date '+%F %T')] ❌ context md not generated: $CTX_MD" >> "$LOG"
  exit 1
fi
echo "[$(date '+%F %T')] ✅ context: $CTX_MD ($(wc -l < "$CTX_MD") lines)" >> "$LOG"

# ── ② 推送到所有 enabled channel ──
echo "[$(date '+%F %T')] step2: push_to_channels" >> "$LOG"
if "$PY" "$ROOT/scripts/push_to_channels.py" "$CTX_MD" $EXTRA_PUSH_ARGS >> "$LOG" 2>&1; then
  echo "[$(date '+%F %T')] ✅ push done" >> "$LOG"
else
  echo "[$(date '+%F %T')] ⚠ push 有失败（详情看上方日志）" >> "$LOG"
fi

echo "[$(date '+%F %T')] mode=$MODE end" >> "$LOG"
