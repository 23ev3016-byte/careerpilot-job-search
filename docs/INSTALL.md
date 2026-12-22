# Private installation

Use Python 3.11 or 3.12 on a trusted single-user machine. From this repository on Linux or macOS run

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn workspace:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

On Windows run start-windows.ps1 or use the PowerShell commands in the README. Open http://127.0.0.1:8000/workspace. Google and Ollama are optional. Local features work without API keys. Use requirements-cloud.txt for the encrypted server vault. Upgrade existing private vault environments before use.

## Recovery and migration

Stop the server. Identify the actual CAREERPILOT_DB path, especially for the Windows personal launcher. With the default database, run the following from the repository using the installed Python interpreter. Use a private directory outside this repository for the backup.

```sh
python scripts/snapshot.py data/workspace.sqlite3 ../career-backup.sqlite3
python scripts/snapshot.py ../career-backup.sqlite3 data/restored.sqlite3
```

Both destinations must be new files. Set CAREERPILOT_DB to the absolute restored path before starting the server. Check the record counts and scheduled settings before reconnecting Google. Retain the old database until verified. To roll back, stop the service and select the original file. Only restore trusted snapshots. The copy contains private data in plaintext and excludes vault secrets and browser preferences. Use encrypted storage. Never commit a backup.
