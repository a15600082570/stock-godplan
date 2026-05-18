# 「股神计划」一键安装（Windows PowerShell）
#
# 用法（默认从你 GitHub clone 最新代码）：
#   iwr -useb https://raw.githubusercontent.com/<你的GitHub用户名>/stock-godplan/main/install.ps1 | iex
#
# 离线 / 本地模式（已 clone 过仓库时）：
#   cd 到 repo 根目录，跑：.\install.ps1 -Local
#
# 可选参数：
#   -RepoUrl <url>      覆盖默认 git clone URL
#   -Branch <name>      指定分支（默认 main）
#   -StockHome <path>   项目目标目录（默认 $HOME\stock-research）
#   -SkipVenv           跳过 venv + pip（如果你已有现成 Python 环境）

param(
    [switch]$Local,
    [string]$RepoUrl = "https://github.com/a15600082570/stock-godplan.git",
    [string]$Branch = "main",
    [string]$StockHome = "$HOME\stock-research",
    [switch]$SkipVenv
)

$ErrorActionPreference = "Stop"

function Say($m) { Write-Host "[install] $m" -ForegroundColor Blue }
function Ok($m) { Write-Host "[ok] $m" -ForegroundColor Green }
function Warn($m) { Write-Host "[warn] $m" -ForegroundColor Yellow }
function Die($m) { Write-Host "[err] $m" -ForegroundColor Red; exit 1 }

# ─── 0. 放行执行策略 ────────────────────────────────────────────────
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser -Force -ErrorAction SilentlyContinue

# ─── 1. 前置检查 ────────────────────────────────────────────────────
Say "前置检查..."
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Die "缺 git，去 https://git-scm.com/ 装" }
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { Die "缺 python，去 python.org 装（≥3.10，勾上 Add to PATH）" }
$pyver = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
Ok "Python $pyver 已就绪"

# ─── 2. 拉代码 ──────────────────────────────────────────────────────
$TmpRepo = $null
if ($Local) {
    $RepoRoot = (Get-Location).Path
    if (-not (Test-Path "$RepoRoot\stock-research")) { Die "当前目录不是仓库根（找不到 stock-research\）" }
    Ok "本地模式，使用 $RepoRoot"
} else {
    $TmpRepo = Join-Path $env:TEMP "stock-godplan-$(Get-Random)"
    Say "git clone $RepoUrl → $TmpRepo"
    git clone --depth=1 --branch $Branch $RepoUrl $TmpRepo
    if ($LASTEXITCODE -ne 0) { Die "git clone 失败，检查 -RepoUrl" }
    $RepoRoot = $TmpRepo
}

# ─── 3. 部署 stock-research\ ────────────────────────────────────────
Say "部署 stock-research\ → $StockHome"
if (-not (Test-Path $StockHome)) { New-Item -ItemType Directory -Path $StockHome -Force | Out-Null }
# robocopy 比 Copy-Item 快
$Excludes = @(".venv", "data", "reports", "__pycache__", "knowledge-base\index")
robocopy "$RepoRoot\stock-research" $StockHome /E /XD $Excludes /XF "*.pyc" /NFL /NDL /NJH /NJS /NC /NS | Out-Null
Ok "项目文件已部署"

# ─── 4. 部署 7 个 skill ────────────────────────────────────────────
$SkillSrc = Join-Path $RepoRoot "skills"
$SkillDst = Join-Path $HOME ".agents\skills"
$OpenclawDst = Join-Path $HOME ".openclaw\skills"
New-Item -ItemType Directory -Path $SkillDst -Force | Out-Null
New-Item -ItemType Directory -Path $OpenclawDst -Force | Out-Null
Say "部署 7 个 skill"
$skills = "stock-godplan", "stock-fundamental", "stock-news-monitor",
          "stock-watchlist", "stock-risk-alert", "stock-rag", "stock-daily-brief"
foreach ($s in $skills) {
    $from = Join-Path $SkillSrc $s
    if (Test-Path $from) {
        foreach ($dst in @($SkillDst, $OpenclawDst)) {
            $to = Join-Path $dst $s
            if (Test-Path $to) { Remove-Item -Recurse -Force $to }
            Copy-Item $from $to -Recurse -Force
        }
        Write-Host "  OK $s"
    }
}

# ─── 5. 装 Python 依赖 ──────────────────────────────────────────────
if (-not $SkipVenv) {
    Say "建 venv + 装 Python 依赖（3-5 分钟）"
    Push-Location $StockHome
    if (-not (Test-Path ".venv")) {
        python -m venv .venv
    }
    & "$StockHome\.venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
    & "$StockHome\.venv\Scripts\python.exe" -m pip install -r requirements.txt
    Pop-Location
    Ok "Python 依赖装完"
} else {
    Warn "SkipVenv，跳过 venv 安装"
}

# ─── 6. 清理临时 clone ──────────────────────────────────────────────
if ($TmpRepo -and (Test-Path $TmpRepo)) {
    Remove-Item -Recurse -Force $TmpRepo
}

# ─── 7. 完成 ────────────────────────────────────────────────────────
Write-Host ""
Ok "==== 安装完成 ===="
Write-Host ""
Write-Host "项目位置：$StockHome"
Write-Host "skills：7 个已部署到 ~\.agents\skills\ + 同步到 ~\.openclaw\skills\"
Write-Host ""
Write-Host "下一步："
Write-Host "  1) 编辑自选股：notepad $StockHome\watchlist.yaml"
Write-Host "  2) （可选）配置推送 channel：notepad $StockHome\config.yaml"
Write-Host "  3) （可选）装 claw-summarize-pro：openclaw skills install claw-summarize-pro"
Write-Host "  4) 重启 OpenClaw 客户端 → 飞书重新登录"
Write-Host "  5) 飞书对机器人说：股神计划，盘后总结"
Write-Host ""
Write-Host "验证（本地跑一次拉数据）："
Write-Host "  & $StockHome\.venv\Scripts\python.exe $StockHome\scripts\build_brief.py post_market"
