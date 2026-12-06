# Registers a daily 06:00 task. Runs even if PC was off at 06:00 (runs at next startup).
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
New-Item -ItemType Directory -Force -Path (Join-Path $dir "logs") | Out-Null
$bat = Join-Path $dir "run_clipping.bat"
$log = Join-Path $dir "logs\scheduler.log"
$action   = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"`"$bat`" >> `"$log`" 2>&1`"" -WorkingDirectory $dir
$trigger  = New-ScheduledTaskTrigger -Daily -At "06:00"
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries `
            -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30) `
            -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName "NewsClipping_0600" -Action $action -Trigger $trigger `
    -Settings $settings -Description "Morning news clipping (logistics/energy/governance) + Telegram" -Force | Out-Null
$t = Get-ScheduledTask -TaskName "NewsClipping_0600"
Write-Host ""
Write-Host "  Task registered: NewsClipping_0600  (state: $($t.State))"
Write-Host "  Runs daily at 06:00. If the PC is off/asleep, it runs as soon as it is back on."
