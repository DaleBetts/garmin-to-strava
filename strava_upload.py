#!/usr/bin/env python3
"""
Upload GPX files from ./gpx_files/ to Strava.

Deduplication: uploaded.txt tracks every file that succeeded OR was a
duplicate — so re-runs always skip them instantly without hitting Strava.

Rate limits: Strava allows 100 requests/15min and 1000/day.
We use a thread pool with a shared rate-limit semaphore to run several
uploads in parallel while staying within those limits.
"""

import os
import time
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from dotenv import load_dotenv
import requests
from tqdm import tqdm

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

GPX_DIR = Path("gpx_files")
UPLOADED_LOG = Path("uploaded.txt")
TOKEN_URL = "https://www.strava.com/oauth/token"
UPLOAD_URL = "https://www.strava.com/api/v3/uploads"
UPLOAD_STATUS_URL = "https://www.strava.com/api/v3/uploads/{upload_id}"

# Strava: 100 requests / 15 min, 1000 / day.
# We target 80 req/15min (leaving headroom) = 1 req per 11.25s globally.
# Polling status counts as requests too, so be conservative.
WORKERS = 3
GLOBAL_RATE = 11.25  # minimum seconds between ANY request across all threads
POLL_TIMEOUT = 120   # seconds to wait for Strava to process each upload

# Shared rate limiter — all threads must acquire this before any HTTP call
_rate_lock = threading.Lock()
_last_request_time = 0.0

# Protects writes to uploaded.txt from concurrent threads
_upload_log_lock = threading.Lock()


def rate_limited_request(method: str, url: str, **kwargs) -> requests.Response:
    """Make an HTTP request, globally rate-limited across all threads."""
    global _last_request_time
    with _rate_lock:
        now = time.time()
        wait = GLOBAL_RATE - (now - _last_request_time)
        if wait > 0:
            time.sleep(wait)
        _last_request_time = time.time()
    return requests.request(method, url, **kwargs)


def get_access_token() -> str:
    resp = requests.post(
        TOKEN_URL,
        data={
            "client_id": os.environ["STRAVA_CLIENT_ID"],
            "client_secret": os.environ["STRAVA_CLIENT_SECRET"],
            "refresh_token": os.environ["STRAVA_REFRESH_TOKEN"],
            "grant_type": "refresh_token",
        },
    )
    if not resp.ok:
        log.error(f"Strava token error: {resp.status_code} {resp.json()}")
        resp.raise_for_status()
    log.info("Obtained Strava access token")
    return resp.json()["access_token"]


def load_uploaded() -> set[str]:
    if UPLOADED_LOG.exists():
        lines = UPLOADED_LOG.read_text().splitlines()
        return set(l for l in lines if l.strip())
    return set()


def mark_done(filename: str):
    """Append filename to uploaded.txt (thread-safe)."""
    with _upload_log_lock:
        with UPLOADED_LOG.open("a") as f:
            f.write(filename + "\n")


def poll_upload(upload_id: int, headers: dict) -> tuple[bool, bool]:
    """Poll until processed. Returns (success, is_duplicate)."""
    deadline = time.time() + POLL_TIMEOUT
    while time.time() < deadline:
        resp = rate_limited_request(
            "GET", UPLOAD_STATUS_URL.format(upload_id=upload_id),
            headers=headers,
        )
        if resp.status_code == 404:
            return False, False
        resp.raise_for_status()
        status = resp.json()
        error = status.get("error")
        activity_id = status.get("activity_id")

        if error:
            if "duplicate" in error.lower():
                return True, True
            log.warning(f"  Upload error: {error}")
            return False, False

        if activity_id:
            log.info(f"  Created Strava activity {activity_id}")
            return True, False

        time.sleep(5)

    log.warning("  Timed out waiting for upload")
    return False, False


def upload_one(gpx_path: Path, headers: dict) -> tuple[bool, bool]:
    """
    Submit a GPX to Strava and poll for completion.
    Returns (success, is_duplicate).
    """
    with gpx_path.open("rb") as f:
        resp = rate_limited_request(
            "POST", UPLOAD_URL,
            headers=headers,
            data={
                "data_type": "gpx",
                "activity_type": "run",
                "name": gpx_path.stem,
            },
            files={"file": (gpx_path.name, f, "application/gpx+xml")},
        )

    if resp.status_code in (400, 409):
        body = resp.json()
        if "duplicate" in str(body).lower():
            return True, True
        log.warning(f"  {gpx_path.name}: rejected — {body}")
        return False, False

    resp.raise_for_status()
    upload_id = resp.json()["id"]
    return poll_upload(upload_id, headers)


def worker(gpx_path: Path, headers: dict, pbar: tqdm) -> tuple[str, bool, bool]:
    """Thread target. Returns (filename, success, is_duplicate)."""
    try:
        ok, is_dup = upload_one(gpx_path, headers)
    except requests.HTTPError as e:
        log.error(f"  {gpx_path.name}: HTTP error {e}")
        ok, is_dup = False, False
    except Exception as e:
        log.error(f"  {gpx_path.name}: error {e}")
        ok, is_dup = False, False
    finally:
        pbar.update(1)
    return gpx_path.name, ok, is_dup


def main():
    access_token = get_access_token()
    headers = {"Authorization": f"Bearer {access_token}"}

    gpx_files = sorted(GPX_DIR.glob("*.gpx"))
    if not gpx_files:
        log.error(f"No GPX files found in {GPX_DIR}. Run garmin_download.py first.")
        return

    uploaded = load_uploaded()
    pending = [f for f in gpx_files if f.name not in uploaded]

    log.info(
        f"Total: {len(gpx_files)} | Already done: {len(uploaded)} | Pending: {len(pending)}"
    )

    if not pending:
        log.info("Nothing to upload!")
        return

    success = skipped = failed = 0

    with tqdm(total=len(pending), desc="Uploading to Strava") as pbar:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futures = {
                pool.submit(worker, f, headers, pbar): f for f in pending
            }
            for future in as_completed(futures):
                filename, ok, is_dup = future.result()
                if ok:
                    mark_done(filename)
                    if is_dup:
                        skipped += 1
                    else:
                        success += 1
                else:
                    failed += 1

    log.info(f"Done. Uploaded: {success} | Duplicates skipped: {skipped} | Failed: {failed}")
    if failed:
        log.info("Re-run to retry failed uploads.")


if __name__ == "__main__":
    main()
