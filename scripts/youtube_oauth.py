#!/usr/bin/env python3
"""One-time YouTube OAuth. Opens a browser and writes data/credentials/youtube_token.json."""
from clipforge.publish.youtube import _build
from clipforge.config import settings

if __name__ == "__main__":
    secret = settings.credentials_dir / "client_secret.json"
    if not secret.exists():
        raise SystemExit(
            f"Missing {secret}\n"
            "Create a Google OAuth *Desktop app* client and save the JSON there. "
            "See docs/CREDENTIALS.md."
        )
    _build()
    print("YouTube authorised. Token saved to", settings.credentials_dir / "youtube_token.json")
