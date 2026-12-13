"""Opt-in provider evaluation using synthetic requirements only. Each request may cost money."""

import argparse, math, time, json
from concurrent.futures import ThreadPoolExecutor
import models

CASES = [
    (
        "draft",
        dict(
            R="Explain how the team will reconcile encounter files.",
            E1="A control report compares record counts against source totals.",
        ),
    ),
    (
        "critique",
        dict(
            R="Describe a documented acceptance exercise and the accountable role.",
            D="Our team will work with the buyer.",
        ),
    ),
    (
        "questions",
        dict(R="Supply a transition plan. Acceptance dates will follow award."),
    ),
]


def run(provider, rounds=1, concurrency=1):
    if provider not in models.NAMES:
        raise ValueError("Unknown provider")
    if not 1 <= rounds <= 20 or not 1 <= concurrency <= 4:
        raise ValueError("Out of benchmark bounds")
    if not models.endpoint(provider) or models.config_errors():
        raise ValueError("Provider unavailable")

    def request(case):
        mode, context = case
        start = time.monotonic()
        try:
            models.infer(provider, mode, context)
            state = "validated"
        except models.Unavailable:
            state = "unavailable"
        except models.Invalid:
            state = "withheld"
        return dict(task=mode, seconds=round(time.monotonic() - start, 3), state=state)

    start = time.monotonic()
    with ThreadPoolExecutor(concurrency) as pool:
        rows = list(pool.map(request, CASES * rounds))
    elapsed = time.monotonic() - start
    times = sorted(r["seconds"] for r in rows)
    return dict(
        provider=provider,
        model=models.name(provider),
        requests=len(rows),
        concurrency=concurrency,
        validated=sum(r["state"] == "validated" for r in rows),
        p95_seconds=times[math.ceil(0.95 * len(rows)) - 1],
        rps=round(len(rows) / max(elapsed, 0.001), 3),
        results=rows,
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("provider", choices=models.NAMES)
    a.add_argument("--rounds", type=int, default=1)
    a.add_argument("--concurrency", type=int, default=1)
    a.add_argument("--accept-provider-cost", required=True, action="store_true")
    args = a.parse_args()
    report = run(args.provider, args.rounds, args.concurrency)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["validated"] == report["requests"] else 2)
