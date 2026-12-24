# Invited accounts (private beta)

One server, many accounts. Off by default; without `CAREERPILOT_ACCOUNTS_DIR` the application behaves exactly as the single-user version.

## Operate

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-cloud.txt
& $py scripts/accounts_admin.py init                          # creates the master key once
& $py scripts/accounts_admin.py invite you@example.com --admin
& $py scripts/accounts_admin.py run                           # http://127.0.0.1:8003/login
```

Other commands: `disable`, `enable`, `reset-recovery`, and `import-workspace EMAIL PATH [--library-key FILE]`. Stop the server before importing. The import copies an existing single-user database into an unused account, re-encrypts saved records and leaves the original unchanged. Remembered Google connections are not imported; reconnect.

Data defaults to `~/.careerpilot-accounts` and the key to `~/.careerpilot-keys/master.key`. Back them up separately. Losing the key makes saved resumes, remembered facts and Google connections unreadable. The server refuses to start with a key that does not match the data. On Windows, check folder permissions yourself; the 0600/0700 modes only apply on POSIX systems.

## HTTPS

By default the server answers loopback only. `--origin` names the single public HTTPS address it will accept; every other host name is refused, cookies become Secure, and browsers are told to use HTTPS only.

```powershell
# Behind an HTTPS proxy on the same machine (recommended). The proxy must pass the original Host header.
& $py scripts/accounts_admin.py run --origin https://jobs.example.org

# Serving HTTPS directly with your own certificate
& $py scripts/accounts_admin.py run --host 0.0.0.0 --port 8443 --origin https://jobs.example.org:8443 --cert cert.pem --cert-key key.pem
```

Register `ORIGIN/api/workspace/google/callback` in the Google project if you use Google.

## Email verification

Off until SMTP is configured. Once it is, every account, including existing ones, must confirm an emailed code before using the workspace.

```powershell
$env:CAREERPILOT_SMTP_HOST = "smtp.gmail.com"
$env:CAREERPILOT_SMTP_FROM = "you@gmail.com"
$env:CAREERPILOT_SMTP_USER = "you@gmail.com"
$env:CAREERPILOT_SMTP_PASSWORD_FILE = "$HOME\.careerpilot-keys\smtp.txt"
```

Port 587 with STARTTLS is the default; set `CAREERPILOT_SMTP_PORT=465` for direct TLS. Gmail needs an app password, not your normal password. Codes last 30 minutes and are stored only as a keyed hash.

## Backup and restore

```powershell
& $py scripts/accounts_admin.py backup "$HOME\OneDrive\CareerPilot-backups" --keep 14
# Restore: stop the server and move the old data folder away first
& $py scripts/accounts_admin.py restore "PATH\careerpilot-....cpbackup"
```

Backup is safe while the server runs. The file is encrypted with the master key, then decrypted and checked before it is kept. Copy `master.key` somewhere else, never next to the backups: a backup cannot be opened without it. Restore refuses to overwrite data, signs everyone out, and brings back accounts that were deleted after the backup was made, so delete those again. Schedule the command with Windows Task Scheduler for daily copies; nothing is scheduled automatically.

## Design decision: one database per account

Chosen instead of adding a `user_id` column to every table:

- The queries carry no account filter, so there is none to forget. The account selects the file, before any query runs.
- Export, deletion, backup and import are file-level operations on one account.
- The schema and single-user databases need no migration.

`tenancy.py` holds the current account in a context variable set by the authentication guard. Database path, Google tokens, OAuth state, locks, scan progress and encryption keys all resolve through it. With no account in context they raise; they never fall back to a default. Code that starts its own threads must wrap the function with `tenancy.bound`.

Cost: state is held in one process, so run exactly one worker, and cross-account reporting needs a separate store. Move to PostgreSQL with row-level security when more than one application process is needed. That move is not implemented.

## Controls

| Area | Behaviour |
| --- | --- |
| Joining | Single-use invitation bound to one email, 7 days, 25-account cap (`CAREERPILOT_MAX_ACCOUNTS`) |
| Passwords | scrypt N=32768 r=8 p=3 with per-user salt, 12 characters minimum, two hashes at a time |
| Guessing | 8 failed attempts per email per 15 minutes, 30 per network address per 15 minutes, 60 per minute overall, same answer for unknown emails |
| Sessions | Random token stored only as a hash, HttpOnly and SameSite=Lax, 14 days, 3 days idle, 10 devices |
| Recovery | Single-use code shown once; signs out every device. The operator can issue a new code |
| Requests | Custom header and origin check on every write; pages are bound to the account that loaded them |
| Keys | HKDF per account and purpose from the master key |
| Limits | 300 requests per minute and 200 MB database per account, three scans at once overall |
| Background | Two workers; one account's failure or slow scan does not stop another's |
| Deletion | Google revocation is attempted, then files and account row are removed; interrupted deletions are retried |

## Not covered

- Email ownership is checked only when SMTP is configured. No live message has been sent during development.
- People sharing one network address share its sign-in limit. It is held in memory and restarts with the server.
- On loopback, cookies are shared by all ports on 127.0.0.1. Do not run untrusted local web servers alongside this one.
- An attacker who can reach the login page can lock an email out for 15 minutes, or all sign-ins by exhausting the global limit from several network addresses.
- Whoever holds both the data directory and the master key can read every account. Application notes, contacts and messages are not encrypted at rest.
- One Google OAuth client serves all accounts. Google limits unverified clients with Gmail scopes to listed test users.
- No independent security review has been done.
