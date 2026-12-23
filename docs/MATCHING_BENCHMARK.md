# Matching benchmark

**Status, 23 December 2026: listings are ready, human labels are not. There is no result yet.**

The app ranks jobs with rules. BM25 keyword search and local embeddings may or may not do better, so they stay out of the app until labels show a benefit.

## Method

1. `collect` fetches public Greenhouse, Lever and Ashby boards and keeps listings in India: 659 on 23 December 2026, 611 after merging repeated titles.
2. `build` ranks them for one fixed profile, a final-year engineering student, with the rules, BM25, `BAAI/bge-small-en-v1.5` embeddings and a rank fusion of the three. Each also runs with listings that ask for experience moved to the end.
3. It selects 100 listings: 80 taken in turn from the top of every ranking and 20 chosen without the rankings, junior listings first. They are shuffled and shown without scores.
4. A person marks each listing yes, no or unsure.
5. `score` reports precision at 10, nDCG at 10 and average precision, with a 95% bootstrap interval for the change against the rules. It refuses fewer than 50 labels or 5 relevant listings.

```powershell
.\.venv\Scripts\python.exe -m pip install fastembed
.\.venv\Scripts\python.exe scripts/match_benchmark.py collect --out ..\CareerPilot-labels
.\.venv\Scripts\python.exe scripts/match_benchmark.py build --out ..\CareerPilot-labels
.\.venv\Scripts\python.exe scripts/match_benchmark.py score --out ..\CareerPilot-labels --labels labels.json
```

## Limits

- One profile and one labeller. A second labeller would show how much people disagree.
- Metrics cover the 100 selected listings, not every listing collected.
- Embedding took about 0.2 seconds per listing on a laptop, which is too slow for the free demo server.
