#!/usr/bin/env python3
"""
Upload GPX files from ./gpx_files/ to Strava.

Deduplication: tracks uploaded activity IDs in ./uploaded.txt so re-runs
are safe. Strava also rejects exact duplicate files with a 400/409, which
we catch and mark as done.

Rate limits: Strava allows 100 requests/15min and 1000/day. This script
sleeps between uploads to stay well within those limits.
"""

import os
import time
import logging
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

# Seconds to wait between upload requests (stay under 100/15min = ~1 per 9s)
UPLOAD_DELAY = 12
# Max seconds to poll for upload completion
POLL_TIMEOUT = 120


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
    resp.raise_for_status()
    token = resp.json()["access_token"]
    log.info("Obtained Strava access token")
    return token


def load_uploaded() -> set[str]:
    if UPLOADED_LOG.exists():
        return set(UPLOADED_LOG.read_text().splitlines())
    return set()


def mark_uploaded(filename: str):
    with UPLOADED_LOG.open("a") as f:
        f.write(filename + "\n")


def poll_upload(upload_id: int, headers: dict) -> bool:
    """Poll Strava until the upload is processed. Returns True on success."""
    deadline = time.time() + POLL_TIMEOUT
    while time.time() < deadline:
        resp = requests.get(
            UPLOAD_STATUS_URL.format(upload_id=upload_id),
            headers=headers,
        )
        if resp.status_code == 404:
            log.warning("Upload not found (may have been rejected)")
            return False
        resp.raise_for_status()
        status = resp.json()
        error = status.get("error")
        activity_id = status.get("activity_id")

        if error:
            if "duplicate" in error.lower():
                log.info("  -> Duplicate activity (already on Strava), skipping")
                return True  # treat as done
            log.warning(f"  -> Upload error: {error}")
            return False

        if activity_id:
            log.info(f"  -> Created Strava activity {activity_id}")
            return True

        time.sleep(5)

    log.warning("  -> Timed out waiting for upload to process")
    return False


def upload_gpx(gpx_path: Path, headers: dict) -> bool:
    """Submit a GPX file to Strava. Returns True if uploaded (or duplicate)."""
    with gpx_path.open("rb") as f:
        resp = requests.post(
            UPLOAD_URL,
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
            log.info(f"  {gpx_path.name}: duplicate, skipping")
            return True
        log.warning(f"  {gpx_path.name}: rejected — {body}")
        return False

    resp.raise_for_status()
    upload_id = resp.json()["id"]
    log.info(f"  {gpx_path.name}: submitted (upload_id={upload_id}), polling...")
    return poll_upload(upload_id, headers)


def main():
    access_token = get_access_token()
    headers = {"Authorization": f"Bearer {access_token}"}

    gpx_files = sorted(GPX_DIR.glob("*.gpx"))
    if not gpx_files:
        log.error(f"No GPX files found in {GPX_DIR}. Run garmin_download.py first.")
        return

    uploaded = load_uploaded()
    pending = [f for f in gpx_files if f.name not in uploaded]

    log.info(f"Total GPX files: {len(gpx_files)}, already uploaded: {len(uploaded)}, pending: {len(pending)}")

    if not pending:
        log.info("Nothing to upload!")
        return

    success = 0
    failed = 0

    for gpx_path in tqdm(pending, desc="Uploading to Strava"):
        log.info(f"Uploading {gpx_path.name}...")
        try:
            ok = upload_gpx(gpx_path, headers)
            if ok:
                mark_uploaded(gpx_path.name)
                success += 1
            else:
                failed += 1
        except requests.HTTPError as e:
            log.error(f"  HTTP error: {e}")
            failed += 1
        except Exception as e:
            log.error(f"  Unexpected error: {e}")
            failed += 1

        time.sleep(UPLOAD_DELAY)

    log.info(f"Done. Succeeded: {success}, Failed: {failed}")
    if failed:
        log.info("Re-run the script to retry failed uploads.")


if __name__ == "__main__":
    main()
