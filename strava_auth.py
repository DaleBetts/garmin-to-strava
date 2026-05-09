#!/usr/bin/env python3
"""
Helper to get a Strava refresh token via OAuth.
Run this once to generate STRAVA_REFRESH_TOKEN for your .env file.

Prerequisites:
  1. Create an app at https://www.strava.com/settings/api
  2. Set the "Authorization Callback Domain" to "localhost"
  3. Put your Client ID and Client Secret in .env
  4. Run: python strava_auth.py
"""

import os
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
import requests
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.environ["STRAVA_CLIENT_ID"]
CLIENT_SECRET = os.environ["STRAVA_CLIENT_SECRET"]
REDIRECT_URI = "http://localhost:8080/callback"
AUTH_URL = (
    f"https://www.strava.com/oauth/authorize"
    f"?client_id={CLIENT_ID}"
    f"&redirect_uri={REDIRECT_URI}"
    f"&response_type=code"
    f"&scope=activity:write,activity:read_all"
)

auth_code = None


class CallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        global auth_code
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        if "code" in params:
            auth_code = params["code"][0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<h1>Auth successful! You can close this tab.</h1>")
        else:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"<h1>Missing code parameter</h1>")

    def log_message(self, format, *args):
        pass  # suppress request logs


def main():
    print(f"Opening Strava authorization URL...")
    webbrowser.open(AUTH_URL)
    print(f"If your browser didn't open, visit:\n{AUTH_URL}\n")

    server = HTTPServer(("localhost", 8080), CallbackHandler)
    print("Waiting for Strava callback on http://localhost:8080 ...")
    server.handle_request()

    if not auth_code:
        print("ERROR: No auth code received.")
        return

    resp = requests.post(
        "https://www.strava.com/oauth/token",
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "code": auth_code,
            "grant_type": "authorization_code",
        },
    )
    resp.raise_for_status()
    tokens = resp.json()

    print("\n=== Add these to your .env file ===")
    print(f"STRAVA_REFRESH_TOKEN={tokens['refresh_token']}")
    print(f"\nAccess token (expires in ~6h, not needed in .env):")
    print(f"STRAVA_ACCESS_TOKEN={tokens['access_token']}")


if __name__ == "__main__":
    main()
