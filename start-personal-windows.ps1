# Optional separate OS-user workspace. Run only from that person's Windows account.
param([ValidateRange(8001,8999)][int]$Port=8001)
$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
$root=Join-Path $env:LOCALAPPDATA "CareerPilot"
New-Item -ItemType Directory -Force -Path $root | Out-Null
$env:CAREERPILOT_DB=Join-Path $root "workspace.sqlite3"
$env:CAREERPILOT_GOOGLE_REDIRECT="http://127.0.0.1:$Port/api/workspace/google/callback"
# Avoid inheriting another workspace's OAuth secrets.
Remove-Item Env:GOOGLE_CLIENT_ID,Env:GOOGLE_CLIENT_SECRET,Env:CAREERPILOT_VAULT_KEY_FILE,Env:CAREERPILOT_AUTO_RESTORE -ErrorAction SilentlyContinue
Add-Type -AssemblyName System.Windows.Forms
$dialog=New-Object System.Windows.Forms.OpenFileDialog
$dialog.Filter="OAuth JSON (*.json)|*.json"
$dialog.Title="Select your own OAuth JSON, or cancel for job search only"
if($dialog.ShowDialog() -eq "OK"){
 $config=Get-Content -LiteralPath $dialog.FileName -Raw | ConvertFrom-Json
 if(!$config.web.client_id -or !$config.web.client_secret -or $config.web.redirect_uris -notcontains $env:CAREERPILOT_GOOGLE_REDIRECT){throw "OAuth credentials or redirect mismatch"}
 $env:GOOGLE_CLIENT_ID=$config.web.client_id
 $env:GOOGLE_CLIENT_SECRET=$config.web.client_secret
 Remove-Variable config
}
$dialog.Dispose()
$python=Join-Path $root ".venv\Scripts\python.exe"
if(!(Test-Path -LiteralPath $python)){py -m venv (Join-Path $root ".venv");if($LASTEXITCODE -ne 0){throw "Virtual environment creation failed"}}
& $python -m pip install -r requirements.txt
if($LASTEXITCODE -ne 0){throw "Dependency installation failed"}
Write-Host "Open http://127.0.0.1:$Port/workspace. Separate OS account and trusted local device required."
& $python -m uvicorn workspace:app --host 127.0.0.1 --port $Port --no-access-log
