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

An encrypted backup is made daily at 21:30 UTC in `/var/backups/careerpilot`, keeping 14. These copies are on the same server, so copy them elsewhere too. They cannot be opened without `/etc/careerpilot/master.key`; keep a copy of that key away from the backups.

## Not done

Email verification (needs SMTP), Google connection (needs an OAuth client for this address), off-server backups, a restore practised on this server, and an independent security review.

Running on your own computer is described in [INSTALL.md](INSTALL.md).
