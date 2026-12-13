"""Local TF-IDF retrieval. No evidence is automatically accepted."""

import re, math
from collections import Counter


def tokens(s):
    return Counter(
        w
        for w in re.findall(r"[a-z0-9]{3,}", s.lower())
        if w not in "the and shall must provide with for from that vendor".split()
    )


def guidance(req, records):
    docs = [tokens(x["skills"] + " " + x["proof"]) for x in records]
    freq = Counter(k for doc in docs for k in doc)

    def vector(v):
        x = {
            w: n * (1 + math.log((len(docs) + 1) / (freq[w] + 1))) for w, n in v.items()
        }
        size = math.sqrt(sum(n * n for n in x.values())) or 1
        return {w: n / size for w, n in x.items()}

    vectors = list(map(vector, docs))
    for i, r in enumerate(req, 1):
        q = vector(tokens(r["body"]))
        rank = sorted(
            [
                (sum(v.get(w, 0) * n for w, n in q.items()), j)
                for j, v in enumerate(vectors)
            ],
            reverse=True,
        )
        hints = []
        for score, j in rank[:2]:
            if score >= 0.08:
                hints.append(
                    "Verify " + records[j]["name"] + " • " + records[j]["proof"][:260]
                )
        response = r.get("response", "")
        if not response:
            hints.append("Assign owner and draft approach.")
        else:
            if not tokens(response).keys() & q.keys():
                hints.append("Response has no shared key terms. Check relevance.")
            if not re.search("[0-9]", response):
                hints.append("Consider a supported metric or delivery milestone.")
        yield str(i) + ". " + " | ".join(hints or ["Check evidence with evaluator."])
