"""Session measurement policy. Noise must exceed both the floor and baseline percentage.

Floors are per measured dimension: bytes for storage/RSS and percentage points
for CPU. Counts have no noise allowance. The minimum window covers one quick
handoff without treating a baseline captured at teardown as a valid comparison.
"""

MIN_HEALTH_WINDOW_SECONDS = 15
HOOK_DEDUPE_BUCKET_SECONDS = 2
HOOK_PROCESS_PROBE_TIMEOUT_SECONDS = 0.2
HOOK_QUEUE_LOCK_TIMEOUT_SECONDS = 0.15
STOP_GRACE_SECONDS = 0.4
START_FOOTPRINT_BUDGET_SECONDS = 2.0
NOISE = {
    "disk_bytes": (64 * 1024, 0.01),
    "memory_bytes": (8 * 1024 * 1024, 0.05),
    "cpu_percent": (2, 0.10),
}


def metric_off(key: str, before: int, after: int) -> bool:
    absolute, relative = NOISE.get(key, (0, 0))
    return after - before > max(absolute, abs(before) * relative)
