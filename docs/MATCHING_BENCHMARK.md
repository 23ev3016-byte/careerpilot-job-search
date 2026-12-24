# Matching benchmark

**Status, 25 December 2026: first labelled result available. A fresh test set is still needed.**

The app ranks jobs with rules. BM25 keyword search and local embeddings were compared with them and showed no clear benefit, so they stay out of the app.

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

## Results, 25 December 2026

One student labelled 100 listings. The first pass had 11 yes, 86 no and 3 unsure. Five yes labels were then re-read because their listings asked for 3 to 8 or more years of experience, and the labeller changed all five to no. The assistant tool that analysed the scores pointed those five out after seeing them, so the second pass was not blind. Both versions are reported.

| Ranking | P@10, first labels | AP, first labels | P@10, revised | AP, revised |
| --- | --- | --- | --- | --- |
| Rules when the listings were labelled | 0.20 | 0.17 | 0.10 | 0.14 |
| BM25 | 0.10 | 0.12 | 0.00 | 0.08 |
| Embeddings | 0.20 | 0.19 | 0.00 | 0.07 |
| Fusion of the three | 0.00 | 0.11 | 0.00 | 0.07 |

Neither BM25 nor embeddings was clearly better than the rules, so neither is in the app.

### Changes made after reading these results

- Experience such as "3–6 years in backend engineering" is recognised. In the 559 listings outside the labelled set, those with no experience found fell from 313 to 104. 54 of the new detections were read and all were real requirements.
- Senior roles, and grades such as Engineer 2, are listed last unless the candidate states two or more years of experience.
- Internships in a neighbouring technical field are shown with a lower title score.

| Ranking (`score --current`) | P@10, first labels | AP, first labels | P@10, revised | AP, revised |
| --- | --- | --- | --- | --- |
| Rules now | 0.50 | 0.46 | 0.50 | 0.67 |
| Rules now, level early and 0 years | 0.60 | 0.61 | 0.50 | 0.85 |

**These are development results.** The rules were changed because of these listings, so the improvement is not proof for new ones. That needs a fresh labelled set. With 6 relevant listings after revision, P@10 cannot exceed 0.60.

## Fresh test set: not labelled yet

On 25 December 2026, 125 public boards were found with openings in India. The 91 with at least five, or with an early-career one, are now in the app. They listed 1,947 openings in India, but only about 13 were technical and open to someone without experience.

Google Jobs was added for this reason. One real scan with fresher settings and three target roles returned 40 listings, of which 36 passed the filters.

The rules were then fixed at commit `403133a`, before the test listings were collected. The set takes 50 listings from 1,310: the boards above plus 12 Google Jobs searches. Listings seen earlier were left out. It compares the rules before the first labels with the fixed rules, each with neutral and fresher settings. Scores are hidden on the labelling page. No result exists until the listings are labelled.

## Limits

- One profile and one labeller. A second labeller would show how much people disagree.
- Metrics cover the 100 selected listings, not every listing collected.
- Embedding took about 0.2 seconds per listing on a laptop, which is too slow for the free demo server.
