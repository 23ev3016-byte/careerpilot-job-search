# CareerPilot AI

A job search workspace for students and early-career engineers. It finds openings on public company job boards, explains why each one does or does not fit, and tracks the application through to interview. Nothing is sent or submitted without the user's approval.

**[Try the live demo](https://careerpilot-demo-13-205-29-113.sslip.io)**: no sign-up, sample data.

![Dashboard with sample data](docs/screenshots/demo-dashboard.png)

## What it does

| Area | Features |
|---|---|
| Find | Live listings from Greenhouse, Lever and Ashby job boards, plus optional Google Jobs results, filtered by role, location, level and salary |
| Understand | A match score with its reasons, missing skills, preferred skills, deadlines and warnings about payment requests |
| Decide | Swipe, arrow keys or buttons to save or skip, with undo |
| Apply | Resume comparison, a tailored DOCX draft that adds no new claims, form preparation and a browser helper that never submits |
| Follow up | Recruiter message drafts sent through Gmail only after approval, reply tracking, interview practice and calendar |
| Protect | A separate database and encryption keys per account, export, deletion and encrypted backups |

<p>
<img src="docs/screenshots/demo-matches.png" alt="Match score with its evidence" width="68%">
<img src="docs/screenshots/demo-swipe.png" alt="Swipe review on a phone" width="25%">
</p>

## How it works

```mermaid
flowchart LR
  B[Browser<br>HTML, CSS, JavaScript] -->|JSON API| F[FastAPI]
  F --> G{Session and<br>account guard}
  G --> M[Matching rules<br>skills, title, level, location]
  G --> D[(SQLite database<br>one per account)]
  M --> C[Shared cache of<br>public listings]
  C --> J[Greenhouse, Lever, Ashby]
  G -->|after approval| E[Gmail and Calendar]
```

- **Matching** uses readable rules, not a trained model. The score is 70% skill overlap and 30% title fit, then adjusted for resume evidence and seniority. "Go live" is not counted as the Go language.
- **Isolation**: every request is tied to one account, and code that has no account fails instead of falling back to shared data.
- **Approval**: sending needs a confirmation for each message. An uncertain send is never retried automatically.

More detail: [architecture](docs/ARCHITECTURE.md) and [accounts](docs/ACCOUNTS.md).

## Run it

Python 3.12 or newer. In PowerShell:

```powershell
git clone https://github.com/23ev3016-byte/CareerPilot.git
cd CareerPilot
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn workspace:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open http://127.0.0.1:8000/workspace. On macOS or Linux use `python3` and `.venv/bin/python`. Gmail and Calendar are optional and need [your own Google client](docs/REFERENCE.md#optional-google-integration).

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

The suite includes attempts by one account to read or change another account's data. Three browser journeys cover the main workspace, accounts and the demo. Results and gaps are in [TESTING.md](TESTING.md).

## Limits

- LinkedIn, Naukri and Internshala are not covered, because they offer no open listing feed.
- Applications are not submitted automatically.
- Match quality has been measured with one student's labels only. On 50 fresh listings labelled after the rules were frozen, the early-career settings showed 23 of the 32 relevant listings and none of the unsuitable ones. The sample is small, and one eligibility rule was added afterwards. See the [benchmark](docs/MATCHING_BENCHMARK.md).
- The public site is a demo. Real accounts are by invitation only until an independent security review is done.

## Documents

[User guide](docs/USER.md) · [Install and backup](docs/INSTALL.md) · [Demo](docs/DEMO.md) · [Deployment](docs/DEPLOYMENT.md) · [Security](SECURITY.md) · [Competitor research](docs/COMPETITIVE_STRATEGY.md) · [Roadmap](ROADMAP.md) · [Older reference](docs/REFERENCE.md)

Built by Manas Mishra.
