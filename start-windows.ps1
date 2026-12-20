$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (!(Test-Path -LiteralPath $python)) {
    py -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Virtual environment creation failed" }
}
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
$env:CAREERPILOT_GOOGLE_REDIRECT = "http://127.0.0.1:8001/api/workspace/google/callback"
if (!$env:GOOGLE_CLIENT_ID -or !$env:GOOGLE_CLIENT_SECRET) {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    $dialog.InitialDirectory = "$HOME\Downloads"
    $dialog.Filter = "OAuth JSON (*.json)|*.json"
    $dialog.Title = "Select Google OAuth JSON or cancel for job search only"
    if ($dialog.ShowDialog() -eq "OK") {
        $config = Get-Content -LiteralPath $dialog.FileName -Raw | ConvertFrom-Json
        if (!$config.web.client_id -or !$config.web.client_secret) { throw "Expected a Web application OAuth JSON" }
        if ($config.web.redirect_uris -notcontains $env:CAREERPILOT_GOOGLE_REDIRECT) { throw "OAuth redirect URI mismatch" }
        $env:GOOGLE_CLIENT_ID = $config.web.client_id
        $env:GOOGLE_CLIENT_SECRET = $config.web.client_secret
        Remove-Variable config
    }
    $dialog.Dispose()
}
& $python -m py_compile app.py workspace.py advanced.py discovery.py workflow.py vault.py forms.py coach.py intelligence.py private_auth.py
if ($LASTEXITCODE -ne 0) { throw "Python compilation failed" }
Write-Host "Open http://127.0.0.1:8001/workspace. Keep this window open."
& $python -m uvicorn workspace:app --host 127.0.0.1 --port 8001 --no-access-log
