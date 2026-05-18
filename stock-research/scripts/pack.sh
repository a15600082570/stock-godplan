#!/usr/bin/env bash
# 打包「股神计划」全部产物，便于迁移到其他电脑
# 用法：
#   ./pack.sh                       # 默认打到 ~/Desktop，包含历史报告
#   ./pack.sh ~/Downloads           # 指定输出目录
#   ./pack.sh ~/Desktop --slim      # 不包含历史报告（最小包，几 MB）

set -euo pipefail
OUT_DIR="${1:-$HOME/Desktop}"
SLIM="${2:-}"
TS=$(date +%Y%m%d-%H%M)
ARCHIVE="$OUT_DIR/stock-god-plan-$TS.tar.gz"

# 排除项：
#   - data/                  本地行情/财务缓存（新机器自动重建）
#   - knowledge-base/index/  向量库（新机器重建更靠谱）
#   - .venv/                 Python 虚拟环境
#   - __pycache__            字节码
EXCLUDES=(
  --exclude='stock-research/data'
  --exclude='stock-research/knowledge-base/index'
  --exclude='stock-research/.venv'
  --exclude='__pycache__'
  --exclude='*.pyc'
)

if [[ "$SLIM" == "--slim" ]]; then
  EXCLUDES+=(--exclude='stock-research/reports')
fi

mkdir -p "$OUT_DIR"

# 「股神计划」全部 skill 列表（保持和 sync_skills.sh 一致）
SKILLS=(
  stock-godplan
  stock-fundamental
  stock-news-monitor
  stock-watchlist
  stock-risk-alert
  stock-rag
  stock-daily-brief
)

# 收集要打包的路径
PACK_PATHS=("stock-research")
for s in "${SKILLS[@]}"; do
  [[ -d "$HOME/.agents/skills/$s" ]] && PACK_PATHS+=(".agents/skills/$s")
done

# 写一份 INSTALL.md 进 stock-research/，解压后用户能直接看到
cat > "$HOME/stock-research/INSTALL.md" <<'EOF'
# 「股神计划」新机器安装指南

## 1. 解压
- Mac / Linux：`cd ~ && tar -xzf stock-god-plan-*.tar.gz`
- Windows：用 7-Zip 解压到 `%USERPROFILE%`（或 WSL 用 tar）

## 2. 装 Python 依赖
```bash
cd ~/stock-research
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 3. 同步 skills 到 OpenClaw（解决 symlink 安全限制）
```bash
bash ~/stock-research/scripts/sync_skills.sh
```
- 这会把 `~/.agents/skills/stock-*` 复制到 `~/.openclaw/skills/stock-*`
- 之后 OpenClaw 启动时会自动加载这些 skill

## 4. （可选）装 claw-summarize-pro（用于知识库摘要）
```bash
openclaw skills install claw-summarize-pro
```

## 5. 在 OpenClaw 里检查是否生效
- 启动 OpenClaw 客户端
- 在飞书里对机器人说："股神计划"
- 应该能识别到 7 个子 skill

## 6. 配置自选股 / 飞书推送
- 编辑 `~/stock-research/watchlist.yaml`
- 编辑 `~/stock-research/config.yaml`（如果用了 webhook 推送，需要填 webhook url）

## 7. 配置自动化（可选）
- Mac/Linux：参考 `scripts/scheduler/crontab.example`，`crontab -e` 加进去
- Windows：管理员 PowerShell 跑 `scripts/scheduler/install_windows_tasks.ps1`

## 8. 验证
```bash
cd ~/stock-research
.venv/bin/python scripts/build_brief.py post_market
cat reports/$(date +%Y-%m-%d)/brief-context-post_market.md
```
能看到自选股的真实价格、公告就 OK。
EOF

cd "$HOME"
tar -czf "$ARCHIVE" "${EXCLUDES[@]}" "${PACK_PATHS[@]}"

SIZE=$(du -h "$ARCHIVE" | awk '{print $1}')

echo ""
echo "✅ 打包完成：$ARCHIVE"
echo "   大小：$SIZE"
echo "   包含：${#PACK_PATHS[@]} 个路径（stock-research + ${#SKILLS[@]} 个 skill）"
echo ""
echo "📦 迁移步骤："
echo "  1) 把 $ARCHIVE 拷到新电脑"
echo "  2) 在新电脑跑：cd ~ && tar -xzf stock-god-plan-*.tar.gz"
echo "  3) 看 ~/stock-research/INSTALL.md，按步骤跑"
