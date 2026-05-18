# 「股神计划」Windows 一键安装脚本
# 用法：右键 → 用 PowerShell 运行，或在 PowerShell 里：
#   cd $HOME
#   .\stock-research\scripts\install_windows.ps1
#
# 前置要求：
#   - Windows 10 1803+（自带 tar 命令）
#   - 已装 Python 3.10+ （python --version 可用）
#   - 已装 OpenClaw 客户端

param(
  [string]$Archive = ""
)

$ErrorActionPreference = "Stop"
Write-Host ""
Write-Host "==== 「股神计划」Windows 一键安装 ====" -ForegroundColor Cyan
Write-Host ""

# ─── 1. 放行 PowerShell 执行策略（只影响当前用户） ──────────────────
Write-Host "[1/6] 放行 PowerShell 执行策略..." -ForegroundColor Yellow
try {
  Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser -Force
  Write-Host "      ✓ OK"
} catch {
  Write-Host "      ⚠ 跳过（可能已经放行过）"
}

# ─── 2. 解压 tar.gz（如果传了 Archive 参数） ────────────────────────
if ($Archive -ne "") {
  Write-Host "[2/6] 解压 $Archive 到 $HOME ..." -ForegroundColor Yellow
  if (!(Test-Path $Archive)) {
    Write-Host "      ✗ 文件不存在：$Archive" -ForegroundColor Red
    exit 1
  }
  Push-Location $HOME
  tar -xzf $Archive
  Pop-Location
  Write-Host "      ✓ OK"
} else {
  Write-Host "[2/6] 跳过解压（未传 -Archive 参数，假定已手动解压）" -ForegroundColor Gray
}

# ─── 3. 创建 venv 并装 Python 依赖 ──────────────────────────────────
$ProjDir = Join-Path $HOME "stock-research"
if (!(Test-Path $ProjDir)) {
  Write-Host "[3/6] ✗ 找不到 $ProjDir，请确认解压成功" -ForegroundColor Red
  exit 1
}
Push-Location $ProjDir
Write-Host "[3/6] 创建 venv + 装 Python 依赖..." -ForegroundColor Yellow
if (!(Test-Path ".venv")) {
  python -m venv .venv
}
& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
Write-Host "      ✓ OK"

# ─── 4. 同步 skills 到 ~/.openclaw/skills/（纯 PowerShell 版） ─────
Write-Host "[4/6] 同步 skills 到 ~/.openclaw/skills/ ..." -ForegroundColor Yellow
$Src = Join-Path $HOME ".agents\skills"
$Dst = Join-Path $HOME ".openclaw\skills"
if (!(Test-Path $Dst)) { New-Item -ItemType Directory -Path $Dst -Force | Out-Null }

$Skills = @(
  "stock-godplan", "stock-fundamental", "stock-news-monitor",
  "stock-watchlist", "stock-risk-alert", "stock-rag", "stock-daily-brief"
)
$count = 0
foreach ($s in $Skills) {
  $srcDir = Join-Path $Src $s
  $dstDir = Join-Path $Dst $s
  if (Test-Path $srcDir) {
    if (Test-Path $dstDir) { Remove-Item -Recurse -Force $dstDir }
    Copy-Item -Path $srcDir -Destination $dstDir -Recurse -Force
    $count++
  }
}
Write-Host "      ✓ 同步了 $count 个 skill"

# ─── 5. 装 claw-summarize-pro（可选） ───────────────────────────────
Write-Host "[5/6] 装 claw-summarize-pro（RAG 摘要用）..." -ForegroundColor Yellow
$openclaw = Get-Command openclaw -ErrorAction SilentlyContinue
if ($openclaw) {
  try {
    & openclaw skills install claw-summarize-pro
    Write-Host "      ✓ OK"
  } catch {
    Write-Host "      ⚠ 装失败（可能已装过，可忽略）"
  }
} else {
  Write-Host "      ⚠ 没找到 openclaw 命令，请先装 OpenClaw 客户端" -ForegroundColor Yellow
}

# ─── 6. 验证 ────────────────────────────────────────────────────────
Write-Host "[6/6] 跑一次 build_brief 验证..." -ForegroundColor Yellow
try {
  & ".\.venv\Scripts\python.exe" "scripts\build_brief.py" post_market
  $today = Get-Date -Format "yyyy-MM-dd"
  $report = Join-Path $ProjDir "reports\$today\brief-context-post_market.md"
  if (Test-Path $report) {
    Write-Host "      ✓ OK，报告：$report"
  }
} catch {
  Write-Host "      ⚠ 验证失败：$_" -ForegroundColor Yellow
  Write-Host "        可能是网络问题，可稍后重试"
}

Pop-Location
Write-Host ""
Write-Host "==== 安装完成 ====" -ForegroundColor Green
Write-Host ""
Write-Host "下一步要做的："
Write-Host "  1) 编辑 $ProjDir\watchlist.yaml 改成你的自选股"
Write-Host "  2) 编辑 $ProjDir\config.yaml 配置飞书 webhook（如果用）"
Write-Host "  3) 在 OpenClaw 客户端 → 飞书绑定 → 重新登录飞书"
Write-Host "  4) 在飞书对机器人说：'股神计划，盘后总结'"
Write-Host ""
Write-Host "  (可选) 装 Windows 任务计划："
Write-Host "    管理员 PowerShell → .\scripts\scheduler\install_windows_tasks.ps1"
