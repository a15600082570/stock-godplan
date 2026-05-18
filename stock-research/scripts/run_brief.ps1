# Windows 调度入口（channel-agnostic，与 run_brief.sh 同构）
#
# 流程：
#   ① sync_skills.sh         同步 skill 实体到 ~/.openclaw/skills/（若有 bash）
#   ② build_brief.py {mode}  拉真数据，生成 reports/{date}/brief-context-{mode}.md
#   ③ push_to_channels.py    按 config.yaml 的 channels: 列表推送
#
# 不再写死任何 channel。要改推送目标，只改 ~/stock-research/config.yaml。
#
# Task Scheduler 注册：
#   程序：powershell.exe
#   参数：-NoProfile -ExecutionPolicy Bypass -File "%USERPROFILE%\stock-research\scripts\run_brief.ps1" post_market
#
# 临时用法：
#   .\run_brief.ps1 post_market
#   .\run_brief.ps1 post_market -PushArgs "--dry-run"
#   .\run_brief.ps1 post_market -PushArgs "--only my-feishu-group"

param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("pre_market", "post_market", "weekly", "risk_weekly")]
    [string]$Mode,

    [string]$PushArgs = ""
)

$ErrorActionPreference = "Continue"

$Root = Join-Path $env:USERPROFILE "stock-research"
$LogDir = Join-Path $Root "data\logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir ("brief-{0}.log" -f (Get-Date -Format "yyyyMMdd"))

$Date = Get-Date -Format "yyyy-MM-dd"
$ReportsDir = Join-Path $Root "reports\$Date"
New-Item -ItemType Directory -Force -Path $ReportsDir | Out-Null
$CtxMd = Join-Path $ReportsDir "brief-context-$Mode.md"

function Log($msg) {
    "$([DateTime]::Now.ToString('yyyy-MM-dd HH:mm:ss')) $msg" | Out-File -FilePath $Log -Append -Encoding utf8
}

Log "mode=$Mode start"

# ── ⓪ 同步 skill 实体（如果环境有 bash） ──
$SyncSh = Join-Path $Root "scripts\sync_skills.sh"
if (Test-Path $SyncSh) {
    $Bash = (Get-Command bash -ErrorAction SilentlyContinue).Source
    if ($Bash) {
        & $Bash $SyncSh 2>&1 | Out-Null
    }
}

# Python 解释器：优先 venv
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-Not (Test-Path $Py)) {
    $Py = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-Not $Py) {
        $Py = (Get-Command python3 -ErrorAction SilentlyContinue).Source
    }
}

# ── ① 跑数据编排器 ──
Log "step1: build_brief.py"
& $Py (Join-Path $Root "scripts\build_brief.py") $Mode 2>&1 | Out-File -FilePath $Log -Append -Encoding utf8
if ($LASTEXITCODE -ne 0 -or -Not (Test-Path $CtxMd)) {
    Log "build_brief failed; abort"
    exit 1
}
Log "context: $CtxMd"

# ── ② 推送到所有 enabled channel ──
Log "step2: push_to_channels"
$PushScript = Join-Path $Root "scripts\push_to_channels.py"
if ($PushArgs) {
    & $Py $PushScript $CtxMd $PushArgs.Split(" ") 2>&1 | Out-File -FilePath $Log -Append -Encoding utf8
} else {
    & $Py $PushScript $CtxMd 2>&1 | Out-File -FilePath $Log -Append -Encoding utf8
}
if ($LASTEXITCODE -eq 0) { Log "push done" } else { Log "push 有失败（详情看上方日志）" }

Log "mode=$Mode end"
