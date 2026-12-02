"""One-time interactive OAuth consent for the ``oauth`` auth mode.

Sign in as a Google user who can edit the target sheet:

    GOOGLE_AUTH_MODE=oauth python -m slack_sheet_sync.google_oauth_setup

For an SSH session, use --no-browser and forward the chosen --port from your browser's
machine. The setup writes an authorized-user token to GOOGLE_OAUTH_TOKEN_FILE.
"""

from __future__ import annotations

import argparse
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

from .config import Config, ConfigError
from .google_auth import SCOPES


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Authorize YASS to access Google Sheets.")
    parser.add_argument("--no-browser", action="store_true", help="Print the sign-in URL.")
    parser.add_argument("--port", type=int, default=0, help="Local callback port (0 picks one).")
    args = parser.parse_args(argv)

    try:
        config = Config.from_env()
    except ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 2

    if config.auth_mode != "oauth":
        print("GOOGLE_AUTH_MODE is not 'oauth'; nothing to do.", file=sys.stderr)
        return 1

    flow = InstalledAppFlow.from_client_secrets_file(config.google_oauth_client_file, SCOPES)
    creds = flow.run_local_server(
        host="127.0.0.1", port=args.port, open_browser=not args.no_browser, prompt="consent"
    )
    if not creds.refresh_token:
        print("Google did not return a refresh token. Run consent again.", file=sys.stderr)
        return 1

    with open(config.google_oauth_token_file, "w") as handle:
        handle.write(creds.to_json())

    print(f"Saved authorized-user token to {config.google_oauth_token_file}")
    print("Keep this file private (chmod 600).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
