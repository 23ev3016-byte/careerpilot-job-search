# Public demo

A free, link-only demonstration for a resume or portfolio. Each visitor clicks one button and gets a separate temporary workspace with invented records. There is no sign-up, email, Google connection or scheduled work. Workspaces are erased after about two hours, and whenever the host restarts.

## Run locally

```powershell
.\.venv\Scripts\python.exe scripts/demo_server.py
```

Open http://127.0.0.1:8004. The server creates its own temporary folder and key and ignores any CareerPilot or Google settings in the environment, so it cannot reach a real workspace.

Live at https://careerpilot-demo-13-205-29-113.sslip.io since 24 December 2026 ([deployment](DEPLOYMENT.md)). The earlier Render copy at careerpilot-ai-demo.onrender.com returned 502 errors that day.

## Deploy on Render (free plan)

1. Sign in at https://dashboard.render.com with GitHub and allow access to the CareerPilot-AI repository only.
2. Choose **New → Blueprint**, select the repository, and select the branch `careerpilot-v18-review`. Render reads `render.yaml`.
3. Check that the plan shown is **Free**, then apply. Cancel if anything other than Free is shown.
4. Open the service's `onrender.com` address and click **Open the live demo**.

Automatic deploys are off. Use **Manual Deploy** after pushing changes you want public.

What to expect on the free plan, from Render's documentation on 23 December 2026: 512 MB memory, sleep after 15 minutes without visitors, about a minute to wake, 750 hours a month, and no permanent disk. The demo peaked at 73 MB during a scan on Windows. Outgoing SMTP ports are blocked and storage is temporary, so do not use this plan for real accounts.

## Limits

40 workspaces at once, 20 new ones a minute, 150 requests a minute and 10 MB each. Scans are restricted to the small public boards listed in `demo.py`. Visitors can still type or upload personal information despite the notice; it stays in their own workspace until it is erased.
