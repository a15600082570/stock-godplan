# 一键在 Windows Task Scheduler 注册定时任务
# 使用：以管理员身份运行 PowerShell：
#   PS> Set-ExecutionPolicy -Scope Process Bypass
#   PS> .\install_windows_tasks.ps1

$Root = Join-Path $env:USERPROFILE "stock-research"
$Script = Join-Path $Root "scripts\run_brief.ps1"

function New-StockTask {
    param(
        [string]$Name,
        [string]$Mode,
        [string]$Time,            # "HH:mm"
        [string[]]$DaysOfWeek
    )
    $Action = New-ScheduledTaskAction -Execute "powershell.exe" `
        -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$Script`" $Mode"

    if ($DaysOfWeek) {
        $Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $DaysOfWeek -At $Time
    } else {
        $Trigger = New-ScheduledTaskTrigger -Daily -At $Time
    }

    $Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries

    Register-ScheduledTask -TaskName "StockResearch_$Name" `
        -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null

    Write-Host "Registered: StockResearch_$Name"
}

# 工作日（周一至周五）
$Weekdays = @("Monday","Tuesday","Wednesday","Thursday","Friday")

New-StockTask -Name "PreMarket"   -Mode "pre_market"   -Time "08:30" -DaysOfWeek $Weekdays
New-StockTask -Name "PostMarketA" -Mode "post_market"  -Time "15:30" -DaysOfWeek $Weekdays
New-StockTask -Name "PostMarketHK" -Mode "post_market" -Time "16:30" -DaysOfWeek $Weekdays
New-StockTask -Name "RiskWeekly"  -Mode "risk_weekly"  -Time "08:00" -DaysOfWeek @("Monday")
New-StockTask -Name "Weekly"      -Mode "weekly"       -Time "10:00" -DaysOfWeek @("Sunday")

Write-Host "`nDone. 在『任务计划程序』里搜索 StockResearch_ 可以看到全部任务。"
