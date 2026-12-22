# Local isolated beta instances (not public SaaS)

Use the existing virtual environment with requirements-dev.txt. Create one instance per consenting tester and run each in its own process on a unique loopback port. Example:

```powershell
.\.venv\Scripts\python.exe scripts/beta_instance.py create alice --port 8101
.\.venv\Scripts\python.exe scripts/beta_instance.py run alice
```

Open http://127.0.0.1:8101/workspace and enter the chosen username/password. For a second tester use a separate terminal and a different ID/port. Storage defaults to the current OS user's home/.careerpilot-beta, outside source control. Existing local database is untouched. Protect this directory with owner-only filesystem permissions (Windows ACLs must be set/verified separately). This process isolation is not an OS security boundary between people who share an OS account. Do not expose ports via tunnels, public proxy or internet. Google credentials are deliberately not inherited: no live mail/calendar integration in these instances. Each instance has separate database, password hash, vault and library keys. Stop with Ctrl+C. Existing records are never overwritten by create. This is a foundation for isolation testing, not signup, public hosting or production tenant isolation. No paid resources required.

Run `python -m pytest -q tests/test_beta_instance.py tests/test_beta_two_process.py` from the repository. The second test launches temporary local servers with fake credentials/data and no provider calls, checks isolation, and terminates both processes. It is not a public-tenant penetration test.

## Optional public job catalogue
Use `run alice --shared-catalogue` and `run bob --shared-catalogue` for a shared, bounded public ATS response cache across trusted local processes. No candidate fields, ranking or credentials are stored in it. Each response has its original retrieval timestamp, expires for reuse after five minutes, and failures do not serve expired data. Simultaneous cache misses may still cause duplicate provider calls. Keep the shared directory operator-controlled; it is not safe against malicious local filesystem writers. Live application checks bypass the cache. Remove the optional public cache directory after stopping all instances if desired; workspace deletion does not delete the shared public cache. Logical size bounds do not guarantee SQLite file shrinkage.
