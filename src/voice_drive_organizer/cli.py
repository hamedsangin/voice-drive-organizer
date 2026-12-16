"""Command-line entry point for Voice Drive Organizer."""

from __future__ import annotations

import argparse
import json
import sys

from .analyzer import GeminiAudioAnalyzer
from .config import load_settings
from .drive_client import SCOPES, GoogleDriveClient
from .pipeline import process_inbox


def cmd_process_inbox(args: argparse.Namespace) -> int:
    settings = load_settings(require_gemini=True)
    drive = GoogleDriveClient(
        oauth_json=settings.google_oauth_json,
        service_account_json=settings.google_service_account_json,
    )
    analyzer = GeminiAudioAnalyzer(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
    )
    results = process_inbox(settings, drive, analyzer, dry_run=args.dry_run)
    processed = [r for r in results if not r.skipped_duplicate]
    duplicates = [r for r in results if r.skipped_duplicate]
    print(f"Done. Processed: {len(processed)}, Duplicates moved: {len(duplicates)}")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    settings = load_settings(require_gemini=False)
    drive = GoogleDriveClient(
        oauth_json=settings.google_oauth_json,
        service_account_json=settings.google_service_account_json,
    )
    matches = drive.search_archive(settings.drive_root_folder_id, args.query, limit=args.limit)
    if not matches:
        print(f"No matches found in Google Drive for: {args.query}")
        return 0
    for idx, item in enumerate(matches, 1):
        print(f"{idx:2d}. {item['name']}")
        print(f"    Type: {item.get('mimeType', '')}")
        print(f"    Link: {item.get('webViewLink', '')}")
    return 0


def cmd_auth_helper(args: argparse.Namespace) -> int:
    """One-time interactive OAuth flow that prints a JSON string for GOOGLE_OAUTH_CREDENTIALS_JSON."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(args.client_secrets, SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    payload = {
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
    }
    print("\nCopy the JSON below into your GitHub Secret `GOOGLE_OAUTH_CREDENTIALS_JSON`:\n")
    print(json.dumps(payload))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="voice-drive-organizer",
        description="Cloud-native Google Drive voice recording organizer & AI summarizer.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_inbox = sub.add_parser(
        "process-inbox",
        help="Scan Google Drive inbox, summarize new recordings with Gemini, and file them.",
    )
    p_inbox.add_argument(
        "--dry-run",
        action="store_true",
        help="Analyze audio without moving Drive files or writing summaries/rows.",
    )
    p_inbox.set_defaults(func=cmd_process_inbox)

    p_search = sub.add_parser(
        "search",
        help="Full-text search across your Google Drive voice summaries and filenames.",
    )
    p_search.add_argument("query", help="Search query (name, topic, keyword, etc.)")
    p_search.add_argument("--limit", type=int, default=20, help="Max results (default: 20)")
    p_search.set_defaults(func=cmd_search)

    p_auth = sub.add_parser(
        "auth-helper",
        help="Run a one-time OAuth flow to generate GOOGLE_OAUTH_CREDENTIALS_JSON for GitHub Secrets.",
    )
    p_auth.add_argument(
        "--client-secrets",
        required=True,
        help="Path to downloaded Google Cloud Desktop OAuth client_secret.json",
    )
    p_auth.set_defaults(func=cmd_auth_helper)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
