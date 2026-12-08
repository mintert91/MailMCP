"""One-time, exact-draft authorization. The private key never lives in HA."""
import base64
import json
import re
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

WINDOW_SECONDS = 300
PURPOSE = "mailbox_mcp/send_draft/v1"


def approval_request(account, draft_id, payload):
    """Return a reviewable envelope, not an authorization."""
    return {"purpose": PURPOSE, "account": account, "draft_id": draft_id, "message": payload}


def action_request(account, approval_id, payload):
    return {"purpose": "mailbox_mcp/imap_action/v1", "account": account,
            "approval_id": approval_id, **payload}


def signing_bytes(request, issued):
    signed = {**request, "issued": issued}
    return json.dumps(signed, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def verify_approval(public_key, request, token):
    if not public_key or not isinstance(token, str):
        return False
    match = re.fullmatch(r"([0-9]{1,12})\.([A-Za-z0-9_-]{86})", token)
    if not match:
        return False
    issued = int(match[1])
    age = int(time.time()) - issued
    if not 0 <= age <= WINDOW_SECONDS:
        return False
    try:
        verify_key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key.strip()))
        signature = base64.urlsafe_b64decode(match[2] + "==")
        verify_key.verify(signature, signing_bytes(request, issued))
        return True
    except (ValueError, InvalidSignature):
        return False
