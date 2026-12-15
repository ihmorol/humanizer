# Run the humanizer worker every 15 minutes while you are signed in to Windows.
# StealthWriter needs a visible Chrome window, so the task runs only when you are logged on.
#
# Register (once, from the project folder):  powershell -ExecutionPolicy Bypass -File worker\schedule.ps1
# Check:     Get-ScheduledTaskInfo -TaskName HumanizerWorker
# Remove:    Unregister-ScheduledTask -TaskName HumanizerWorker -Confirm:$false
# Log:       %USERPROFILE%\.humanizer\worker.log

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = (Get-Command python -ErrorAction Stop).Source
$log = Join-Path $HOME ".humanizer\worker.log"
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null

# -X utf8: stdout redirected to a file is cp1252 on Windows otherwise
$run = "`"$python`" -X utf8 -m worker.queue >> `"$log`" 2>&1"
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$run`"" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 12) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "HumanizerWorker" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Output "HumanizerWorker registered: every 15 minutes, log at $log"
