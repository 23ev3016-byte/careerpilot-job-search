"""Alternative job rankers for benchmarking. The app does not use them until labels show a benefit.

BM25 needs no packages. Embeddings need `pip install fastembed`, which downloads a small open model once
and then runs on this computer. Listings and profiles are never sent to a service.
"""
import math, re
from collections import Counter

MODEL = 'BAAI/bge-small-en-v1.5'
STOP = set('a an and are as at be by for from in is it of on or our the this to we will with you your'.split())


def words(text):
    found = (w.rstrip('.') for w in re.findall(r'[a-z0-9][a-z0-9+#.]*', text.casefold()))
    return [w for w in found if w not in STOP]


def query_text(profile):
    return ' '.join([profile['role'], ' '.join(profile['skills']), profile.get('evidence', '')])


def bm25(profile, jobs, k1=1.5, b=0.75):
    """Keyword relevance. The title is counted three times because descriptions share boilerplate."""
    docs = [Counter(words((j['title'] + ' ') * 3 + j['description'])) for j in jobs]
    sizes = [sum(d.values()) for d in docs]
    mean = sum(sizes) / len(sizes) if sizes else 1
    seen = Counter(w for d in docs for w in d)
    query = set(words(query_text(profile)))
    out = []
    for doc, size in zip(docs, sizes):
        score = 0.0
        for w in query & doc.keys():
            idf = math.log(1 + (len(docs) - seen[w] + .5) / (seen[w] + .5))
            score += idf * doc[w] * (k1 + 1) / (doc[w] + k1 * (1 - b + b * size / mean))
        out.append(score)
    return out


def embeddings(profile, jobs):
    """Cosine similarity between the profile and each listing's title and opening text."""
    from fastembed import TextEmbedding
    model = TextEmbedding(MODEL, threads=4)
    query = next(iter(model.query_embed(query_text(profile))))
    texts = [j['title'] + '. ' + j['description'][:1200] for j in jobs]
    return [float(query @ v) for v in model.embed(texts, batch_size=16)]


def fuse(*orders, k=60):
    """Reciprocal rank fusion: combines rankings without comparing their score scales."""
    total = Counter()
    for order in orders:
        for rank, i in enumerate(order):
            total[i] += 1 / (k + rank + 1)
    return sorted(total, key=lambda i: (-total[i], i))
