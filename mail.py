"""
mail.py — Gmail API Email Module

Sends and drafts email via Gmail API using OAuth 2.0.
One-time setup: python mail.py auth

Usage:
    python mail.py auth                           # One-time OAuth setup
    python mail.py send <to> <subject> <body>     # Send immediately
    python mail.py draft <to> <subject> <body>    # Save to Drafts, return message_id
    python mail.py send-draft <message_id>        # Send a saved draft

Output: JSON to stdout.

Approval gate: 'send' and 'send-draft' must only be called after explicit user approval.
"""

import sys
import json
import argparse
import base64
from pathlib import Path
from email.mime.text import MIMEText

# Force UTF-8 output on Windows terminals
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).parent
TOKEN_FILE = REPO_ROOT / "token.json"
SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]


def _fail(message: str):
    print(json.dumps({"error": message}))
    sys.exit(1)


def _find_credentials_file() -> Path:
    """Find the client_secret JSON file in the repo root."""
    matches = list(REPO_ROOT.glob("client_secret*.json"))
    if not matches:
        _fail(
            "No client_secret*.json file found in repo root. "
            "Download it from Google Cloud Console → APIs & Services → Credentials."
        )
    return matches[0]


def _get_service():
    """Return an authenticated Gmail API service, refreshing token if needed."""
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
    except ImportError:
        _fail("Missing dependencies. Run: pip install google-auth-oauthlib google-api-python-client")

    if not TOKEN_FILE.exists():
        _fail(
            "Not authenticated. Run: python mail.py auth\n"
            "Complete the OAuth flow in your browser, then retry."
        )

    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        else:
            _fail("Token expired and cannot refresh. Re-run: python mail.py auth")

    return build("gmail", "v1", credentials=creds)


def _build_mime(to: str, subject: str, body: str) -> str:
    """Build a base64url-encoded RFC 2822 message."""
    msg = MIMEText(body)
    msg["to"] = to
    msg["subject"] = subject
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
    return raw


def cmd_auth(_args):
    """Run the OAuth flow. Opens a browser. Saves token.json on completion."""
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        _fail("Missing dependency. Run: pip install google-auth-oauthlib")

    credentials_file = _find_credentials_file()
    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_file), SCOPES)

    print(json.dumps({"status": "opening_browser", "message": "Complete the OAuth flow in your browser..."}))

    creds = flow.run_local_server(port=0)
    TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")

    print(json.dumps({
        "status": "auth_complete",
        "token_file": str(TOKEN_FILE),
        "message": "Authentication successful. token.json saved.",
    }))


def cmd_send(args):
    """
    Send an email immediately.
    APPROVAL GATE: Only call this after explicit user approval.
    """
    service = _get_service()
    raw = _build_mime(args.to, args.subject, args.body)

    try:
        result = service.users().messages().send(
            userId="me",
            body={"raw": raw},
        ).execute()
    except Exception as e:
        _fail(f"Send failed: {e}")

    print(json.dumps({
        "status": "sent",
        "message_id": result.get("id"),
        "to": args.to,
        "subject": args.subject,
    }))


def cmd_draft(args):
    """Save a message to Gmail Drafts. Returns the draft ID for later sending."""
    service = _get_service()
    raw = _build_mime(args.to, args.subject, args.body)

    try:
        result = service.users().drafts().create(
            userId="me",
            body={"message": {"raw": raw}},
        ).execute()
    except Exception as e:
        _fail(f"Draft creation failed: {e}")

    print(json.dumps({
        "status": "draft_saved",
        "draft_id": result.get("id"),
        "to": args.to,
        "subject": args.subject,
        "message": "Draft saved to Gmail. Send with: python mail.py send-draft <draft_id>",
    }))


def cmd_send_draft(args):
    """
    Send a saved Gmail draft by draft ID.
    APPROVAL GATE: Only call this after explicit user approval.
    """
    service = _get_service()

    try:
        result = service.users().drafts().send(
            userId="me",
            body={"id": args.draft_id},
        ).execute()
    except Exception as e:
        _fail(f"Send draft failed: {e}")

    print(json.dumps({
        "status": "sent",
        "draft_id": args.draft_id,
        "message_id": result.get("id"),
    }))


def main():
    parser = argparse.ArgumentParser(description="Gmail API email module")
    sub = parser.add_subparsers(dest="command", required=True)

    # auth
    sub.add_parser("auth", help="One-time OAuth setup — opens browser")

    # send
    p_send = sub.add_parser("send", help="Send an email immediately (requires explicit approval)")
    p_send.add_argument("to")
    p_send.add_argument("subject")
    p_send.add_argument("body")

    # draft
    p_draft = sub.add_parser("draft", help="Save a draft to Gmail Drafts")
    p_draft.add_argument("to")
    p_draft.add_argument("subject")
    p_draft.add_argument("body")

    # send-draft
    p_send_draft = sub.add_parser("send-draft", help="Send a saved draft (requires explicit approval)")
    p_send_draft.add_argument("draft_id")

    args = parser.parse_args()

    if args.command == "auth":
        cmd_auth(args)
    elif args.command == "send":
        cmd_send(args)
    elif args.command == "draft":
        cmd_draft(args)
    elif args.command == "send-draft":
        cmd_send_draft(args)


if __name__ == "__main__":
    main()
