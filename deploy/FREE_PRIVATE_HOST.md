# Free private deployment on your own device
This is a no-new-hosting-subscription configuration for an existing supported Linux computer with Docker Engine 28+ and Compose, or an already-provisioned private VM you control. No VM provisioning is performed. Electricity, data and equipment costs still apply. The machine must remain online; no public service or guaranteed 24/7 free cloud hosting is claimed.

Follow PRIVATE_SERVER.md for OAuth and vault setup. Additionally generate the optional private-instance authentication file from repository root:
```sh
umask 077
mkdir -p secrets
python3 private_auth.py secrets/owner.auth.json
sudo chown 10001:10001 secrets/owner.auth.json
sudo chmod 600 secrets/owner.auth.json
docker compose -f compose.yaml -f compose.private-auth.yaml up -d --build
```
Choose a unique strong password and retain it privately. No password is written in plain text. Only use the loopback port or SSH tunnel described in PRIVATE_SERVER.md; Basic credentials are not safe over public plain HTTP. The server binds publicly only inside its container and the published host port remains loopback-only. Do not add a public reverse proxy. Use a trusted dedicated machine and encrypted storage. The owner authentication file protects that instance; for separate users, use separate devices or isolated dedicated VMs with separate database volumes, OAuth clients, keys and passwords. This is not public multi-tenant login. If the optional authentication file is lost, stop the instance and recreate it deliberately; never expose unauthenticated workspace access.

## Validation without paid runners
On Windows from repository root:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\verify-local.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\verify-local.ps1 -Browser
```
The first command runs backend tests and optional Node tests; the second also installs free Chromium and runs the browser smoke test. The process-only execution policy override is for the inspected local script. Downloads need internet access. Existing workspace data is not modified by isolated test fixtures; close the live server if desired. Tests mock external actions; live Gmail/Calendar and real application outcomes must be confirmed separately on the owner account. GitHub Actions usage may be billed if included minutes are exceeded, so commits for this development round skip CI. No billing settings were changed.

## Free hosting boundary
An always-online spare computer is the implemented alternative to a paid server. Free cloud service capacity, identity verification, sleep/quotas and data persistence depend on the provider; do not enable billable services or upgrade account without approval. LinkedIn handoff and supported browser-assisted standard fields are alternatives to restricted partner submission APIs, not full automatic job submission.
