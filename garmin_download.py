#!/usr/bin/env python3
"""
Download all running GPX files from Garmin Connect.
Saves to ./gpx_files/ directory. Skips already-downloaded files.
"""

import os
import time
import logging
from pathlib import Path
from dotenv import load_dotenv
from tqdm import tqdm
import garminconnect

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

GPX_DIR = Path("gpx_files")
GPX_DIR.mkdir(exist_ok=True)

# Activity type IDs in Garmin Connect
RUNNING_TYPE_IDS = {
    "running",
    "trail_running",
    "track_running",
    "treadmill_running",
    "ultra_running",
    "virtual_run",
}


TOKEN_DIR = Path("garmin_tokens")
TOKEN_DIR.mkdir(exist_ok=True)


def get_client() -> garminconnect.Garmin:
    email = os.environ["GARMIN_EMAIL"]
    password = os.environ["GARMIN_PASSWORD"]
    client = garminconnect.Garmin(
        email, password,
        prompt_mfa=lambda: input("Enter Garmin MFA code from email: ").strip(),
    )
    # login(tokenstore=...) in 0.3.3 handles missing files gracefully:
    # loads from disk if tokens exist, otherwise does a fresh login and saves them.
    client.login(tokenstore=str(TOKEN_DIR))
    log.info("Logged in to Garmin Connect")
    return client


def fetch_all_running_activities(client: garminconnect.Garmin) -> list[dict]:
    """Page through all activities and return running ones."""
    all_activities = []
    batch_size = 100
    start = 0

    log.info("Fetching activity list from Garmin Connect...")
    while True:
        batch = client.get_activities(start, batch_size)
        if not batch:
            break
        all_activities.extend(batch)
        log.info(f"  Fetched {len(all_activities)} activities so far...")
        if len(batch) < batch_size:
            break
        start += batch_size
        time.sleep(1)  # be polite to Garmin's servers

    running = [
        a for a in all_activities
        if a.get("activityType", {}).get("typeKey", "").lower() in RUNNING_TYPE_IDS
    ]
    log.info(f"Found {len(running)} running activities out of {len(all_activities)} total")
    return running


def download_gpx(client: garminconnect.Garmin, activity: dict) -> Path | None:
    activity_id = activity["activityId"]
    name = activity.get("activityName", "run").replace("/", "-").replace(" ", "_")
    date = activity.get("startTimeLocal", "unknown")[:10]
    filename = GPX_DIR / f"{date}_{activity_id}_{name}.gpx"

    if filename.exists():
        return filename  # already downloaded

    try:
        gpx_data = client.download_activity(activity_id, dl_fmt=client.ActivityDownloadFormat.GPX)
        filename.write_bytes(gpx_data)
        return filename
    except Exception as e:
        log.warning(f"Failed to download activity {activity_id}: {e}")
        return None


def main():
    client = get_client()
    activities = fetch_all_running_activities(client)

    log.info(f"Downloading GPX files to {GPX_DIR.resolve()}")
    downloaded = 0
    skipped = 0

    for activity in tqdm(activities, desc="Downloading GPX"):
        result = download_gpx(client, activity)
        if result:
            if result.stat().st_size > 0:
                downloaded += 1
            else:
                skipped += 1
        time.sleep(0.5)  # rate limiting

    log.info(f"Done. Downloaded: {downloaded}, Skipped (already existed): {skipped}")


if __name__ == "__main__":
    main()
