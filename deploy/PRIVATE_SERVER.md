# Private cloud VM deployment (single owner)
This is a deployment package, not a hosted service. Use a dedicated VM you control with a supported Linux distribution, SSH key authentication, current Docker Engine (28+), Compose and a persistent disk. No public HTTP listener, public reverse proxy, multi-user access or shared VM is supported. Do not deploy to stateless serverless hosting. VM charges depend on provider; review pricing before provisioning.

## Setup on the VM
1. Clone the private repository using your authorized GitHub access. Install Docker from its official instructions.
2. From repository root:
```sh
umask 077
mkdir -p secrets
# Only generate a key for a new installation. Never replace an existing vault key.
test -f secrets/vault.key || python3 -c 'import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())' > secrets/vault.key
sudo chown 10001:10001 secrets/vault.key
sudo chmod 600 secrets/vault.key
cp -n .env.cloud.example .env.cloud
chmod 600 .env.cloud
```
3. Edit .env.cloud locally on the VM with an authorized Google OAuth web client's ID and secret. Leave both blank for job discovery only. Register the exact callback http://127.0.0.1:8001/api/workspace/google/callback in the Google project. Do not paste credentials into chat or GitHub. AUTO_RESTORE defaults off; enable only after deciding to retain the refresh token securely.
4. Start:
```sh
docker compose up -d --build
docker compose ps
curl -f http://127.0.0.1:8001/api/health
```
Keep port 8001 blocked at the provider firewall. Do not change the loopback port mapping. The container runs without root and uses a named volume for persistent data. Only one worker/instance is supported.

## Access from Windows
Stop your local CareerPilot process so port 8001 is free. Open PowerShell and connect the SSH tunnel (replace placeholders with your VM SSH user and host):
```powershell
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8001:127.0.0.1:8001 YOUR_VM_USER@YOUR_VM_HOST
```
Then open http://127.0.0.1:8001/workspace. Verify the VM SSH host key. Access is private through the encrypted SSH tunnel; other trusted processes on your laptop and VM can access their respective loopback interfaces.

Save your candidate settings on this private instance; a new VM starts with an empty database. The local Windows database is not automatically migrated. Connect Google through Outreach and optionally select Remember connection securely. If the tunnel closes or the laptop powers down, the VM continues scheduled scans and review preparation while it is running. Google access requires a valid token; test-mode refresh tokens usually expire after seven days. External sending/submission still needs approval.

## Operations and data
```sh
docker compose logs --tail=100 careerpilot
docker compose stop
docker compose start
git pull --ff-only
docker compose up -d --build
```
Never run docker compose down -v unless you intentionally want to delete the persistent data volume. Back up the data using SQLite's backup mechanism or a stopped container volume backup; keep the vault key in a separate protected backup. Database content is not fully encrypted by the token vault: use encrypted VM disks and restrict administrator access. Protect the OAuth credentials, SSH keys and vault key. Revoke OAuth access from Google if the VM is compromised. Do not treat this package as audited production hosting.

References: https://docs.docker.com/engine/network/port-publishing/ and https://developers.google.com/identity/protocols/oauth2 .
