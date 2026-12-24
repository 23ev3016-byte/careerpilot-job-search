# Deployment

Two sites run on one Ubuntu server (AWS EC2 t4g.small, Mumbai) since 24 December 2026, behind Caddy, which provides HTTPS:

| Site | Address | Data |
| --- | --- | --- |
| Public demo | https://careerpilot-demo-13-205-29-113.sslip.io | Invented, erased after about two hours |
| Accounts, by invitation | https://careerpilot-13-205-29-113.sslip.io | Kept in `/var/lib/careerpilot` |

The server also runs another project. CareerPilot has its own system users, memory and processor limits, and listens on loopback only.

## Update

Commit first, then run `powershell -ExecutionPolicy Bypass -File deploy\aws\push.ps1`. It sends the committed code, installs dependencies, restarts both services and checks their health. Account data and keys are kept. The previous code stays in `/opt/careerpilot/code.old`.

## Invite someone

`powershell -ExecutionPolicy Bypass -File deploy\aws\invite.ps1` asks for the email and prints a single-use code. Add `-Admin` for an administrator.

## Backups

An encrypted backup is made daily at 21:30 UTC in `/var/backups/careerpilot`, keeping 14. They cannot be opened without `/etc/careerpilot/master.key`; keep a copy of that key away from the backups.

`deploy\aws\pull-backup.ps1` copies the newest one to `CareerPilot-backups` in your user folder, compares checksums, opens it with the key and keeps 30. Add `-Schedule` to repeat it daily at 20:00. The outcome of the last run is in `last-result.txt` in that folder. The computer then holds both the backups and the key, so protect it with a password and disk encryption.

## Connect Google or email

- `connect.ps1 -Google` sends the newest `client_secret*.json` in Downloads to the server. The client must be a web application with the redirect address `https://careerpilot-13-205-29-113.sslip.io/api/workspace/google/callback`.
- `connect.ps1 -Mail` asks for a Gmail address and an app password, checks them by signing in, and turns on email verification. Every existing account must then confirm a code.

Both are stored in `/etc/careerpilot`, readable only by the application's system user. To turn one off, delete `google.json` or `mail.json` there and restart `careerpilot`.

## Not done

Email verification and Google connection are ready but not switched on. An independent security review has not been done.

Running on your own computer is described in [INSTALL.md](INSTALL.md).
