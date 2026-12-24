# Copy the newest encrypted backup to this computer and check that it opens.
# Once:  powershell -ExecutionPolicy Bypass -File deploy\aws\pull-backup.ps1
# Daily: add -Schedule. Remove later with: Unregister-ScheduledTask "CareerPilot backup copy"
param([switch]$Schedule, [string]$Server = "ubuntu@13.205.29.113", [string]$Key = "$env:USERPROFILE\.ssh\aura-key.pem",
      [string]$Folder = "$env:USERPROFILE\CareerPilot-backups", [string]$MasterKey = "$env:USERPROFILE\.careerpilot-keys\aws-master.key", [int]$Keep = 30)
$ErrorActionPreference = "Stop"
$root = Split-Path (Split-Path $PSScriptRoot)
New-Item -ItemType Directory -Force $Folder | Out-Null
$status = Join-Path $Folder "last-result.txt"
$part = $null
try {
    $remote = ssh -n -i $Key -o BatchMode=yes -o ConnectTimeout=20 $Server 'set -e; f=$(sudo ls /var/backups/careerpilot | grep cpbackup$ | sort | tail -1); sudo install -o ubuntu -m 600 /var/backups/careerpilot/$f /tmp/$f; sha256sum /tmp/$f'
    if ($LASTEXITCODE -ne 0 -or "$remote" -notmatch '^([0-9a-f]{64})\s+/tmp/(careerpilot-[0-9TZ]+-[0-9a-f]{4}\.cpbackup)$') { throw "Server not reached, or no backup found there. If the home IP changed, update the SSH rule in the AWS security group." }
    $hash = $Matches[1]; $name = $Matches[2]
    # -n: without a console, ssh would otherwise wait for input for ever
    $part = Join-Path $Folder "$name.part"
    scp -q -i $Key -o BatchMode=yes "${Server}:/tmp/$name" $part
    $copied = $LASTEXITCODE
    ssh -n -i $Key -o BatchMode=yes $Server "rm -f /tmp/$name"
    if ($copied -ne 0) { throw "The copy failed" }
    if ((Get-FileHash $part -Algorithm SHA256).Hash -ne $hash) { throw "The copy does not match the server's file" }
    $check = & "$root\.venv\Scripts\python.exe" "$root\scripts\accounts_admin.py" --root "$Folder\unused" --key $MasterKey check-backup $part
    if ($LASTEXITCODE -ne 0) { throw "The backup could not be opened with $MasterKey" }
    Move-Item -Force $part (Join-Path $Folder $name)
    Get-ChildItem $Folder -Filter "careerpilot-*.cpbackup" | Sort-Object Name -Descending | Select-Object -Skip $Keep | Remove-Item
    $result = "OK $(Get-Date -Format 'yyyy-MM-dd HH:mm') $name. $check"
} catch {
    if ($part -and (Test-Path $part)) { Remove-Item $part }
    "FAILED $(Get-Date -Format 'yyyy-MM-dd HH:mm') $_" | Out-File $status -Encoding utf8
    throw
}
$result | Out-File $status -Encoding utf8
$result
if ($Schedule) {
    $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RunOnlyIfNetworkAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
    Register-ScheduledTask -TaskName "CareerPilot backup copy" -Action $action -Trigger (New-ScheduledTaskTrigger -Daily -At "20:00") -Settings $settings -Force | Out-Null
    "Daily copy scheduled for 20:00, or when the computer is next on."
}
