# CareerPilot AI · MVP v0.1

A local career workspace for **Manas** (`23ev3016-byte`). Working name; trademark/domain availability not checked.

## Run locally

Requires Python 3.10+. Clone this private repository while authenticated.

```sh
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000.

## Implemented

- PDF/DOCX/TXT resume parsing and editable dictionary-based skill detection (not an LLM).
- Live public Greenhouse and Lever board API integrations; employer board identifiers must be supplied. Errors are visible; no fabricated listings. Example boards may be unavailable.
- Explainable heuristic matching, role/location filtering, official application links.
- Manual application tracking in browser localStorage, JSON export and deletion.
- Introduction and follow-up drafts using user-provided evidence; no automatic sending or submission.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Provider tests use mocked responses; live availability requires network verification.

## Privacy and boundaries

Local single-user prototype only. Do not expose publicly before implementing authentication, user isolation, rate limits, OAuth and production security review. Resume text is not persisted by the server. Skills and name remain in page memory; tracker is browser-local. Scanned PDF OCR is not supported. No CAPTCHA bypass, unsolicited bulk messaging or unauthorized submission.

## Roadmap

1. Authenticated accounts, persistent job database, saved preferences and scheduled discovery.
2. Evidence-based resume tailoring, eligibility checks, salary filters, company intelligence.
3. Gmail OAuth with read-only first, opt-in drafts, individual approval, reply detection, verified professional contact sources and opt-out handling.
4. Application workflow using provider-approved integrations, approval queue, receipts and manual fallback.
5. Calendar OAuth, interview scheduling and strategy analytics.

API references: [Greenhouse Job Board](https://docs.greenhouse.io/job-board), [Lever Postings](https://github.com/lever/postings-api).
