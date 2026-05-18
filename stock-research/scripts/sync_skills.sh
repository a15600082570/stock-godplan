#!/usr/bin/env bash
# 把 ~/.agents/skills/ 下的 skill 实体同步到 ~/.openclaw/skills/
# 原因：OpenClaw 出于安全考虑会跳过所有软链接 skill，
#       必须是真实目录才会加载。
#
# 用法：./sync_skills.sh                 # 同步所有 stock-* + 已存在过软链的 skill
#       ./sync_skills.sh stock-rag       # 只同步指定 skill
#
# 建议在每次修改 SKILL.md 后跑一次。run_brief.sh 也会在开头静默同步一次。

set -euo pipefail

SRC="$HOME/.agents/skills"
DST="$HOME/.openclaw/skills"
mkdir -p "$DST"

# 要同步的 skill 列表
if [ $# -gt 0 ]; then
  TARGETS=("$@")
else
  TARGETS=(
    # 股神计划（主入口已改名为 stock-godplan 避免与 ClawHub 上 Yahoo 版冲突）
    stock-godplan stock-fundamental stock-news-monitor
    stock-watchlist stock-risk-alert stock-rag stock-daily-brief
    # 已被你之前装过的（被软链跳过的）— 也一并同步回来
    browser-automation clawhub clawhub-skill-vetting popai-powerpoint-pptx
  )
fi

count=0
for name in "${TARGETS[@]}"; do
  src_dir="$SRC/$name"
  dst_path="$DST/$name"
  if [ ! -d "$src_dir" ]; then
    continue
  fi
  # 如果目标是软链或目录，先清掉
  if [ -L "$dst_path" ] || [ -e "$dst_path" ]; then
    rm -rf "$dst_path"
  fi
  # rsync 实体复制（去掉软链接属性，复制为真实目录）
  rsync -aL --delete "$src_dir/" "$dst_path/" 2>/dev/null || cp -RL "$src_dir" "$dst_path"
  count=$((count + 1))
done

echo "✅ 同步完成：$count 个 skill 实体已部署到 $DST"
echo ""
echo "验证已加载的 skill 目录："
for d in "$DST"/stock-*; do
  [ -d "$d" ] && echo "  - $(basename "$d")"
done
