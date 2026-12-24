param([switch]$Browser)
$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
$python=Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if(!(Test-Path -LiteralPath $python)){py -m venv .venv;if($LASTEXITCODE -ne 0){throw "Virtual environment creation failed"}}
function Run-Step([string]$Label,[scriptblock]$Command){
 Write-Host "`n--- $Label ---"
 & $Command
 if($LASTEXITCODE -ne 0){throw "$Label failed"}
}
Run-Step "Install open-source test dependencies" {& $python -m pip install -r requirements-dev.txt}
Run-Step "Compile Python" {& $python -m py_compile app.py workspace.py advanced.py discovery.py workflow.py vault.py forms.py coach.py intelligence.py private_auth.py library_store.py pipeline_page.py public_catalogue.py tenancy.py accounts.py skills.py mailer.py demo.py google_jobs.py resume_draft.py scripts/demo_server.py scripts/accounts_backup.py scripts/beta_instance.py scripts/accounts_admin.py}
Run-Step "Backend regression tests" {& $python -m pytest -q}
if(Get-Command node -ErrorAction SilentlyContinue){
 foreach($file in @("static/app.js","static/workspace.js","static/advanced.js","static/desk.js","static/swipe.js","static/apply.js","static/account.js","browser-assistant/popup.js")){
  Run-Step "JavaScript syntax: $file" {node --check $file}
 }
 Run-Step "Browser assistant simulated forms" {node browser-assistant/test.js}
 Run-Step "Discovery filter rules" {node scripts/test-desk-filters.js}
}else{Write-Warning "Node.js unavailable; extension tests not executed."}
if($Browser){
 Run-Step "Install Playwright" {& $python -m pip install playwright}
 Run-Step "Install Chromium" {& $python -m playwright install chromium}
 Run-Step "Browser smoke test" {& $python scripts/browser_smoke.py}
 Run-Step "Account browser journey" {& $python scripts/browser_accounts.py}
 Run-Step "Demo browser journey" {& $python scripts/browser_demo.py}
}else{Write-Warning "Full Chromium smoke test not selected; rerun with -Browser."}
Write-Host "Selected checks passed. No cloud runner used."
