# CareerPilot AI · v1.8 review candidate

A private, single-user workspace for discovery, preparation and follow-through. Start **workspace:app** and open **/workspace** or **/**. The original interface remains at **/classic**. Existing installations should take a [verified backup](docs/INSTALL.md) before first start.

**Live demo:** https://careerpilot-ai-demo.onrender.com (sample data; the first visit can take about a minute to wake)

[Install](docs/INSTALL.md) · [Daily workflow](docs/USER.md) · [Architecture](docs/ARCHITECTURE.md) · [Deployment](docs/DEPLOYMENT.md) · [Invited accounts](docs/ACCOUNTS.md) · [Public demo](docs/DEMO.md) · [Security](SECURITY.md) · [Tests](TESTING.md) · [Scope](PROGRESS.md)

![Dashboard with synthetic test records](docs/screenshots/dashboard-1440.png)

Earlier release notes below describe historical menu labels. Candidate now contains automation settings, Outreach manages Google connections and Agent Studio includes resume comparison. The local application pack model may only order supplied evidence.

Developed for **Manas Mishra** (`23ev3016-byte`). Private repository. An approval-first job search platform, not a universal auto-application bot.

## Run on Windows

Open PowerShell in the cloned repository:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn workspace:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open **http://127.0.0.1:8000/workspace**. On macOS/Linux use `python3 -m venv .venv` and `.venv/bin/python` in place of the Windows Python path. Keep the local server open for scheduled scans. The legacy dashboard is at /classic.

## What is implemented

- PDF/DOCX/TXT skill extraction, editable preferences and evidence.
- Public Greenhouse/Lever board discovery, skill scoring, role/location filters, conservative INR salary evidence and level hints.
- SQLite persistence, last-seen job list, company counts, application approval/manual official form handoff, submission receipt and status tracking.
- Recruiter directory with user-entered professional source URL, opt-out, reviewable individualized outreach drafts.
- Google OAuth (explicitly configured by the user), individually approved Gmail send with revision checks, daily/per-contact limits, uncertain-send retry protection; thread reply detection and one reviewable follow-up after seven days.
- Google Calendar creation with explicit approval, audit activity, response metrics and local export/deletion.
- Opt-in background worker: job scans at chosen cadence and hourly reply checks when Google is connected. It never sends email or submits applications on its own.

## Optional Google integration

Create a Google Cloud project owned by you. Enable Gmail API and Calendar API; configure the OAuth consent screen (add your own Google account as a test user if required); create a **Web application** OAuth client with authorized redirect URI exactly:

`http://127.0.0.1:8000/api/workspace/google/callback`

Set the client ID and secret in the local shell only:

```powershell
$env:GOOGLE_CLIENT_ID = "your-client-id"
$env:GOOGLE_CLIENT_SECRET = "your-client-secret"
```

Restart the server, then use Outreach → Connect my Google account. Never commit credentials. OAuth tokens are held in process memory; reconnect after restart. OAuth state expires after 10 minutes, uses PKCE, and requests Gmail read/send and Calendar events scopes. Consent and Google policy/verification requirements apply. The chat's connected Google accounts are not used.

## Testing

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
node --check static/app.js
node --check static/workspace.js
```

GitHub Actions executes tests. Provider and Google tests mock network responses; live authentication and provider behavior must be verified separately.

## Limitations and security

Local single-user prototype only: bind to loopback, don't deploy publicly. No multi-tenant authentication, hosted 24/7 worker, automatic form submission, scraping LinkedIn, automatic contact harvesting, LLM chatbot, salary negotiation, external interview invitations, or unattended bulk email. No claim of guaranteed job eligibility; role/skill/level/salary rules are heuristic and source evidence is shown. Current ATS boards must be supplied. The workspace filters up to 8,000 ranked results before showing the top 100; old matches are not shown in current discovery. Experience and seniority detection are conservative title/description heuristics, not verified eligibility. Old results are last-seen, not verified active. Resume text isn't stored, but profile, jobs, contacts and drafts persist in data/workspace.sqlite3; protect local filesystem access. Deleting workspace data doesn't undo already sent email or calendar events. Google disconnect attempts token revocation. Users must independently confirm professional contact evidence, reply content and applications. Do not use sensitive or private contact details.

## Agent Studio

Starter company boards have source links and research date. Live availability is checked during scans. Create evidence-based tailored application packs, with optional local Ollama (install separately; model default qwen2.5:3b, set CAREERPILOT_OLLAMA_MODEL to override). Review all generated claims. Actual email application sending is supported only for freshly revalidated employer listings explicitly requesting applications by email, after individual approval of the exact message and PDF/DOCX attachment. Gmail send ID is recorded; employer acknowledgment is not implied. Recruiter reply drafts use verified incoming thread metadata and require approval. Google mailbox identity is bound to the local workspace. Universal web form auto-submission and fully autonomous sending remain unsupported.

## Next

Production auth and encrypted token storage, permitted company discovery sources and eligibility validation, provider-approved application adapters, consent-aware recruiter communication, LLM evidence-grounded resume tailoring, public deployment security review and live end-to-end validation.

References: [Google OAuth](https://developers.google.com/identity/protocols/oauth2/web-server), [Gmail API](https://developers.google.com/workspace/gmail/api/reference/rest), [Calendar API](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert), [Greenhouse](https://docs.greenhouse.io/job-board), [Lever](https://github.com/lever/postings-api).

### Alternate local port
For port 8001, set `$env:CAREERPILOT_GOOGLE_REDIRECT = "http://127.0.0.1:8001/api/workspace/google/callback"` before starting the server and register exactly that redirect URI in Google Cloud. Existing database data is preserved when pulling updates. Re-scan after updating.

## v0.5 discovery and shortlist
Expanded board identifiers are unverified seeds; up to 120 may be selected, scanned in batches of eight. Candidate settings include optional experience, graduation cohort hints (not verified eligibility) and minimum skill score. Early-career mode combines internships and entry roles. Shortlisting saves jobs for review, never submits them. Hiring contacts are role-based mailboxes found in fresh official job listing text. Review evidence before contact. Google tokens remain session-only.

## v0.6 review workflow
Use Prepare review queue & drafts to save up to ten current matches and prepare up to five drafts for previously reviewed company contacts. Enable Auto prepare in Candidate settings to run this after scans. No email or application is submitted automatically. Reply analysis provides rule-based cues only. Optional Windows Credential Manager remembers a refresh token only after explicit opt-in when connecting; install the updated requirements first. Restore remembered connection uses the same local OAuth client ID/secret and rechecks Gmail identity. Google test-mode refresh tokens may expire; reconnect when necessary. No plaintext token file or public deployment is used. Disconnect attempts revocation and removal; Forget removes the local remembered credential only.

## v0.7 official application preparation
In Applications, choose Prepare official form. For Greenhouse, the documented read-only job endpoint returns the current public application fields, including required flags. Lever uses the current official form link. Candidate-supplied answers are formatted locally for copy/paste; they are neither saved nor submitted. No automated answers to screening, legal, or demographic questions. Employer-authorized API submission is not enabled because employer-issued credentials are required. See https://docs.greenhouse.io/job-board.

Job scans show batch progress and last-responding boards. Recruiters can propose role-based hiring mailboxes from high-scoring current listings. The user rechecks the listing and confirms before saving each contact; no mail is sent by this action.

## Private server credential storage
On Windows the existing vault is unchanged. On a private Linux server, install requirements-cloud.txt and set CAREERPILOT_VAULT_KEY_FILE to a separate Fernet key file. The remember checkbox encrypts the refresh token in the data directory. CAREERPILOT_AUTO_RESTORE=1 optionally restores only a previously remembered connection on startup. The key must remain separate from data backups. Google testing-mode tokens may expire after seven days; reconnection remains necessary. See deploy/PRIVATE_SERVER.md before deploying. This is single-owner private infrastructure, not public multi-user SaaS.

## v0.8 private deployment and application readiness
Applications → Check application readiness checks up to eight recent saved/approved jobs that have not been attempted via email. It fetches current public employer listings, identifies explicitly stated email routes or official web forms, and never submits or sends anything. Private VM deployment files and a container CI check are included; see deploy/PRIVATE_SERVER.md. No public SaaS or multi-user authentication is claimed.

## v1.0 personal workspace
Today summarizes review actions from the local database, including uncertain sends, drafts, applications and upcoming interviews. Interview preparation generates practice questions from actual saved job skill mentions and user-supplied evidence, with a study schedule and STAR guidance. This is a deterministic practice assistant, not an employer question bank. The v1.0 personal scope is local or privately hosted on a dedicated VM, with review-first application and communication workflows. It does not claim public multi-user hosting, guaranteed eligibility or universal automatic application submission.

## v1.1 evidence and outcomes
Resume evidence alignment accepts a transient resume upload and quotes skill-bearing lines verbatim. Keyword coverage is not an employer ATS score. The Today decision brief explains review recommendations with uncertainty flags and excludes previously attempted applications from submission suggestions. Analytics reports actual Gmail acceptance and detected replies separately, with explicit denominators and no fabricated success metrics. All three tools are review-only.

### Ashby discovery
CareerPilot supports `ashby:company` through the documented public job postings endpoint (https://developers.ashbyhq.com/docs/public-job-posting-api). Only explicitly listed jobs and HTTPS Ashby application links are accepted. Company seeds are unverified until scans succeed. Ashby applications use official form handoff; no undocumented submission endpoints are used.

### Live Calendar diagnostic
Interviews → Test Calendar connection creates, verifies and removes one private, transparent diagnostic event, without guests or notifications, only after explicit approval. An uncertain outcome blocks repeated creation; Cleanup test event can reconcile the stored diagnostic ID. This test runs against your connected calendar only when you click it; CI mocks provider calls.

## v1.2 zero-additional-API-cost workflow
Today → Scan & prepare today’s review queue combines live public board discovery with review-only preparation. Agent Studio → Download tailored DOCX draft reformats the extracted original resume text in order and bolds relevant skill keywords. No new candidate facts, external document service, paid model or external submission is used. Extracted PDF text and document layout may need manual correction. Local operation requires your machine to remain on for scheduled scans; private cloud deployment is not activated. GitHub Actions usage is subject to your account's included minutes and spending settings.

## v1.3 zero-cost application assistance
See [zero-cost alternatives](deploy/ZERO_COST.md) for optional browser-assisted contact field filling, manual job portal handoffs, separate Windows installations and private self-hosting. No paid service or public deployment is activated. Run `node browser-assistant/test.js` and `python -m pytest -q` locally for validation.

## v1.4 local AI evidence selection
Optional local Ollama ranks original evidence lines by returning only validated unique indices; invalid or unavailable responses fall back to deterministic keyword relevance. No generated experience or new resume claims enter the result. The app uses a loopback-only model endpoint with proxy bypass and no redirects. Install a local model separately if desired; use the deterministic fallback without a model.

Browser assistant supports explicitly supplied given/family names (no name guessing), skips prefilled fields, and binds query-based Greenhouse identifiers to the copied official listing. Node tests simulate form field selection, preview, no overwrite and target mismatch. The extension never submits.

## v1.5 private access and voice rehearsal
For optional password protection of one private instance, run `python private_auth.py secrets/owner.auth.json`, then set `CAREERPILOT_AUTH_FILE` to that file before starting. Uses scrypt password hashing; access fails closed if the file is missing/invalid. Keep access on loopback/SSH only, never public HTTP. This is not multi-tenant SaaS. Private voice rehearsal uses only local browser speech voices and temporary in-memory microphone recordings; playback/discard and a three-minute limit are provided. No online transcription, LLM audio scoring, or recording upload.

### Local verification and authenticated self-hosting
See [free private deployment](deploy/FREE_PRIVATE_HOST.md). The optional compose.private-auth.yaml override mounts a separately generated password hash file for the owner. Run verify-local.ps1 to perform Python/Node checks without GitHub runners; add -Browser for Chromium. Neither a public cloud instance nor multi-tenant service is provisioned. Full v1.5 tests must be executed locally or with owner-approved CI budget.

## v1.6 title-first matching
Technical-only title filtering defaults on in the personal workspace (toggle off for other careers). Target roles accept comma-separated alternatives and explicit title-family aliases. Generic seniority tokens no longer suffice for specific role searches. India and common Indian city aliases are supported without treating globally remote listings as India-eligible. Old saved applications are retained; readiness rechecks current fit. Changing only scheduling preferences no longer invalidates the latest job list.

### Company-wide recruiter discovery
Recruiters → Research matched company career boards checks up to six current high-scoring companies via their public ATS feeds. Only role-based addresses accompanied by an explicit general hiring inquiry invitation are proposed. Contact research provides official public board links and a manual web-search handoff. It does not crawl arbitrary company sites, guess personal email addresses, or contact recruiters automatically. Other jobs' role-specific application instructions are not treated as permission for unrelated outreach.

Applications → Review unsuitable saved jobs displays current preference conflicts and allows explicit selection to mark only unsubmitted, receipt-free saved jobs `Not a fit`. Historical records remain and unsent introduction drafts are cancelled. Applied or attempted jobs are excluded. This is a local state change only.

## v1.7 scheduler reliability
Today → Check scheduler status displays scheduled scan settings, last scan outcome, board response counts and scheduled Gmail reply-check outcomes. Failed scans retry no more often than every 15 minutes; failed reply polling is bounded to hourly attempts, independently of job scanning. No automated sending/submission occurs. All-board failure does not generate a new shortlist; historical application records remain. Full local regression tests are required for this release.
