# Google Jobs listings

Many early-career jobs in India are not on the public company boards that CareerPilot reads. Google Jobs lists openings from many job sites, and CareerPilot can read it through [SerpApi](https://serpapi.com/google-jobs-api).

## Turn it on

1. Save the SerpApi key alone in a text file outside the repository.
2. Set `CAREERPILOT_SERPAPI_KEY_FILE` to that file. In accounts mode, a file named `serpapi.txt` beside `master.key` is found automatically.
3. In Candidate, select **Also search Google Jobs** and run a scan.

It is off until a user selects it, and always off in the public demo.

## Limits

| Limit | Value |
|---|---|
| Searches per scan | 4 |
| Searches per account per day | 8 |
| Searches per server per day | 16 |
| Monthly searches kept unused | 10 |
| Results reused without a new search | 20 hours |

The daily limits alone do not protect a monthly plan of 250 searches. CareerPilot also reads the remaining allowance before searching and stops at the reserve.

## What is sent

The target role, an intern or fresher word, and India when that is the target location. The name, resume, skills and evidence are not sent.

## What to check

- CareerPilot does not verify these listings. They can be old, copied or false.
- The card says whether the link opens the employer's page, a known job site or a lesser-known site. This is judged from the web address, not confirmed with the employer.
- Google listings cannot be rechecked or have their form read. Open the listing and apply there.
