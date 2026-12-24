# Next work

1. Preserve unsaved edits across refreshes and large pipeline searches. Measure historical SQLite growth and introduce server-side paging without dropping exports.
2. Gather a separate consented evaluation set across engineering families and regions. Validate title exceptions, stale listings, compensation and cross-provider duplicates before expanding automation.
3. Design encrypted opt-in retention for resume versions and coaching history, with explicit expiry and erasure. Keep user-approved evidence as the only source of claims.
4. Extend durable task checkpoints and local notifications. Keep every outbound action outside retry loops.
5. Test Windows, macOS, keyboard-only and assistive technology journeys. Require separate authorization for any live message, calendar or application test.

6. Consolidation acceptance gate: rerun the full test suite and new discovery filters on careerpilot-v18-review; inspect final screenshots, verify backup/restore with a synthetic upgrade, and review PR #2 without merging automatically.

7. Validate optional encrypted library in isolated tests and native OS; add version comparison directly from retained text only after verifying retention and migration. Continue advanced longitudinal coaching using opt-in records.

8. Scan checkpoint recovery is implemented for public discovery only; exact resumable multi-agent graph and durable notification delivery remain open. Test interrupted attempts and stale-result preparation gate before release.

9. Unsaved pipeline edits survive same-tab renders; server-side paging, cross-session draft storage and more thorough conflict and accessibility checks remain open. Do not persist private draft text in browser localStorage.

10. Application list now uses server-side bounded pages, but full initial snapshot and offset paging under concurrent writes remain limitations; move dashboard summaries/choices to independent endpoints after full integration testing.

11. Product acceptance priority: one guided onboarding (resume, target role/JD, location, eligibility and approved outreach preferences), verified current sources, reviewable opportunities with source and deadline, grounded application packs, deduplicated approved contact queue, receipt/reply tracking and pause/revoke. Gmail OAuth is not blanket permission to send unsolicited mail; require explicit scoped approval and conservative limits. Prove successful end-to-end journeys with consented beta users and measured qualified reply rates. Permanent hosting, broad authorized coverage and independent evaluation remain unresolved.

12. Competitive launch gate: test first-user onboarding, measure time to first eligible shortlist, verify current source coverage and deadlines, add scoped reviewed outreach queue with recipient/message approval, measure qualified replies with consent, validate independent matching data, and build secure per-user deployment. No guaranteed job or reply, mass unsolicited messaging or claimed universal portal auto-submit.

13. Competitive roadmap: source health/coverage, user-confirmed screening answers, deadline/eligibility evidence, role-specific evaluation, approved outreach and receipt tracking, per-user isolated accounts and deployment. See docs/COMPETITIVE_STRATEGY.md. Independent real-world validation and full branch tests remain mandatory.

14. JD preference ranking implemented as bounded deterministic skill overlap, not semantic embedding matching. Evaluate against independent human-reviewed listings before expanding to semantic models.

15. Local isolated beta provisioning added. Next: executable two-process integration checks, tenant-aware database/service refactor, OAuth consent and per-account lifecycle, independent security assessment before public launch.

16. Two-process integration test added; run full checkout before accepting local beta isolation. Continue shared catalogue, tenant-scoped services and account lifecycle without exposing the private instance server publicly.

17. Outreach preflight and receipt guard added. Next: verify source invitations and opt-in outreach journey with consent, and bind account identity through all concurrent token operations before public deployment.

18. Reusable career facts memory added with explicit consent, bounded retention and manual restore. No automated screening attestations or submission.

19. Optional shared public-response cache added. Next: concurrent load measurement and genuine central catalogue with tenant-aware services. No guarantee of real-world source coverage or cross-process single-flight.

20. Invited accounts implemented for a loopback beta (docs/ACCOUNTS.md). Before any remote tester: TLS and a trusted-proxy host setting with Secure cookies, verified email, off-machine backups of data and master key, and an independent security review. Before more than one server process: PostgreSQL with row-level security and a durable job queue.

21. Matching next: collect listings labelled by someone other than the developer, then add required versus preferred skills and compare BM25 and a small local embedding model against the current rules. Adopt only what improves the labelled result.

22. HTTPS origin, email verification and backups are implemented (docs/ACCOUNTS.md). A persistent host and daily backups are in place (docs/DEPLOYMENT.md). Remaining before remote testers with real data: one live SMTP test, a practised restore, off-server backups, privacy notice and terms, and an independent security review.
