"""Compare job rankers against human labels.

  python scripts/match_benchmark.py collect --out DIR          fetch public boards (no login, no personal data)
  python scripts/match_benchmark.py build --out DIR            rank, choose 100 listings, write DIR/label.html
  python scripts/match_benchmark.py score --out DIR --labels labels.json [--current]

`--current` adds the rules as they are in this checkout. After rules are changed because of these labels, that row
shows a development result, not proof for new listings.

  python scripts/match_benchmark.py rank --out DIR --to FILE     save this checkout's order for DIR/jobs.json
  python scripts/match_benchmark.py final --out DIR --before FILE [--previous OLD]

`final` makes a fresh test set after the rules are fixed: `collect --india` and `google` first, then `rank` in the older checkout,
then `final` here. Listings seen in OLD/jobs.json are left out.

`build` compares embeddings only when fastembed is installed. The labelling page hides every score and shuffles
the listings, so a label cannot follow a ranker. Keep DIR outside the repository: it contains listing text.
"""
import argparse, json, math, random, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PROFILE = {
    'role': 'Software Engineer, Data Analyst, Embedded Engineer', 'location': 'India',
    'skills': ['Python', 'SQL', 'Git', 'Linux', 'C++', 'Embedded Systems', 'Pandas', 'Machine Learning'],
}
PERSON = 'Final-year engineering student in India, no full-time experience. Wants an internship or first job in software, data or embedded systems.'
BOARDS = """greenhouse:enterpret greenhouse:cloudsek greenhouse:groww greenhouse:rubrik greenhouse:stripe greenhouse:databricks
greenhouse:gitlab greenhouse:mongodb greenhouse:druva greenhouse:hackerrank greenhouse:turing lever:fampay
lever:merklescience lever:meesho lever:cred lever:zeta lever:paytm lever:mindtickle lever:jumpcloud ashby:atlan
ashby:sarvam""".split()
SIZE, SEED = 100, 7


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding='utf-8')


def collect(out, boards=BOARDS):
    from app import fetch_board, location_fit

    def one(board):
        try:
            return board, fetch_board(board), ''
        except Exception as error:
            return board, [], type(error).__name__
    jobs = {}
    with ThreadPoolExecutor(8) as pool:
        for board, rows, error in pool.map(one, boards):
            local = [j for j in rows if location_fit(j.get('location', ''), PROFILE['location'])]
            print(f'{board}: {len(rows)} listings, {len(local)} in India {error}')
            jobs.update({j['id']: j for j in local})
    save(out / 'jobs.json', list(jobs.values()))
    print(len(jobs), 'listings saved')


GOOGLE = [f'{role} {word}'.strip() for role in ('software engineer', 'data analyst', 'embedded engineer') for word in ('intern', 'fresher', '')]
GOOGLE += ['python developer fresher', 'machine learning intern', 'graduate engineer trainee software']


def add_google(out):
    """Add Google Jobs results to DIR/jobs.json. Uses one search of the monthly allowance per phrase; prints counts only."""
    import google_jobs
    secret = google_jobs.key()
    if not secret or google_jobs.searches_left(secret) < len(GOOGLE) + google_jobs.KEEP_LEFT:
        raise SystemExit('No key, or too few searches left')

    def one(phrase):
        try:
            return phrase, google_jobs.ask(secret, phrase, True)
        except google_jobs.Unavailable as error:
            print(phrase, error)
            return phrase, []
    jobs = {j['id']: j for j in load(out / 'jobs.json')}
    with ThreadPoolExecutor(3) as pool:
        for phrase, rows in pool.map(one, GOOGLE):
            print(f'{phrase}: {len(rows)} listings')
            jobs.update({j['id']: j for j in rows})
    save(out / 'jobs.json', list(jobs.values()))


def unique(jobs):
    """One copy of an opening repeated for several cities."""
    kept = {}
    for j in sorted(jobs, key=lambda j: j['id']):
        kept.setdefault((j['company'], re.sub(r'\W+', ' ', j['title'].casefold())), j)
    return list(kept.values())


def rules_order(jobs, **settings):
    """Listing positions, best first. Listings the rules reject go last."""
    import workspace as w
    from app import rank
    profile = w.Profile(**PROFILE, name='', evidence='', boards=[], **{'level': 'any', **settings}).model_dump()
    rules = []
    for j in jobs:
        found = rank(j, profile['skills'], profile['role'], profile['location'], True)
        found = found and w.enrich(found, profile)
        rules.append(w.opportunity_order(found)[:-1] if found else (2,))
    return sorted(range(len(jobs)), key=lambda i: (rules[i], jobs[i]['id']))


def shown_orders(jobs):
    """What a user would see with neutral and with fresher settings. Rejected listings follow and are not counted as shown."""
    import workspace as w
    from app import rank
    out = {}
    for name, settings in (('any level', {}), ('fresher settings', {'level': 'early', 'experience_years': 0})):
        profile = w.Profile(**PROFILE, name='', evidence='', boards=[], **{'level': 'any', **settings}).model_dump()
        found = [rank(j, profile['skills'], profile['role'], profile['location'], True) for j in jobs]
        found = sorted(filter(None, (f and w.enrich(f, profile) for f in found)), key=w.opportunity_order)
        out[name] = [f['id'] for f in found]
    return out


def final(out, before, previous=None, size=50, depth=10):
    """Blind test set: the first `depth` of every order, then listings drawn without the rankings."""
    import subprocess
    import workspace as w
    jobs = load(out / 'jobs.json')
    if previous:
        old = load(previous / 'jobs.json')
        same = lambda j: (j['company'], re.sub(r'\W+', ' ', j['title'].casefold()))
        ids, titles = {j['id'] for j in old}, {same(j) for j in old}
        jobs = [j for j in jobs if j['id'] not in ids and same(j) not in titles]
    jobs = unique(jobs)
    kept = {j['id']: j for j in jobs}
    orders = {'before, ' + n: [i for i in o if i in kept] for n, o in load(before).items()}
    orders |= {'now, ' + n: [i for i in o if i in kept] for n, o in shown_orders(jobs).items()}
    chosen = list(dict.fromkeys(i for at in range(depth) for o in orders.values() for i in o[at:at + 1]))
    rng = random.Random(SEED)
    rest = [i for i in kept if i not in chosen]
    rng.shuffle(rest)
    rest.sort(key=lambda i: w.level_hint(kept[i]['title'], kept[i]['description']) not in ('intern', 'entry'))
    chosen = (chosen + rest)[:max(size, len(chosen))]
    rng.shuffle(chosen)
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    # Orders keep only judged listings; `shown` is how many listings each order really had.
    save(out / 'set.json', {'profile': PROFILE, 'person': PERSON, 'pool': len(jobs), 'ids': chosen, 'rules_commit': commit, 'baseline': 'before, any level',
                            'shown': {n: len(o) for n, o in orders.items()},
                            'rankings': {n: [i for i in o if i in set(chosen)] for n, o in orders.items()}})
    write_page(out, [kept[i] for i in chosen])
    print(len(jobs), 'fresh listings;', 'shown:', {n: len(o) for n, o in orders.items()}, '; page has', len(chosen))


def write_page(out, jobs):
    cards = [{k: j.get(k, '') for k in ('id', 'title', 'company', 'location', 'url')} | {'description': j['description'][:6000]} for j in jobs]
    page = (ROOT / 'scripts' / 'label_page.html').read_text(encoding='utf-8')
    # Each set keeps its own saved progress and download name.
    page = page.replace("'careerpilot-labels'", json.dumps('careerpilot-' + out.name)).replace("'labels.json'", json.dumps(out.name + '.json'))
    data = json.dumps({'person': PERSON, 'skills': PROFILE['skills'], 'jobs': cards}, ensure_ascii=False).replace('<', '\\u003c')
    (out / 'label.html').write_text(page.replace('/*DATA*/null', data), encoding='utf-8')


def rankings(jobs):
    """Each value is a list of listing positions, best first. Ties are broken by listing ID."""
    import semantic, workspace as w
    profile = w.Profile(**PROFILE, name='', evidence='', boards=[], level='any').model_dump()
    order = lambda key: sorted(range(len(jobs)), key=lambda i: (key(i), jobs[i]['id']))
    out = {'rules': rules_order(jobs)}
    keyword = semantic.bm25(profile, jobs)
    out['bm25'] = order(lambda i: -keyword[i])
    try:
        meaning = semantic.embeddings(profile, jobs)
    except ImportError:
        print('fastembed is not installed: embeddings are left out')
    else:
        out['embeddings'] = order(lambda i: -meaning[i])
        out['hybrid'] = semantic.fuse(out['rules'], out['bm25'], out['embeddings'])

    def senior(j):
        years = w.experience_minimum(j['description'])
        return w.level_hint(j['title'], j['description']) == 'experienced' or (years or 0) >= 2
    late = [senior(j) for j in jobs]
    for name in list(out):
        out[name + ' + level filter'] = sorted(out[name], key=lambda i: late[i])
    return out


def build(out):
    jobs = unique(load(out / 'jobs.json'))
    ranked = rankings(jobs)
    chosen, depth = [], 0
    # Take listings from every ranking in turn. The last fifth is drawn without them: junior listings, then any.
    while len(chosen) < min(SIZE * 4 // 5, len(jobs)) and depth < len(jobs):
        for order in ranked.values():
            if order[depth] not in chosen and len(chosen) < SIZE * 4 // 5:
                chosen.append(order[depth])
        depth += 1
    rng = random.Random(SEED)
    rest = [i for i in range(len(jobs)) if i not in chosen]
    rng.shuffle(rest)
    import workspace as w
    rest.sort(key=lambda i: w.level_hint(jobs[i]['title'], jobs[i]['description']) not in ('intern', 'entry'))
    chosen += rest[:SIZE - len(chosen)]
    rng.shuffle(chosen)
    save(out / 'set.json', {'profile': PROFILE, 'person': PERSON, 'pool': len(jobs), 'ids': [jobs[i]['id'] for i in chosen],
                            'rankings': {name: [jobs[i]['id'] for i in order if i in set(chosen)] for name, order in ranked.items()}})
    write_page(out, [jobs[i] for i in chosen])
    print(f'{len(chosen)} of {len(jobs)} listings chosen. Open {out / "label.html"}')


def metrics(order, good, k=10):
    """Precision and nDCG of the first k, and average precision. Relevant listings missing from the order count as misses."""
    hits = [i in good for i in order]
    gain = sum(1 / math.log2(n + 2) for n, hit in enumerate(hits[:k]) if hit)
    ideal = sum(1 / math.log2(n + 2) for n in range(min(k, len(good))))
    found, total = 0, 0.0
    for n, hit in enumerate(hits, 1):
        if hit:
            found += 1
            total += found / n
    return {'p@10': sum(hits[:k]) / k, 'ndcg@10': gain / ideal if ideal else 0.0, 'ap': total / len(good) if good else 0.0}


def score(out, labels, rounds=1000, current=False):
    data, given = load(out / 'set.json'), load(labels)
    known = {i: v for i, v in given.items() if i in set(data['ids']) and v in ('yes', 'no')}
    good = {i for i, v in known.items() if v == 'yes'}
    print(f'{len(known)} labels used, {len(good)} relevant, {len(data["ids"]) - len(known)} unsure or missing')
    minimum = 40 if 'shown' in data else 50
    if len(known) < minimum or len(good) < 5:
        print(f'Too few labels for a comparison: at least {minimum} labels with 5 relevant are needed.')
        return None
    orders = {n: [i for i in o if i in known] for n, o in data['rankings'].items()}
    if current:
        jobs = [j for j in load(out / 'jobs.json') if j['id'] in known]
        orders['rules now'] = [jobs[i]['id'] for i in rules_order(jobs)]
        orders['rules now, fresher settings'] = [jobs[i]['id'] for i in rules_order(jobs, level='early', experience_years=0)]
    rng, ids = random.Random(SEED), list(known)
    samples = []
    for _ in range(rounds):
        # Resample listings; a repeated listing keeps its place in the ranking.
        count = {}
        for i in rng.choices(ids, k=len(ids)):
            count[i] = count.get(i, 0) + 1
        samples.append(count)

    def ap(order, count):
        seen = found = total = 0
        for i in order:
            for _ in range(count.get(i, 0)):
                seen += 1
                if i in good:
                    found += 1
                    total += found / seen
        relevant = sum(n for i, n in count.items() if i in good)
        return total / relevant if relevant else 0.0
    base = [ap(orders[data.get('baseline', 'rules')], c) for c in samples]
    result = {}
    print(f'{"ranking":<28}{"P@10":>6}{"nDCG@10":>9}{"AP":>7}   AP change against rules (95% interval)')
    for name, order in orders.items():
        m = metrics(order, good)
        change = sorted(ap(order, c) - b for c, b in zip(samples, base))
        low, high = change[int(rounds * .025)], change[int(rounds * .975)]
        result[name] = m | {'low': low, 'high': high}
        verdict = '' if name == data.get('baseline', 'rules') else 'better' if low > 0 else 'worse' if high < 0 else 'no clear difference'
        print(f'{name:<28}{m["p@10"]:>6.2f}{m["ndcg@10"]:>9.2f}{m["ap"]:>7.2f}   {low:+.2f} to {high:+.2f}  {verdict}')
    if 'shown' in data:
        for name, order in data['rankings'].items():
            top = [i for i in order[:10] if i in known]
            print(f'{name}: {data["shown"][name]} listings shown; {sum(i in good for i in top)} of the first {len(top)} judged are relevant; {len(good & set(order))} of {len(good)} relevant listings shown, with {sum(i in known and i not in good for i in order)} wrong')
    print('One profile and one labeller. Listings outside the chosen set were not judged.')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=('collect', 'build', 'google', 'rank', 'final', 'score'))
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--labels', type=Path)
    parser.add_argument('--current', action='store_true')
    parser.add_argument('--india', action='store_true', help='collect from the India boards in discovery.py')
    parser.add_argument('--to', type=Path)
    parser.add_argument('--before', type=Path)
    parser.add_argument('--previous', type=Path)
    a = parser.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.step == 'score':
        if not a.labels:
            parser.error('score needs --labels')
        score(a.out, a.labels, current=a.current)
    elif a.step == 'rank':
        save(a.to, shown_orders(load(a.out / 'jobs.json')))
    elif a.step == 'google':
        add_google(a.out)
    elif a.step == 'final':
        final(a.out, a.before, a.previous)
    elif a.step == 'collect' and a.india:
        from discovery import INDIA
        collect(a.out, [p + ':' + s for p, slugs in INDIA.items() for s in slugs.split()])
    else:
        {'collect': collect, 'build': build}[a.step](a.out)
