#!/usr/bin/env bash
# 「股神计划」一键安装（Mac / Linux）
#
# 用法（默认从你 GitHub clone 最新代码）：
#   curl -fsSL https://raw.githubusercontent.com/<你的GitHub用户名>/stock-godplan/main/install.sh | bash
#
# 离线 / 本地模式（已经 clone 过仓库时）：
#   cd 到 repo 根目录，跑：bash install.sh --local
#
# 可选环境变量：
#   STOCK_REPO_URL  覆盖默认 git clone URL（默认 https://github.com/<占位>/stock-godplan.git）
#   STOCK_BRANCH    指定分支（默认 main）
#   STOCK_HOME      项目目标目录（默认 ~/stock-research）
#   STOCK_SKIP_VENV 跳过 venv + pip（如果你已有现成 Python 环境）

set -euo pipefail

# 颜色
G="\033[32m"; Y="\033[33m"; R="\033[31m"; B="\033[34m"; N="\033[0m"
say() { printf "${B}[install]${N} %s\n" "$1"; }
ok() { printf "${G}[ok]${N} %s\n" "$1"; }
warn() { printf "${Y}[warn]${N} %s\n" "$1"; }
die() { printf "${R}[err]${N} %s\n" "$1"; exit 1; }

REPO_URL="${STOCK_REPO_URL:-https://github.com/a15600082570/stock-godplan.git}"
BRANCH="${STOCK_BRANCH:-main}"
HOME_DIR="${STOCK_HOME:-$HOME/stock-research}"
MODE="${1:-remote}"

# ─── 1. 前置检查 ─────────────────────────────────────────────────────
say "前置检查..."
command -v git >/dev/null 2>&1 || die "缺 git，请先装"
command -v python3 >/dev/null 2>&1 || die "缺 python3，请先装 Python ≥ 3.10"
PY_VER=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
ok "Python $PY_VER 已就绪"

# ─── 2. 拉代码 ─────────────────────────────────────────────────────
TMP_REPO=""
if [ "$MODE" = "--local" ]; then
  REPO_ROOT="$(pwd)"
  [ -d "$REPO_ROOT/stock-research" ] || die "当前目录不是仓库根（找不到 stock-research/）"
  ok "本地模式，使用 $REPO_ROOT"
else
  TMP_REPO="$(mktemp -d -t stock-godplan-XXXXXX)"
  say "git clone $REPO_URL → $TMP_REPO"
  git clone --depth=1 --branch "$BRANCH" "$REPO_URL" "$TMP_REPO" || die "git clone 失败，检查 STOCK_REPO_URL"
  REPO_ROOT="$TMP_REPO"
fi

# ─── 3. 部署 stock-research/ ───────────────────────────────────────
say "部署 stock-research/ → $HOME_DIR"
mkdir -p "$HOME_DIR"
# 不覆盖用户已有的 watchlist.yaml / config.yaml
rsync -a --exclude='.venv' --exclude='data' --exclude='reports' \
  --exclude='__pycache__' --exclude='*.pyc' --exclude='knowledge-base/index' \
  "$REPO_ROOT/stock-research/" "$HOME_DIR/"
ok "项目文件已部署"

# ─── 4. 部署 7 个 skill 到 ~/.agents/skills/ ────────────────────────
SKILL_SRC="$REPO_ROOT/skills"
SKILL_DST="$HOME/.agents/skills"
mkdir -p "$SKILL_DST"
say "部署 7 个 skill 到 $SKILL_DST"
for s in stock-godplan stock-fundamental stock-news-monitor stock-watchlist stock-risk-alert stock-rag stock-daily-brief; do
  if [ -d "$SKILL_SRC/$s" ]; then
    rm -rf "$SKILL_DST/$s"
    rsync -a "$SKILL_SRC/$s/" "$SKILL_DST/$s/"
    printf "  ✓ %s\n" "$s"
  fi
done

# 同步到 ~/.openclaw/skills/（OpenClaw 实际加载位置）
if [ -x "$HOME_DIR/scripts/sync_skills.sh" ]; then
  say "同步到 ~/.openclaw/skills/"
  bash "$HOME_DIR/scripts/sync_skills.sh" >/dev/null 2>&1 || true
fi

# ─── 5. 装 Python 依赖 ─────────────────────────────────────────────
if [ "${STOCK_SKIP_VENV:-}" != "1" ]; then
  say "建 venv + 装 Python 依赖（3-5 分钟）"
  cd "$HOME_DIR"
  if [ ! -d ".venv" ]; then
    python3 -m venv .venv
  fi
  ./.venv/bin/python -m pip install --upgrade pip --quiet
  ./.venv/bin/python -m pip install -r requirements.txt
  ok "Python 依赖装完"
else
  warn "STOCK_SKIP_VENV=1, 跳过 venv 安装"
fi

# ─── 6. 清理临时 clone ──────────────────────────────────────────────
if [ -n "$TMP_REPO" ]; then
  rm -rf "$TMP_REPO"
fi

# ─── 7. 完成 ────────────────────────────────────────────────────────
echo ""
ok "==== 安装完成 ===="
echo ""
echo "📂 项目位置：$HOME_DIR"
echo "🎯 skills：7 个已部署到 ~/.agents/skills/ + 同步到 ~/.openclaw/skills/"
echo ""
echo "下一步："
echo "  1) 编辑自选股：$EDITOR $HOME_DIR/watchlist.yaml"
echo "  2) （可选）配置推送 channel：$EDITOR $HOME_DIR/config.yaml"
echo "  3) （可选）装 claw-summarize-pro：openclaw skills install claw-summarize-pro"
echo "  4) 重启 OpenClaw 客户端 → 飞书重新登录"
echo "  5) 飞书对机器人说：股神计划，盘后总结"
echo ""
echo "验证（本地跑一次拉数据）："
echo "  $HOME_DIR/.venv/bin/python $HOME_DIR/scripts/build_brief.py post_market"
