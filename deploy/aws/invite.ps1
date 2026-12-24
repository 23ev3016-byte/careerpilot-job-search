# Create a single-use invitation: powershell -ExecutionPolicy Bypass -File deploy\aws\invite.ps1 [-Admin]
param([switch]$Admin, [string]$Server = "ubuntu@13.205.29.113", [string]$Key = "$env:USERPROFILE\.ssh\aura-key.pem")
$ErrorActionPreference = "Stop"
$email = (Read-Host "Email to invite").Trim()
if ($email -notmatch '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$') { throw "That does not look like an email address" }
$role = if ($Admin) { "--admin" } else { "" }
ssh -i $Key $Server "cd /opt/careerpilot/code && sudo -u careerpilot env PYTHONDONTWRITEBYTECODE=1 ../venv/bin/python scripts/accounts_admin.py --root /var/lib/careerpilot/accounts --key /etc/careerpilot/master.key invite '$email' $role"
if ($LASTEXITCODE -ne 0) { throw "Invitation failed" }
