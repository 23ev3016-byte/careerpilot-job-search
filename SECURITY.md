# Security assessment for private review

The boundary is one trusted user on a private host. Do not expose the service directly. Loopback alone does not authenticate other local users. Optional Basic authentication requires a protected tunnel, has no independent session expiry and shares a failure throttle across the process. Twelve recent failed credential submissions trigger a temporary block. This can also deny a legitimate user. No distributed rate limiter is present.

Workspace mutations check a custom header and browser origin. The host guard, CSP, frame denial, no-referrer and no-store protect the workspace. Legacy endpoints have narrower protection. Provider links require review. Public ATS requests use constrained identifiers and fixed hosts with redirects disabled. SQL values use placeholders. Review queues select bound IDs. Snapshot restore accepts only trusted files.

Uploads are limited to 5 MiB at application read time. PDF page count, DOCX part count, declared expansion size and macro checks reduce exposure. They do not isolate parsers or bound every decompression path. Use trusted files and keep parsers patched. Browser rehearsal depends on device permissions. Only use a trusted local model server. Model output for application packs is restricted to ordering candidate-supplied lines.

Google access uses user consent, PKCE, mailbox binding and optional encrypted refresh-token storage. Gmail read, send and Calendar permissions are broad. Never copy tokens to logs, commits or issues. Revoke grants after suspected exposure, rotate keys, disconnect and forget saved credentials. Disable access logging for callback URLs. Audit records, notes, browser filters, downloads and SQLite files may identify people. Restrict filesystem access and encrypt backups. Deletion does not securely erase disk blocks, provider mail or independent copies.

A development dependency audit reported three distinct advisories for cryptography 48.0.1 (PYSEC-2026-3552, 3553 and 3554). Upgraded to 51.0.1 and retested the vault. See TESTING.md for scope. No independent penetration test, platform certification, production identity review or full supply-chain assurance is implied.

## Invited accounts mode

The statements above describe single-user mode. With CAREERPILOT_ACCOUNTS_DIR set, every page and API except sign-in, registration, recovery, health and static files requires an account session, and each account has its own database and keys. The server still accepts loopback hosts only. Controls and known gaps are listed in docs/ACCOUNTS.md.

Accounts mode answers a non-loopback host only when CAREERPILOT_PUBLIC_ORIGIN names it, over HTTPS. The public demo is a separate process with temporary storage and no credentials; visitors can still upload documents to its parsers, which are size-limited but not sandboxed.
