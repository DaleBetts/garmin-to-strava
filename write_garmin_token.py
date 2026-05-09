#!/usr/bin/env python3
"""
Manually write Garmin OAuth2 token to garmin_tokens/ from browser-extracted values.
Run this once, then garmin_download.py will reuse the token without logging in.

How to get the values:
  1. Log in to connect.garmin.com in your browser
  2. Open DevTools (F12) -> Network tab
  3. Reload the page, click any request to connectapi.garmin.com
  4. In Headers, find: Authorization: Bearer <access_token>
  5. For the refresh_token and expiry values, go to:
     Application -> Local Storage -> https://connect.garmin.com
     Look for a key containing "oauth" or "token"
     OR just paste a large expires_at (unix timestamp far in future) so the
     library uses the access_token directly without refreshing.
"""

import json
import time
from pathlib import Path

TOKEN_DIR = Path("garmin_tokens")
TOKEN_DIR.mkdir(exist_ok=True)

print("Paste values from your browser (see instructions in this file's header)\n")

access_token = input("access_token (from Authorization: Bearer ... header): ").strip()
refresh_token = input("refresh_token (from localStorage, or leave blank): ").strip() or access_token

now = int(time.time())
# Default: access token valid 1 hour, refresh token valid 60 days
expires_at = now + 3600
refresh_expires_at = now + (60 * 86400)

scope = input("scope (press Enter to use default): ").strip() or "CONNECT_READ CONNECT_WRITE"
jti = input("jti (press Enter to skip): ").strip() or "manual"

oauth2 = {
    "scope": scope,
    "jti": jti,
    "token_type": "Bearer",
    "access_token": access_token,
    "refresh_token": refresh_token,
    "expires_in": 3600,
    "expires_at": expires_at,
    "refresh_token_expires_in": 60 * 86400,
    "refresh_token_expires_at": refresh_expires_at,
}

(TOKEN_DIR / "oauth2_token.json").write_text(json.dumps(oauth2, indent=4))
print(f"\nWritten to {TOKEN_DIR}/oauth2_token.json")
print("Now run: python garmin_download.py")
print("\nNote: if you also have an oauth1_token, paste it into garmin_tokens/oauth1_token.json manually.")
print("If not, the script will try oauth2 only — which may work depending on your garminconnect version.")
