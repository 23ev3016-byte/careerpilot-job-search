# Matching benchmark

**Status, 25 December 2026: final result on a fresh labelled set available. See [Final result](#final-result).**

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

**These are development results.** The rules were changed because of these listings, so the improvement is not proof for new ones. The final result below uses a fresh set. With 6 relevant listings after revision, P@10 cannot exceed 0.60.

## Final result

On 25 December 2026, 125 public boards were found with openings in India. The 91 with at least five, or with an early-career one, are now in the app. They listed 1,947 openings in India, but only about 13 were technical and open to someone without experience.

Google Jobs was added for this reason. One real scan with fresher settings and three target roles returned 40 listings, of which 36 passed the filters.

The rules were then fixed at commit `403133a`, before the test listings were collected. The set takes 50 listings from 1,310: the boards above plus 12 Google Jobs searches. Listings seen earlier were left out. It compares the rules before the first labels with the fixed rules, each with neutral and fresher settings. Scores are hidden on the labelling page.

The student marked 32 yes, 17 no and 1 unsure. The rules did not change between the freeze and the labels.

| Rules and settings | P@10 | AP | Relevant listings shown | Wrong listings shown |
| --- | --- | --- | --- | --- |
| Before, any level | 0.50 | 0.52 | 24 of 32 | 7 |
| Fixed, any level | 0.80 | 0.83 | 29 of 32 | 7 |
| Before, fresher settings | 1.00 | 0.56 | 18 of 32 | 0 |
| Fixed, fresher settings | 1.00 | 0.72 | 23 of 32 | 0 |

- With any level, the fixed rules are better than the earlier ones: the 95% interval for the AP change is +0.16 to +0.49.
- With fresher settings, all 23 judged listings that the app showed were relevant. The app showed 41 in all, so 17 were not judged and 1 was unsure.
- Fresher settings show 5 more relevant listings than before, but the intervals of the two versions overlap, so this gain is not proven.
- Fresher settings hid 9 relevant listings. Six state a number of years, mostly one. Three are graduate programmes whose titles do not name a target role.

**Correction.** The scoring script first ignored relevant listings that a ranking did not show, which gave the fresher settings an AP of 1.00. It was corrected after the labels were read, and the table uses the corrected formula. The earlier results on this page do not change.

**Later change.** After this result, roles asking for one more year than stated, and graduate programmes with a general title, are shown lower with a Check eligibility note. The table describes commit `403133a` and does not measure that change.

## Limits

- One profile and one labeller. A second labeller would show how much people disagree.
- Metrics cover the selected listings, not every listing collected. The final set favours the top of each ranking and junior titles, so "23 of 32" is not the share of all suitable jobs in India.
- Embedding took about 0.2 seconds per listing on a laptop, which is too slow for the free demo server.
