# Development checkpoint

Base 055c328 on main. Inventory includes FastAPI and SQLite, three public ATS adapters, gated Google operations, local evidence/ranking, coaching, optional extension, private deployment and Chromium smoke tests.

Priority order
1. Record baseline and capture the workspace with a temporary database.
2. Preserve existing status writes and receipts while adding notes, reminders and history. Harden document parsing and scan recovery.
3. Replace dense workspace navigation and unbounded card rendering. Expose genuine actions and explain metrics.
4. Exercise isolated browser journeys, document scope, risks and measurements and submit for review.

## Review checklist

| Milestones | Delivered and verified scope | Remaining scope |
| --- | --- | --- |
| 1–3 | Sidebar, 15 grouped sections, two themes, responsive layout, actionable dashboard | Wider keyboard, screen reader and visual regression coverage |
| 4–5 | Three adapters, GitLab board shortcut, local filter, experience levels, evidence bonus, fee warnings and labelled evaluation | Additional authorized providers, cross-source identity resolution, broad held-out evaluation and semantic ranking |
| 6 | Existing PDF, DOCX and text extraction, two-file keyword comparison, grounded pack, DOCX download | Persistent version library, native PDF generation and OCR |
| 7 | Grouped stages, notes, deadlines, receipts, history, duplicate and stale-write guards, assisted forms | Full drag-and-drop, comprehensive stale listing validation |
| 8 | Source-based contacts, review-only outreach, opt-outs and reply checks retained | Live inbox verification and richer public contact coverage |
| 9–10 | Job questions, session STAR checks and attempts, local audio, skill-based weekly exercises | Longitudinal coaching, objective answer quality and multiweek planning |
| 11–13 | Existing worker and approval gates, batch cancellation, activity history, grounded shortcut routing | Durable resumable task graph, proactive configurable alerts, richer language interpretation |
| 14–15 | Filtered outcomes, rolling JSON, render benchmark and indexed queue selection | Server-side history paging and long-duration load tests |
| 16–17 | Vault upgrade, login throttle, constrained evidence, snapshot recovery, private Docker verification | Independent assessment and native Windows/macOS confirmation |
| 18–20 | Local tests, responsive captures, guides and development commits | Live authorized provider QA, exhaustive interaction and accessibility audit, owner review |

Resume from the branch head. Start with ROADMAP.md and rerun TESTING.md against isolated fixtures. This is a review candidate. No production certification, persistent hosting or merge.

## Consolidation checkpoint — 22 December 2026
The review branch careerpilot-v18-review now adopts the more complete implementation from draft PR #1 at 161d0ecbb6cb1347142a97ee11765dc6dec1d591, with its original test records and screenshots. Previous PR #2 commits remain in history. No changes to main or PR #1. This avoids parallel, conflicting redesigns. The richer workspace includes 15 sections, pipeline history and notes, resume comparison, skill planning, coaching, security and recovery updates.

New changes in the consolidation: restore minimum score and location search in discovery, backwards-compatible saved search filters, a font-independent metric arrow and accessible theme state. Add filter regression assertions and browser coverage. JavaScript syntax, literal HTML control references and nine filter assertions passed in the connector execution environment. Python regression, full Chromium and Docker verification were previously reported for the imported commit only; rerun for the final branch before merging. The connector does not provide an executable private checkout. The remaining work in ROADMAP.md still applies. No live emails, applications or deployment.

## Private library milestone
Implemented opt-in encrypted extracted resume versions and persistent structure-only interview practice checks; bounded retention and 40-record cap; individual deletion and workspace clear integration. No raw resume binaries, recorded answers or audio stored. Added regression tests; JS syntax checked in connector, Python/API/browser execution pending. Requires a separately configured local key file and cryptography; no key provisioned or personal data saved.

## Scan recovery milestone
Persist attempt status and processed-board count at each batch. Preserve the previous shortlist when all providers fail and block automated preparation/shortlisting from failed, cancelled or interrupted attempts. Scheduled recovery restarts an interrupted scan from the beginning within existing retry bounds; it does not resume an exact batch or send externally. Prevent clearing the workspace while scanning. Private library expiry maintenance runs even with scheduled discovery off. Regression tests added; Python and Chromium execution pending.

## Pipeline usability milestone
Application cards now retain unsaved stage/receipt/deadline/note changes in memory across renders and filters, with original revision conflict checks, explicit discard and close-tab warning. Application list pages are capped at 12 rendered cards. No browser persistent storage for unsaved notes. Snapshot API still returns all history; server-side pagination remains open. Added a Chromium regression step; execution pending. Retained failed-scan matches are identified separately in dashboard metrics.

## Bounded pipeline API and packaging checkpoint
Fixed Docker source copy to include both new server modules; added query-bound application pages (12 default, 50 maximum), deterministic ordering, location/stage filters, page-level history and revision-compatible editing. UI uses the paged endpoint with stale-response suppression. Existing full snapshot remains for other pages/metrics/exports, so initial transfer and history scaling are not resolved. Added heading focus indicator. In this session, 4 targeted encrypted-library and 2 paged-query tests passed using copied exact route modules with an isolated SQLite/FastAPI fixture, not the full repository. The local cryptography version was 46.0.4, not the declared review dependency 51.x. New integrated tests need the actual branch runner. Docker executable absent and private clone DNS blocked in this runtime; no container run claimed.

## Role matching development benchmark
44 synthetic title/target pairs covering chip, embedded, electrical, software, cloud, security, data and AI. Extracted existing Python title rules: 20 TP, 5 FP, 10 FN, 9 TN. After rule corrections: 30 TP, 0 FP, 0 FN, 14 TN on the same development cases. Rules now recognize specialized technical families without requiring Engineer in the title, avoid generic systems engineer/cloud overlap and block explicitly sales/store roles in technical-only mode. Firmware-only titles do not match a software-only target unless software is explicit; choose embedded as another target to include them. These are authored synthetic development cases, not independent evidence or a live recruiting benchmark. Added parameterized regression cases; full branch execution still pending.

## Competitive product onboarding milestone
Guided candidate setup, resume-skill review, role/source progress, bounded starter boards when no sources exist, and Save & find using existing scanner. Optional transient literal JD skill comparison. Existing profile and manual settings retained; no inferred skills added. Scheduling and Gmail permissions remain explicit. JavaScript syntax, control ID check and four pure comparison cases passed; browser integration pending.

## Competitive eligibility and deadline milestone
Made seniority, experience and graduation preferences visible in candidate setup. Explicit deadline evidence (unambiguous ISO or named-month dates), ambiguity and past-date review flags, dynamic recheck in fit warnings; conservative one-day timezone allowance. Source publication/update timestamps shown distinctly when supplied. Flagged matches sorted behind other results (still reviewable); no automatic queueing of flagged fits. Added synthetic regression tests. JavaScript parsing and literal ID checks passed; Python/Chromium suite not executed for this head.

## JD-driven ranking preferences
Users can explicitly select literal JD overlap from confirmed candidate skills, edit preferred skill names, and save preferences without persisting full JD text. API rejects unconfirmed preferred skills. Target overlap adds at most 15 ranking-only points, separate from the displayed score, and review flags always sort last. Python tests added; JavaScript parsing and four targeted filter checks passed. Full application tests pending for this head.

## Source reliability and consistent review priorities
Added bounded per-configured-board completed-scan diagnostics, response/failure distinction, last successful response, consecutive failures and filtered eligible counts. Accessible collapsible source panel with search. Review preparation and shortlist use the same JD priority ranking; decision brief explicitly gates retained failed scans. Added synthetic source-health regression. JavaScript syntax and literal ID checks passed; full Python/browser execution pending.

## Local isolation foundation
Added separate authenticated loopback instance provisioning, per-instance DB and keys, no inherited OAuth or auto-restore. Existing single-user server unchanged. Unit tests added; not executed yet. This is not public multi-user SaaS or OS-level tenant isolation. No paid services.

Provisioning verification: two pytest cases passed on exact Git blob copies of beta_instance.py, private_auth.py and test_beta_instance.py. Added actual two-process loopback integration regression for auth, same-origin rejection, profile, application notes and encrypted record isolation. Full subprocess test not executed in connector; private repo executable checkout unavailable.

## Outreach readiness and receipt integrity
Added read-only per-draft readiness checking with the same validation used for explicit send approval (revision, opt-out, limits, parent/thread and current introduction fit). Missing Gmail message ID becomes uncertain, never sent, and cannot be automatically retried. No message sent; new mocked regression tests added. JavaScript syntax passed; full Python tests pending.

## Candidate-confirmed reusable career facts
Opt-in encrypted storage of availability, experience, education and HTTPS portfolio only. Explicit replacement, expiry, manual restore into blank fields and deletion from form/privacy settings. No contact details, employer-specific answers, eligibility attestations or consent fields are supported by this feature. Free text must still be reviewed for sensitive content. Existing library key and purge/clear controls reused. JS syntax and HTML IDs checked; Python regressions added but not executed.

## Shared public opportunity catalogue
Optional cross-process SQLite cache for public ATS responses, five-minute TTL, bounded entries, projection excludes candidate data, no stale fallback after errors. Per-candidate ranking remains independent; source dashboard distinguishes cached results and shows original response timestamp. Fresh application checks bypass it. Local beta opt-in only, no default shared data. Added unit tests; JS syntax checked, Python execution pending.

Public catalogue verification: 4 isolated Python pytest cases passed with the exact public_catalogue.py blob and expanded test file, including independent subprocess reuse and entry-count eviction. Windows-compatible explicit connection cleanup added. Reserved the shared cache directory name to avoid collision with instance IDs. Cached source diagnostic regression added, not yet executed with full workspace.

## Invited accounts — 23 December 2026
Added opt-in multi-user mode (accounts.py, tenancy.py, scripts/accounts_admin.py, sign-in and account pages). One database and derived keys per account; process-global Google tokens, OAuth state, locks and scan progress replaced by account-scoped state that raises when no account is in context. Registration by invitation, sessions, recovery codes, password change, export, deletion, admin enable/disable, throttling, per-account limits and isolated background workers. Existing single-user databases can be imported. Single-user mode unchanged. See docs/ACCOUNTS.md for the design and its limits.

This milestone also ran the complete branch for the first time: every test previously listed as pending in this file was executed on Windows and passed. See TESTING.md. Still open: public hosting, verified email, PostgreSQL, Docker execution, independent security review.

## Skill detection — 23 December 2026
Moved skill names to skills.py and fixed a defect that treated everyday words as required skills ("go live", "you excel at"). Go, Excel and React now need the right capitalisation and context. Added aliases (Golang, K8s, Postgres, RESTful APIs and others), applied to both listings and the skills a candidate types. Saved listings keep their old skill lists until the next scan. Measurements are in TESTING.md. Required versus preferred separation, BM25 and embeddings are not started.

## HTTPS, verified email, backups and public demo — 23 December 2026
Accounts mode can answer for one configured HTTPS origin, directly or behind a proxy. Email verification over operator-supplied SMTP, encrypted verified backups with restore, request size limits, and a separate public demo (docs/DEMO.md, render.yaml). The demo has not been deployed by this change: Render needs the owner's sign-in. No live email was sent.

## Listing quality and dependency fix — 23 December 2026
- Upgraded pypdf to 7.x: pip-audit reported CVE-2026-150312 in 6.21.4.
- Skills that a listing words as preferred or a plus are shown separately. This is display only; the match score is unchanged until there are independent labels to judge a change.
- One opening repeated for several cities is shown once with its other locations.
- Resume drafts bold real skill mentions, including aliases, and no longer everyday words such as "go".
- Competitor prices and complaints refreshed with sources (docs/COMPETITIVE_STRATEGY.md).
