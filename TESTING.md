# Verification record

Executed on Linux in Codex Cloud with Python 3.12, system Chromium, Node and Docker. Use a fresh virtual environment without real credentials. In a POSIX shell from the repository root run

```sh
python -m pip install -r requirements-dev.txt playwright
python -m pytest -q
python -m pip check
PYTHONPATH=. python tests/test_ranking_labels.py
node browser-assistant/test.js
for f in static/*.js browser-assistant/*.js; do node --check "$f" || exit 1; done
CHROMIUM=/usr/bin/chromium python scripts/browser_smoke.py
```

For bundled Chromium, install with python -m playwright install chromium and omit CHROMIUM. CAPTURE=1 regenerates the redesigned screenshots and runs the synthetic rendering stress check. No actual applications or mail were sent.

- Base 055c328 passed 67 tests. Final run passed 76 with five FastAPI lifespan and TestClient deprecation warnings. Extension simulation, JavaScript syntax and pip check passed.
- Chromium checked 15 routes at 1440, 820 and 390 pixels wide by 900 high, profile upload, mocked scan, queue, stage and notes, resume comparison, local assistant, theme, analytics and disabled Google test. A viewport transition race was fixed by waiting for the menu state. Three consecutive repeat runs passed. This covers selected journeys and basic accessibility signals, not every control, contrast combination, screen reader or browser.
- Docker built with a trusted build CA. A network-disabled, read-only container with temporary writable /data and /tmp passed UID 10001, root dashboard and empty workspace API checks. The first builds exposed certificate and file-permission problems. No production volume was mounted.
- pip-audit against the frozen development environment including transitive packages reported no known advisories after the vault dependency upgrade. This is a point-in-time Linux result. Windows-only dependencies and the base OS were not audited.
- A public Greenhouse response for GitLab was nonempty during the check. Board availability changes. No listing was imported into personal storage. Other test records and all screenshots are synthetic.

## Matching evaluation

The hand-labelled fixture in tests/test_ranking_labels.py contains 16 synthetic title, description and location combinations for a software engineer in India with Python and SQL. Seven were marked relevant for review. Rank acceptance defines a positive, with descending score and stable fixture order for ties. Precision, recall and precision at five went from 0.667, 0.857 and 0.8 to 1.0, 1.0 and 1.0 after title rule changes. This small development set informed the changes. It measures neither generalization nor real hiring outcomes. The separate evidence and fee test checks the post-ranking stage.

## Performance

In Chromium at 1440 pixels, a mocked scan result was duplicated to 500 IDs. Five synchronous render calls included forced layout. Baseline times in milliseconds were 69.5, 76.1, 98.9, 80.8 and 105.9. With pages of ten, a repeat measured 12.8, 16.3, 14.6, 14.8 and 11.9. Median moved from 80.8 to 14.6 ms. This exceeds the normal top-100 shortlist and excludes provider latency. Review queries now fetch current IDs directly. The initial snapshot still loads historical jobs and the pipeline builds all matching cards. Large history, memory growth and real network latency need additional measurement.

## Screenshots

| View | Desktop | Tablet | Mobile |
| --- | --- | --- | --- |
| before | [1440](docs/screenshots/before-1440.png) | [820](docs/screenshots/before-820.png) | [390](docs/screenshots/before-390.png) |
| dashboard | [1440](docs/screenshots/dashboard-1440.png) | [820](docs/screenshots/dashboard-820.png) | [390](docs/screenshots/dashboard-390.png) |
| discover | [1440](docs/screenshots/discover-1440.png) | [820](docs/screenshots/discover-820.png) | [390](docs/screenshots/discover-390.png) |
| applications | [1440](docs/screenshots/applications-1440.png) | [820](docs/screenshots/applications-820.png) | [390](docs/screenshots/applications-390.png) |
| profile | [1440](docs/screenshots/profile-1440.png) | [820](docs/screenshots/profile-820.png) | [390](docs/screenshots/profile-390.png) |
| practice | [1440](docs/screenshots/practice-1440.png) | [820](docs/screenshots/practice-820.png) | [390](docs/screenshots/practice-390.png) |

## Consolidated review branch
The preceding results belong to Codex commit 161d0ecbb6cb1347142a97ee11765dc6dec1d591. After consolidation, JavaScript parsing and nine pure filter assertions passed in the connector JavaScript environment; the new Node test is scripts/test-desk-filters.js. Three saved dashboard images (1440, 820 and 390) were visually inspected. The changed Chromium suite and full Python/Docker tests must be rerun on this branch. On Windows use verify-local.ps1 -Browser. On Linux use the commands above plus node scripts/test-desk-filters.js. Saved filter format accepts legacy two-element arrays.

Private library regression test added: tests/test_private_library.py. Verify consent, encryption, exact text download, expiry, locked-key deletion and practice records. Not executed in this connector session.

New recovery tests: tests/test_scan_recovery.py (retained matches, gated preparation, interrupted attempt detection and scheduled retry). Not yet executed on consolidated branch.

Pipeline draft preservation and paging: JavaScript syntax and control reference checks performed. Browser test now checks note survives filtering away and back; full browser run pending.

## Targeted test run, 22 December 2026
Six isolated pytest cases passed (four for library_store.py and two for pipeline_page.py, copied exact source modules; fixture database and minimal FastAPI workspace stand-ins). Covered consent, ciphertext, expiry, wrong key, cap, download, deletion, ordered paging, filtering and SQL-like literal input. This is not full-repository integration or a dependency/security certification. Local cryptography 46.0.4 differs from required 51.x. Added full application-page and library capacity regressions for the next actual repository run. Docker missing from this test runtime; fixed missing Dockerfile COPY entries for both imported modules. Full Python, Chromium and Docker rerun remain release blockers.

## Additional role-family development checks
Local Python execution of extracted title_fit rules on 44 authored cases: baseline 29/44 correct, revised 44/44 correct. These examples informed the rule changes; do not report this as out-of-sample accuracy. Added tests/test_role_family_development.py for full suite. No claim about eligibility, hiring outcomes, or independent real-world precision.

Guided setup: JS syntax and four pure literal comparison checks passed (C++, C#, duplicate terms, case-insensitive matches, word boundaries). Full resume-to-scan and mobile onboarding browser journey pending.

The browser smoke test now uses guided setup, a user-selected fixture board, JD comparison and Save & find rather than separate Save and Scan. Added regression steps; not executed in this session.

Deadline and seniority cases added in tests/test_opportunity_deadlines.py; no Python suite execution claimed for this change. JS syntax and literal ID checks performed. Re-run browser smoke and filter tests, then validate explicit deadlines against a consented live listing sample.

Added tests/test_target_priority.py for profile validation and priority/score separation. Connector executed four targeted JavaScript sorting/filter checks (JD priority, flagged-last, score threshold, no target). Full Python/browser tests not executed for this commit.

Added tests/test_source_health.py. Distinguishes a responding source with zero eligible returned results from a failed source. No provider coverage or uptime guarantee. JS syntax checked; Python suite pending.

Local instance provisioning tests in tests/test_beta_instance.py; require actual Python execution. Separate process runtime integration and Windows ACL verification pending.

2026-12-23: 2 provisioning tests passed in local pytest against exact copied Git blobs (527c4d4, a58f37c, 3f96da6). Covers separate paths/keys, credential rejection, no OAuth inheritance, unsafe names, ports and missing keys. New tests/test_beta_two_process.py is a genuine two-server integration test to run on complete checkout; not executed here.

Outreach regression additions: test_outreach_preflight_never_sends and test_missing_receipt_is_uncertain. No live Gmail calls. Full Python execution pending; changed JavaScript parses successfully.

Added tests/test_answer_memory.py for consent, unsupported fields, ciphertext, expiry, deletion and full workspace clear. JS syntax/ID checks passed; full checkout execution pending.

Added tests/test_public_catalogue.py for cache reuse, projection, expiry, failures, empty responses and refusing unrelated database schemas. JS parsing passed; full execution pending.

Public catalogue module blob dfac03f1498605ec3baf59897c07cc4e1ab548c6; expanded test blob fa7a6cc24e715ed45e25393e193989e5a0a464ca: 4 pytest cases passed on local copies, no live provider calls. Includes independent subprocess reuse and eviction. Source-health cached timestamp and reserved instance ID tests added but full suite not executed. No Windows runtime test claim.

## Complete branch run — 23 December 2026, Windows 11, Python 3.15.2
First full execution of careerpilot-v18-review. This supersedes the "pending" and "not executed" notes above, except Docker and macOS.

- Commit fe75d14 before changes: 143 backend tests, extension simulation, 9 filter assertions, JavaScript syntax and the Chromium smoke test passed through verify-local.ps1 -Browser.
- With invited accounts: 168 backend tests, the same JavaScript checks, the Chromium smoke test and the new scripts/browser_accounts.py passed. All providers were mocked or offline. No email or application was sent.
- tests/test_accounts.py requests every registered route without a session, and reads every GET route as a second account while looking for the first account's data.
- Isolation tests were checked by breaking the code in throwaway copies: shared database, shared tokens, shared keys, default fallback, unbound worker thread, no stale-tab check. Each was caught. A seventh change (ignoring account status on an existing session) was not caught at first; a test was added.
- Browser tests now wait on page content. wait_for_function polls with eval, which the content security policy blocks, so it passed only when the first poll succeeded.

Independent shards can run at the same time: tests/test_accounts.py with tests/test_beta_two_process.py, the remaining pytest files, and each browser script. Docker is not installed on this machine; the changed Dockerfile has not been built.

## Skill detection measurement — 23 December 2026
Input: 2,979 listings fetched once from 12 public employer boards (Greenhouse, Lever, Ashby). The listings are not stored in the repository.

- Before: any-case matching found "Go" in 1,094 listings and "Excel" in 837. The change removed Go from 711 and Excel from 759, and altered the skill list of 1,421 listings (48%).
- Precision: 90 detected contexts (30 each for Go, Excel, React), drawn at random after the last rule change, were read by the developer. All 90 were correct. Among 28 capitalised contexts that were rejected, one was wrong ("Go-lang") and is now an alias. This was one reader who also wrote the rules, not an independent evaluation, and it covers only these three names.
- Speed: 2.3 ms per listing, previously 17 ms.
- Effect on ranking is smaller. For a sample software profile in India, 6 of 28 candidate scores changed and the top 20 stayed the same. For a data profile, 8 of 25 changed and 19 of the top 20 stayed. The main benefit is correct skill-gap lists.
- Complete run after this change: 204 backend tests, JavaScript checks and both Chromium journeys passed on Windows.

## Public access run — 23 December 2026
224 backend tests (178 general, 26 accounts and two-process, 20 public access), JavaScript checks and three Chromium journeys (main, accounts, demo) on Windows with Python 3.15. tests/test_public.py starts a real TLS server with a generated certificate; SMTP is simulated. The demo server also ran on Python 3.12 with only requirements-cloud.txt and Render's environment variables: a real scan of four public boards took 3.3 seconds and peak memory was 73 MB. Not tested: Render itself, a real SMTP server, a real proxy, Docker.

## Listing quality measurement — 23 December 2026
In the 2,979 sampled listings, 1,552 (52%) contain a preferred or nice-to-have section, and 201 rows repeat another row with the same company, title and description. The developer read about 45 optional-skill decisions. Most looked right, though some short extracts did not show enough context to be sure. One wrong pattern (a single "Nice to have:" item treated as a whole section) was fixed and has a regression test. No precision figure is claimed.

pip-audit on requirements-cloud.txt found one advisory, in pypdf, before the upgrade.

Finished: 237 backend tests (191 general, 26 accounts and two-process, 20 public access), JavaScript checks and three Chromium journeys passed on Windows with Python 3.15; 107 of the backend tests, the ones closest to these changes, also passed on Python 3.12. The demo journey first failed on a test race when the window narrows; after adding a wait it passed three times in a row.

### Live demo on Render, 23 December 2026

Checked https://careerpilot-ai-demo.onrender.com (`5dec4cb`) in Chromium: health and security headers, demo entry, seven pages at 390 pixels without horizontal overflow, and no page errors. A public scan of four boards fetched 65 listings in about 8 seconds without board errors. A second visitor had a separate session and unchanged results. Admin and export routes returned 403, and the API returned 401 without a session. Wake time after sleep and load from many visitors were not measured.

### Swipe review, 23 December 2026

240 backend tests (194 general, 26 accounts and two-process, 20 public access), JavaScript checks and three Chromium journeys passed on Windows. The demo journey covers mouse drag, a short drag that does nothing, arrow key, buttons, undo of both directions, reload and restore. A separate check on an emulated Pixel 5 confirmed that a horizontal touch saves and a vertical touch scrolls. No physical phone or Safari was tested.


### Matching benchmark tooling, 23 December 2026

244 backend tests (198 general, 26 accounts and two-process, 20 public access), JavaScript checks and three Chromium journeys passed on Windows. The rankings ran on 611 public listings with local embeddings, and the labelling page was checked in Chromium. No human labels exist yet, so there is no quality result.

## AWS deployment, 24 December 2026
The Python suite passed on Windows (244 tests). Against the live sites: the demo swipe journey passed in Chromium without page errors, and a scan of four public boards fetched 65 listings in 2.9 seconds without board errors. With a throwaway account on the accounts site, a wrong invitation returned 403, registration and sign-in worked, a wrong password returned 401, a foreign origin returned 403, and deletion removed the account and its files. Application ports were not reachable from outside. One backup was written and verified with no accounts in it. Load from many visitors and restore on the server were not tested.
