# Two tasks on the worker PC, while you are signed in to Windows:
#   HumanizerWorker  every 15 minutes: the paid orders (python -m worker.queue)
#   HumanizerMail    every 5 minutes: the emails (python -m worker.mail). It does nothing
#                    until smtp_user is set in worker/config.toml.
# StealthWriter needs a visible Chrome window, so the worker runs only when you are logged on.
#
# Register (once, from the project folder):  python -m worker.schedule
# That runs this script with its own Python. On Linux it makes systemd timers.
# Check:     Get-ScheduledTaskInfo -TaskName HumanizerWorker
# Remove:    Unregister-ScheduledTask -TaskName HumanizerWorker, HumanizerMail -Confirm:$false
# Logs:      %USERPROFILE%\.humanizer\worker.log and mail.log

param([string]$Python = (Get-Command python -ErrorAction Stop).Source)
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$logs = Join-Path $HOME ".humanizer"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

function Register-Pass($name, $action, $minutes, $limit) {
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes $minutes)
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
        -ExecutionTimeLimit $limit -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
    Write-Output "$name registered: every $minutes minutes, logs in $logs"
}

# -X utf8: stdout redirected to a file is cp1252 on Windows otherwise
$run = "`"$python`" -X utf8 -m worker.queue >> `"$logs\worker.log`" 2>&1"
$worker = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$run`"" -WorkingDirectory $root
Register-Pass "HumanizerWorker" $worker 15 (New-TimeSpan -Hours 12)

# pythonw opens no window: one every 5 minutes would be in your way
$pythonw = Join-Path (Split-Path $python) "pythonw.exe"
$mail = New-ScheduledTaskAction -Execute $pythonw -Argument "-X utf8 -m worker.mail --log `"$logs\mail.log`"" -WorkingDirectory $root
Register-Pass "HumanizerMail" $mail 5 (New-TimeSpan -Minutes 10)
