"""Короткий локальный прогон. Не объявляет целевые p95 достигнутыми."""

import json
import os
import statistics
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:5000")
PATH = os.environ.get("LOAD_PATH", "/")
WORKERS = int(os.environ.get("LOAD_WORKERS", "20"))
REQUESTS = int(os.environ.get("LOAD_REQUESTS", "200"))


def one(_index: int) -> tuple[int, float]:
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(BASE + PATH, timeout=10) as response:
            status = response.status
            response.read()
    except Exception:
        status = 0
    return status, (time.perf_counter() - started) * 1000


def main() -> None:
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(one, range(REQUESTS)))
    elapsed = time.perf_counter() - started
    latencies = sorted(item[1] for item in results)
    statuses: dict[str, int] = {}
    for status, _latency in results:
        statuses[str(status)] = statuses.get(str(status), 0) + 1
    index = max(0, min(len(latencies) - 1, int(len(latencies) * 0.95) - 1))
    report = {
        "base_url": BASE,
        "path": PATH,
        "workers": WORKERS,
        "requests": REQUESTS,
        "elapsed_seconds": round(elapsed, 3),
        "throughput_rps": round(REQUESTS / elapsed, 2) if elapsed else 0,
        "p95_ms": round(latencies[index], 2) if latencies else None,
        "median_ms": round(statistics.median(latencies), 2) if latencies else None,
        "statuses": statuses,
        "note": "Локальный укороченный прогон. Цели раздела 9 архитектуры этим прогоном не подтверждены.",
    }
    destination = Path(os.environ.get("LOAD_REPORT", "docs/load-test-report.md"))
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        "# Нагрузочный прогон\n\n```json\n" + json.dumps(report, ensure_ascii=False, indent=2) + "\n```\n",
        encoding="utf-8",
    )
    print(destination)


if __name__ == "__main__":
    main()
