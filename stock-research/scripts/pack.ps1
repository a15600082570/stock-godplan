# 打包「股神计划」全部产物，便于迁移到其他电脑（Windows PowerShell 版）
# 用法：
#   .\pack.ps1                       # 默认打到 Desktop，包含历史报告
#   .\pack.ps1 -OutDir $HOME\Downloads
#   .\pack.ps1 -Slim                 # 不包含历史报告（最小包）

param(
  [string]$OutDir = "$env:USERPROFILE\Desktop",
  [switch]$Slim
)

$ErrorActionPreference = "Stop"
$TS = Get-Date -Format "yyyyMMdd-HHmm"
$Archive = Join-Path $OutDir "stock-god-plan-$TS.zip"

if (!(Test-Path $OutDir)) { New-Item -ItemType Directory -Path $OutDir | Out-Null }

# 「股神计划」全部 skill 列表
$Skills = @(
  "stock-godplan",
  "stock-fundamental",
  "stock-news-monitor",
  "stock-watchlist",
  "stock-risk-alert",
  "stock-rag",
  "stock-daily-brief"
)

# 收集要打包的源路径
$PackPaths = @("$env:USERPROFILE\stock-research")
foreach ($s in $Skills) {
  $p = Join-Path $env:USERPROFILE ".agents\skills\$s"
  if (Test-Path $p) { $PackPaths += $p }
}

# 写一份 INSTALL.md 进 stock-research/
$Install = @'
# 「股神计划」新机器安装指南

## 1. 解压
- Windows：右键 zip → 解压到 `%USERPROFILE%`
- Mac/Linux：`cd ~ && unzip stock-god-plan-*.zip`（或用 tar.gz 版本）

## 2. 装 Python 依赖
```powershell
cd $HOME\stock-research
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

## 3. 同步 skills 到 OpenClaw
```powershell
bash $HOME\stock-research\scripts\sync_skills.sh
```

## 4. （可选）装 claw-summarize-pro
```powershell
openclaw skills install claw-summarize-pro
```

## 5. 配置自选股 / 飞书推送
- 编辑 `$HOME\stock-research\watchlist.yaml`
- 编辑 `$HOME\stock-research\config.yaml`

## 6. 配置 Windows 任务计划（可选）
管理员 PowerShell：
```powershell
.\scripts\scheduler\install_windows_tasks.ps1
```

## 7. 验证
```powershell
.\.venv\Scripts\python scripts\build_brief.py post_market
```
'@
Set-Content -Path "$env:USERPROFILE\stock-research\INSTALL.md" -Value $Install -Encoding UTF8

# 排除项：data/、knowledge-base/index/、.venv/、__pycache__
$ExcludePatterns = @("\\data\\", "\\knowledge-base\\index\\", "\\.venv\\", "\\__pycache__\\", "\.pyc$")
if ($Slim) { $ExcludePatterns += "\\reports\\" }

# 收集文件清单 → 临时目录 → 压缩
$Staging = Join-Path $env:TEMP "stock-god-plan-staging-$TS"
if (Test-Path $Staging) { Remove-Item -Recurse -Force $Staging }
New-Item -ItemType Directory -Path $Staging | Out-Null

foreach ($src in $PackPaths) {
  $rel = $src.Replace("$env:USERPROFILE\", "")
  $dst = Join-Path $Staging $rel
  Get-ChildItem -Path $src -Recurse -File | ForEach-Object {
    $full = $_.FullName
    $skip = $false
    foreach ($p in $ExcludePatterns) {
      if ($full -match $p) { $skip = $true; break }
    }
    if (-not $skip) {
      $rel2 = $full.Replace("$env:USERPROFILE\", "")
      $target = Join-Path $Staging $rel2
      $targetDir = Split-Path $target -Parent
      if (!(Test-Path $targetDir)) { New-Item -ItemType Directory -Path $targetDir -Force | Out-Null }
      Copy-Item -Path $full -Destination $target -Force
    }
  }
}

Compress-Archive -Path "$Staging\*" -DestinationPath $Archive -Force
Remove-Item -Recurse -Force $Staging

$Size = "{0:N1} MB" -f ((Get-Item $Archive).Length / 1MB)

Write-Host ""
Write-Host "✅ 打包完成：$Archive"
Write-Host "   大小：$Size"
Write-Host "   包含：$($PackPaths.Count) 个路径"
Write-Host ""
Write-Host "📦 迁移步骤："
Write-Host "  1) 把 $Archive 拷到新电脑"
Write-Host "  2) 在新电脑解压到 %USERPROFILE%"
Write-Host "  3) 看 stock-research\INSTALL.md 按步骤操作"
