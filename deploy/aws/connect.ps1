# Turn on an optional service for the accounts site. Secrets go straight to the server and are never shown.
#   Google: powershell -ExecutionPolicy Bypass -File deploy\aws\connect.ps1 -Google   (after downloading the client file)
#   Email:  powershell -ExecutionPolicy Bypass -File deploy\aws\connect.ps1 -Mail     (needs a Gmail app password)
param([switch]$Google, [switch]$Mail, [string]$Server = "ubuntu@13.205.29.113", [string]$Key = "$env:USERPROFILE\.ssh\aura-key.pem",
      [string]$AppHost = "careerpilot-13-205-29-113.sslip.io")
$ErrorActionPreference = "Stop"
if ($Google -eq $Mail) { throw "Choose one: -Google or -Mail" }
if ($Google) {
    $file = Get-ChildItem "$env:USERPROFILE\Downloads" -Filter "client_secret*.json" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $file) { throw "No client_secret file in Downloads. In Google Cloud open the client and download its JSON file." }
    "Using $($file.Name)"
    $data = Get-Content $file.FullName -Raw
    $command = "set-google --origin https://$AppHost"
} else {
    $user = (Read-Host "Gmail address that will send the codes").Trim()
    $secure = Read-Host "16-letter app password (hidden while you type)" -AsSecureString
    $data = @{ user = $user; password = (New-Object Net.NetworkCredential("", $secure)).Password } | ConvertTo-Json -Compress
    $command = "set-mail"
}
$data | ssh -i $Key $Server "cd /opt/careerpilot/code && sudo -u careerpilot env PYTHONDONTWRITEBYTECODE=1 ../venv/bin/python scripts/accounts_admin.py --root /var/lib/careerpilot/accounts --key /etc/careerpilot/master.key $command"
if ($LASTEXITCODE -ne 0) { throw "Not saved. Nothing was changed on the server." }
ssh -i $Key $Server "sudo systemctl restart careerpilot; for i in `$(seq 1 30); do curl -sf -o /dev/null -H 'Host: $AppHost' http://127.0.0.1:8003/api/health && exit 0; sleep 1; done; exit 1"
if ($LASTEXITCODE -ne 0) { throw "Saved, but the site did not restart properly. Ask for help before trying again." }
"Done. The site has restarted with the new setting."
if ($Google) { "Now delete $($file.FullName): it contains a secret." }
