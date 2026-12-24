# Send the committed code to the server: powershell -ExecutionPolicy Bypass -File deploy\aws\push.ps1
# Uncommitted changes are not sent. Account data and keys on the server are not touched.
param([string]$Server = "ubuntu@13.205.29.113", [string]$Key = "$env:USERPROFILE\.ssh\aura-key.pem",
      [string]$AppHost = "careerpilot-13-205-29-113.sslip.io", [string]$DemoHost = "careerpilot-demo-13-205-29-113.sslip.io")
$ErrorActionPreference = "Stop"
$root = Split-Path (Split-Path $PSScriptRoot)
$tar = Join-Path $env:TEMP "careerpilot-code.tgz"
git -C $root archive --format=tar.gz -o $tar HEAD
if ($LASTEXITCODE -ne 0) { throw "git archive failed" }
scp -q -i $Key $tar "${Server}:/tmp/careerpilot-code.tgz"
if ($LASTEXITCODE -ne 0) { throw "Server not reached. If the home IP changed, update the SSH rule in the AWS security group." }
Remove-Item $tar
ssh -i $Key $Server "set -e; tar -xzOf /tmp/careerpilot-code.tgz deploy/aws/setup-server.sh | tr -d '\r' > /tmp/careerpilot-setup.sh; sudo bash /tmp/careerpilot-setup.sh /tmp/careerpilot-code.tgz $AppHost $DemoHost; rm /tmp/careerpilot-code.tgz /tmp/careerpilot-setup.sh"
if ($LASTEXITCODE -ne 0) { throw "Deployment failed" }
