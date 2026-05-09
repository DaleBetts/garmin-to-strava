# Garmin → Strava Pipeline

Downloads all running activities as GPX from Garmin Connect and uploads them to Strava, skipping duplicates.

## Prerequisites

- Python 3.11+
- A [Strava API app](https://www.strava.com/settings/api)

## Setup

```bash
bash setup.sh
source .venv/bin/activate
cp .env.example .env
```

Edit `.env` with your credentials (see sections below).

---

## Garmin credentials

Add to `.env`:

```
GARMIN_EMAIL=your@email.com
GARMIN_PASSWORD=yourpassword
```

---

## Strava credentials

### 1. Create a Strava API app

1. Go to https://www.strava.com/settings/api
2. Fill in any app name/description
3. Set **Authorization Callback Domain** to `localhost`
4. Copy the **Client ID** and **Client Secret**

Add to `.env`:

```
STRAVA_CLIENT_ID=123456
STRAVA_CLIENT_SECRET=abc123...
```

### 2. Get your refresh token (one-time)

```bash
python strava_auth.py
```

This opens your browser for Strava OAuth. After authorizing, copy the printed `STRAVA_REFRESH_TOKEN` into `.env`:

```
STRAVA_REFRESH_TOKEN=def456...
```

---

## Running the pipeline

### Step 1 — Download from Garmin

```bash
python garmin_download.py
```

- Downloads all running activities as GPX to `./gpx_files/`
- On first run, Garmin will send an MFA code to your email — enter it when prompted
- Tokens are saved to `garmin_tokens/` so subsequent runs skip login entirely
- Safe to re-run: already-downloaded files are skipped

### Step 2 — Upload to Strava

```bash
python strava_upload.py
```

- Uploads all GPX files from `./gpx_files/` to Strava
- Tracks uploaded files in `uploaded.txt` — re-runs are safe and resume where they left off
- Strava duplicate detection: activities already on Strava are marked done and skipped
- Rate limiting: sleeps 12s between uploads to stay within Strava's 100 req/15min limit

For 5 years of data (~1000+ runs) expect the upload to take several hours. Leave it running in a terminal — it will resume from where it left off if interrupted.

---

## File reference

| File | Purpose |
|---|---|
| `garmin_download.py` | Download all running GPX files from Garmin Connect |
| `strava_upload.py` | Upload GPX files to Strava |
| `strava_auth.py` | One-time Strava OAuth flow to get refresh token |
| `setup.sh` | Create venv and install dependencies |
| `.env` | Your credentials (never commit this) |
| `gpx_files/` | Downloaded GPX files (gitignored) |
| `garmin_tokens/` | Saved Garmin auth tokens (gitignored) |
| `uploaded.txt` | Log of successfully uploaded files (gitignored) |
