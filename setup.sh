#!/usr/bin/env bash
set -e

echo "=== Garmin → Strava Pipeline Setup ==="

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo ""
  echo "Created .env — fill in your credentials before running the pipeline:"
  echo "  GARMIN_EMAIL / GARMIN_PASSWORD"
  echo "  STRAVA_CLIENT_ID / STRAVA_CLIENT_SECRET"
  echo "  Then run: python strava_auth.py  to get STRAVA_REFRESH_TOKEN"
else
  echo ".env already exists"
fi

echo ""
echo "Setup complete. Next steps:"
echo "  1. Edit .env with your Garmin credentials"
echo "  2. Run: python strava_auth.py  (one-time Strava OAuth)"
echo "  3. Run: python garmin_download.py  (downloads all running GPX files)"
echo "  4. Run: python strava_upload.py   (uploads to Strava, skips duplicates)"
