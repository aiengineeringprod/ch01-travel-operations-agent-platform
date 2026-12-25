"""Local load test: fixed concurrency (asyncio + httpx) against the primary read endpoints and one write path.

Reports p50, p95, max and error rate per endpoint. These are LOCAL SINGLE-HOST measurements taken against the
Docker Compose stack on one machine. They are not capacity figures for any deployed environment.

Usage (stack up, dev-token enabled):
    python3 scripts/load_test.py --base-url http://localhost:8001 --concurrency 10 --reads 300 --writes 60
The write path (POST /v1/trips/plan) is rate limited per caller (RATE_LIMIT_PER_MINUTE, default 600); keep
--writes under that limit per minute or the 429 responses are counted as errors and reported separately.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
import uuid

import httpx

PLAN_TEXT = "Trip from Porto to Lisbon from 2027-03-10 to 2027-03-14 budget 1200 EUR for 1 traveler"
TRAVELER_A = "00000000-0000-4000-8000-0000000000a1"


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1))))
    return ordered[k]


async def timed(client: httpx.AsyncClient, method: str, path: str, *, headers=None, json_body=None) -> tuple[float, int, str]:
    started = time.perf_counter()
    try:
        response = await client.request(method, path, headers=headers, json=json_body)
        status = response.status_code
        outcome = "ok" if status < 400 else ("rate-limited" if status == 429 else "error")
    except httpx.HTTPError as exc:
        status, outcome = 0, type(exc).__name__
    return (time.perf_counter() - started) * 1000, status, outcome


async def run_endpoint(name: str, total: int, concurrency: int, call) -> dict:
    semaphore = asyncio.Semaphore(concurrency)
    results: list[tuple[float, int, str]] = []

    async def one() -> None:
        async with semaphore:
            results.append(await call())

    started = time.perf_counter()
    await asyncio.gather(*(one() for _ in range(total)))
    wall = time.perf_counter() - started
    latencies = [r[0] for r in results]
    ok = sum(1 for r in results if r[2] == "ok")
    limited = sum(1 for r in results if r[2] == "rate-limited")
    failed = len(results) - ok - limited
    return {
        "endpoint": name,
        "requests": len(results),
        "concurrency": concurrency,
        "p50_ms": round(percentile(latencies, 50), 1),
        "p95_ms": round(percentile(latencies, 95), 1),
        "max_ms": round(max(latencies), 1),
        "mean_ms": round(statistics.fmean(latencies), 1),
        "error_rate": round(failed / len(results), 4),
        "rate_limited": limited,
        "throughput_rps": round(len(results) / wall, 1),
    }


async def collect(args: argparse.Namespace) -> dict:
    async with httpx.AsyncClient(base_url=args.base_url, timeout=15.0) as client:
        token = (await client.post("/v1/auth/dev-token", json={"persona": "traveler-a"})).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        async def read_trips():
            return await timed(client, "GET", "/v1/trips?limit=20", headers=headers)

        async def read_operations():
            return await timed(client, "GET", "/v1/operations?limit=20", headers=headers)

        async def read_readyz():
            return await timed(client, "GET", "/readyz")

        async def write_plan():
            return await timed(client, "POST", "/v1/trips/plan", headers={**headers}, json_body={"request_text": PLAN_TEXT})

        report = {
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "scope": "local single-host measurement against the Docker Compose stack; not a capacity claim",
            "run_id": str(uuid.uuid4())[:8],
            "results": [
                await run_endpoint("GET /v1/trips", args.reads, args.concurrency, read_trips),
                await run_endpoint("GET /v1/operations", args.reads, args.concurrency, read_operations),
                await run_endpoint("GET /readyz", args.reads, args.concurrency, read_readyz),
                await run_endpoint("POST /v1/trips/plan (write)", args.writes, min(args.concurrency, 4), write_plan),
            ],
        }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://localhost:8001")
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--reads", type=int, default=300)
    parser.add_argument("--writes", type=int, default=60)
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    report = asyncio.run(collect(args))
    text = json.dumps(report, indent=2)
    print(text)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:  # file write happens outside the event loop
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
