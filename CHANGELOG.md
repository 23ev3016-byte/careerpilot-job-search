# v1.8 development candidate

- Replaced the operations navigation with a grouped dashboard. Preserved the old tracker at /classic.
- Added application planning, transition history, evidence-aware ranking, review warnings, cancelled scans, resume comparison, structured practice and activity reports.
- Strengthened DOCX validation, model grounding, private authentication and dependency hygiene. Added a non-overwriting database recovery tool.
- SQLite tables and triggers are additive. Earlier stages cannot be reconstructed. Back up before upgrade. Review TESTING.md and PROGRESS.md before release.
- Added opt-in invited accounts with a separate database, keys and Google session per account (docs/ACCOUNTS.md). Single-user mode is unchanged.
- Fixed everyday words such as "go" and "excel" being counted as required skills, and added common skill aliases.
- Added HTTPS origin support, email verification, encrypted backup and restore for accounts, and a public demo with sample data (docs/DEMO.md).
- Upgraded pypdf for a security fix, separated preferred skills, merged repeated listings and corrected resume bolding.
- Added swipe review in Discover: save or skip listings by swipe, arrow key or button, with undo and restore.
- Deployed the demo and invited accounts to AWS, with daily encrypted backups (docs/DEPLOYMENT.md).
- Added a labelled matching benchmark for the rules, BM25 and local embeddings (docs/MATCHING_BENCHMARK.md), and a shorter README. Earlier text moved to docs/REFERENCE.md.
- Fixed experience ranges that were missed, listed senior roles last for early-career users, and included internships in related technical fields, after the first labelled benchmark.
- Added 91 company boards checked for openings in India, and roles asking for 0 to 2 years now count as entry level when the title gives no level.
- Added optional Google Jobs listings through SerpApi, off by default, with search limits, a 20 hour cache and warnings for lesser-known sites (docs/GOOGLE_JOBS.md).
- Roles that ask for one more year than stated, and graduate programmes with a general title, are listed lower with a Check eligibility note instead of being hidden.
- Added Prepare & apply: resume draft, skill comparison, cover note, apply link and record in one window. The user still submits the application.
- Resume drafts keep headings, bullets, joined lines, right-aligned dates and links from PDF and Word files. If any character would be lost, the plain draft is used.
- Added a privacy notice, a sign-in limit per network address, checked backup copies to another computer, and private server settings for Google and email verification.
