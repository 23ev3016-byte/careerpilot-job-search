# Single-user architecture

The browser loads workspace.html and deferred scripts. workspace.js owns API calls and existing forms. advanced.js binds evidence and reply controls. desk.js builds navigation, filters, stages, charts, study tasks and the rule-based assistant. All share one workspace snapshot. Text from providers is rendered through DOM text nodes. Only theme, saved filter and study checks persist in browser storage in the new interface.

Uvicorn serves workspace:app. app.py provides public ATS adapters and parsing. workspace.py supplies the guard, settings, worker, SQLite access and approval gates. discovery.py and workflow.py shortlist the current IDs and prepare drafts. forms.py fetches bounded public metadata. advanced.py and intelligence.py handle job evidence, application packs and provider actions. coach.py reads interview and rolling activity records.

A scan acquires a process lock, snapshots settings, batches up to eight boards, checks cancellation, filters and ranks, then commits at most 100 IDs after checking profile consistency. Review preparation skips fit warnings and duplicate drafts. The scheduler wakes every minute with a 15-minute failed-scan retry interval and hourly connected reply checks. Approval and uncertain delivery are separate from draft preparation. Do not run multiple workers.

Application stage triggers record new transitions including provider updates. Existing statuses are retained without invented history. Planning data and history cascade on deletion. The UI sends the last update timestamp to catch competing edits. The SQLite copy utility uses the backup API, integrity checks and exclusive creation. No automatic database downgrade is attempted.

## Accounts mode

Optional. The guard in accounts.py authenticates a session and sets the account in tenancy.py; workspace.db() and the shared state objects resolve through it. See [ACCOUNTS.md](ACCOUNTS.md) for the reasoning and limits.
