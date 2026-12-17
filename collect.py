"""
collect.py

Collects every Hacker News story submitted between July 18 and October 15, 2026
(UTC) from the Algolia HN Search API and saves each API response, byte for byte,
in raw/. Nothing is parsed, cleaned or sampled here; process.py does that.

Design A (interval sampling): the 90-day window is split into thirty 3-day
slices. For each slice the script
  1. sends one count request (hitsPerPage=1) to record how many stories the
     API says the slice holds, and
  2. pulls every story in the slice with 6-hour window queries, splitting any
     window in half when it holds more stories than one response returned
     (Algolia returns at most 1,000 hits per request and stops silently).

Every request (time sent, time received, HTTP status, file written, SHA-256 of
the bytes) is written to raw/_collection_log.json. That file is written by this
script, not by the API; every other file in raw/ is an unmodified API response.

No API key is needed. Algolia allows 10,000 requests per hour per IP; the
script waits 0.5 s between requests (at most 7,200 per hour). A full run is
about 390 requests and takes 4 to 7 minutes.

Usage:
    python collect.py                       # full run into raw/ (or raw_rerun1/, raw_rerun2/, ... if raw/ exists)
    python collect.py --raw-dir my_folder   # full run into a folder you name
    python collect.py --slices 1 30         # only some slices (testing)
"""

import argparse
import hashlib
import json
import os
import platform
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

API_URL = "https://hn.algolia.com/api/v1/search_by_date"
WINDOW_START = datetime(2026, 7, 18, tzinfo=timezone.utc)
N_SLICES = 30
SLICE_DAYS = 3
WINDOW_HOURS = 6
HITS_PER_PAGE = 1000
REQUEST_DELAY = 0.5
MAX_RETRIES = 4
BACKOFF_BASE = 15
MIN_SPLIT_SECONDS = 600
USER_AGENT = os.environ.get(
    "HN_USER_AGENT", "hn-ai-agent-trends/2.0 (research collector)"
)
SCRIPT_VERSION = "2.0"

_last_request = 0.0


class CollectionError(Exception):
    pass


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def make_slices():
    out = []
    for i in range(N_SLICES):
        start = WINDOW_START + timedelta(days=i * SLICE_DAYS)
        end = start + timedelta(days=SLICE_DAYS)
        out.append({"slice": i + 1, "lo": int(start.timestamp()), "hi": int(end.timestamp())})
    return out


def request(params, fname, raw_dir, log):
    """Send one GET, retry on throttling or server errors, save the body unmodified."""
    global _last_request
    for attempt in range(1, MAX_RETRIES + 1):
        wait = REQUEST_DELAY - (time.time() - _last_request)
        if wait > 0:
            time.sleep(wait)
        entry = {"file": fname, "params": dict(params), "attempt": attempt, "sent_at": utc_now()}
        try:
            resp = requests.get(
                API_URL, params=params, headers={"User-Agent": USER_AGENT}, timeout=(15, 60)
            )
        except requests.RequestException as exc:
            _last_request = time.time()
            entry.update(received_at=utc_now(), error=exc.__class__.__name__)
            log.append(entry)
            print(f"  network error ({exc.__class__.__name__}); retrying", flush=True)
            time.sleep(BACKOFF_BASE * attempt)
            continue
        _last_request = time.time()
        entry.update(
            received_at=utc_now(),
            status=resp.status_code,
            server_date=resp.headers.get("Date"),
            bytes=len(resp.content),
        )
        if resp.status_code in (429, 500, 502, 503, 504):
            log.append(entry)
            retry_after = resp.headers.get("Retry-After", "")
            delay = min(int(retry_after), 300) if retry_after.isdigit() else BACKOFF_BASE * attempt
            print(f"  HTTP {resp.status_code}; waiting {delay}s", flush=True)
            time.sleep(delay)
            continue
        if resp.status_code != 200:
            log.append(entry)
            raise CollectionError(f"HTTP {resp.status_code} for {params}")
        with open(os.path.join(raw_dir, fname), "wb") as f:
            f.write(resp.content)
        entry["sha256"] = hashlib.sha256(resp.content).hexdigest()
        data = resp.json()
        entry["nbHits"] = data.get("nbHits")
        entry["hits_returned"] = len(data.get("hits", []))
        log.append(entry)
        return data
    raise CollectionError(f"no successful response after {MAX_RETRIES} attempts for {params}")


def fetch_window(sl, lo, hi, raw_dir, log, issues):
    params = {
        "tags": "story",
        "numericFilters": f"created_at_i>={lo},created_at_i<{hi}",
        "hitsPerPage": HITS_PER_PAGE,
        "page": 0,
    }
    fname = f"slice{sl:02d}_{lo}_{hi}.json"
    data = request(params, fname, raw_dir, log)
    n_hits, n_ret = data.get("nbHits", 0), len(data.get("hits", []))
    if n_hits > n_ret:
        if hi - lo > MIN_SPLIT_SECONDS:
            issues.append(f"slice {sl}: window {lo}-{hi} reported {n_hits} hits but returned {n_ret}; split in half")
            mid = (lo + hi) // 2
            return fetch_window(sl, lo, mid, raw_dir, log, issues) + fetch_window(sl, mid, hi, raw_dir, log, issues)
        issues.append(f"slice {sl}: window {lo}-{hi} reported {n_hits} hits but returned {n_ret}; could not split further")
    return n_ret


def collect_slice(s, raw_dir, log, issues):
    count_params = {
        "tags": "story",
        "numericFilters": f"created_at_i>={s['lo']},created_at_i<{s['hi']}",
        "hitsPerPage": 1,
        "page": 0,
    }
    count = request(count_params, f"slice{s['slice']:02d}_count.json", raw_dir, log).get("nbHits")
    returned = 0
    step = WINDOW_HOURS * 3600
    for lo in range(s["lo"], s["hi"], step):
        returned += fetch_window(s["slice"], lo, min(lo + step, s["hi"]), raw_dir, log, issues)
    return count, returned


def main():
    ap = argparse.ArgumentParser(description="Collect Hacker News stories (Design A) into raw/.")
    ap.add_argument("--raw-dir", default="raw", help="output folder for raw responses (must be empty or new)")
    ap.add_argument("--slices", type=int, nargs="*", help="only these slice numbers (default: all 30)")
    args = ap.parse_args()

    if os.path.isdir(args.raw_dir) and os.listdir(args.raw_dir):
        if args.raw_dir != "raw":
            sys.exit(f"{args.raw_dir}/ is not empty. Raw responses are never overwritten; choose a new folder.")
        # The submitted raw/ is never overwritten: a plain re-run writes to the next free raw_rerun folder.
        k = 1
        while os.path.isdir(f"raw_rerun{k}") and os.listdir(f"raw_rerun{k}"):
            k += 1
        args.raw_dir = f"raw_rerun{k}"
        print(f"raw/ already holds the submitted collection, so this run writes to {args.raw_dir}/ "
              f"(process it with: python process.py --raw-dir {args.raw_dir} --out-dir {args.raw_dir}_out)")
    os.makedirs(args.raw_dir, exist_ok=True)

    slices = make_slices()
    if args.slices:
        slices = [s for s in slices if s["slice"] in set(args.slices)]

    log, issues, summary = [], [], []
    started = utc_now()
    status = "complete"
    t0 = time.time()
    try:
        for s in slices:
            lo_s = datetime.fromtimestamp(s["lo"], timezone.utc)
            hi_s = datetime.fromtimestamp(s["hi"] - 1, timezone.utc)
            count, returned = collect_slice(s, args.raw_dir, log, issues)
            summary.append({"slice": s["slice"], "start": f"{lo_s:%Y-%m-%d}", "end": f"{hi_s:%Y-%m-%d}",
                            "count_request_nbHits": count, "hits_returned": returned})
            print(f"slice {s['slice']:02d} {lo_s:%b %d}-{hi_s:%b %d}: API count {count}, "
                  f"hits returned {returned}  ({len(log)} requests, {time.time() - t0:.0f}s)", flush=True)
    except (CollectionError, KeyboardInterrupt) as exc:
        status = f"stopped early: {exc!r}"
        print(f"STOPPED: {exc!r}")

    meta = {
        "written_by": "collect.py (not an API response)",
        "script_version": SCRIPT_VERSION,
        "source": API_URL,
        "design": "A - interval sampling; thirty 3-day slices; every story pulled, sample drawn in process.py",
        "window_utc": f"{WINDOW_START:%Y-%m-%d} to {WINDOW_START + timedelta(days=N_SLICES * SLICE_DAYS - 1):%Y-%m-%d}",
        "parameters": {"n_slices": N_SLICES, "slice_days": SLICE_DAYS, "window_hours": WINDOW_HOURS,
                       "hits_per_page": HITS_PER_PAGE, "request_delay_s": REQUEST_DELAY,
                       "slices_requested": [s["slice"] for s in slices]},
        "user_agent": USER_AGENT,
        "python": platform.python_version(),
        "requests": requests.__version__,
        "run_started": started,
        "run_finished": utc_now(),
        "status": status,
        "n_requests": len(log),
        "slice_summary": summary,
        "issues": issues,
        "requests_log": log,
    }
    with open(os.path.join(args.raw_dir, "_collection_log.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    print(f"done: {status}; {len(log)} requests; log written to {args.raw_dir}/_collection_log.json")
    if status != "complete":
        sys.exit(1)


if __name__ == "__main__":
    main()
