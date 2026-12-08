#!/usr/bin/env python3
"""Review and authorize a MailMCP draft on your own trusted computer."""
import argparse
import base64
import json
import os
import sys
import time
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for name in ("init", "approve"):
        command = modes.add_parser(name)
        command.add_argument("key", type=Path)
        if name == "approve":
            command.add_argument("request", type=Path)
    args = parser.parse_args()
    if args.mode == "init":
        private = Ed25519PrivateKey.generate()
        with os.fdopen(os.open(args.key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as file:
            file.write(private.private_bytes_raw())
        print(private.public_key().public_bytes_raw().hex())
        return
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        parser.error("Approval requires an interactive terminal")
    request = json.loads(args.request.read_text(encoding="utf-8"))
    if not isinstance(request, dict):
        parser.error("Invalid MailMCP approval request")
    if request.get("purpose") == "mailbox_mcp/send_draft/v1":
        valid = (set(request) == {"purpose", "account", "draft_id", "message"}
                 and isinstance(request["message"], dict)
                 and set(request["message"]) == {"from", "to", "cc", "bcc", "subject", "body"})
    elif request.get("purpose") == "mailbox_mcp/imap_action/v1":
        valid = (set(request) == {"purpose", "account", "approval_id", "action", "arguments"}
                 and request["action"] in ("move_mail", "trash_mail", "mark_mail_read")
                 and isinstance(request["arguments"], dict)
                 and set(request["arguments"]) == {"uid", "uidvalidity", "folder",
                    "read" if request["action"] == "mark_mail_read" else "destination"})
    else:
        valid = False
    if not valid:
        parser.error("Invalid MailMCP approval request")
    # JSON escapes control characters, bidi overrides and terminal escapes instead
    # of hiding or rendering them. It prints every value, including Bcc.
    print(json.dumps(request, ensure_ascii=True, indent=2), file=sys.stderr)
    print("Type APPROVE to authorize exactly the operation shown above: ", end="", file=sys.stderr, flush=True)
    if input() != "APPROVE":
        parser.exit(1, "Not approved.\n")
    private = Ed25519PrivateKey.from_private_bytes(args.key.read_bytes())
    issued = int(time.time())
    signed = json.dumps({**request, "issued": issued}, sort_keys=True,
                        separators=(",", ":"), ensure_ascii=True).encode("ascii")
    token = base64.urlsafe_b64encode(private.sign(signed)).decode("ascii").rstrip("=")
    print(f"{issued}.{token}")


if __name__ == "__main__":
    main()
