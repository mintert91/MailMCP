import imaplib
import smtplib
import ssl
from .mail import mailbox, addresses, smtp_connection, SearchError
from .permissions import ACTION_PERMISSIONS

class BridgeError(Exception):
    pass

class BridgeAuthError(BridgeError):
    pass

def configuration(data):
    addresses([data["email"]])
    if not data["password"] or not data["sent_folder"]:
        raise ValueError("Missing configuration")
    cfg = {"imap_host": "imap.mailbox.org", "imap_port": 993,
           "smtp_host": "smtp.mailbox.org", "smtp_port": 465,
           "smtp_security": "tls", **data}
    for key in ("imap_host", "smtp_host"):
        if (key == "imap_host" or cfg["enable_send"]) and not cfg[key].strip():
            raise ValueError("Server host required")
    if cfg["smtp_security"] not in ("tls", "starttls"):
        raise ValueError("Unsupported SMTP security")
    return cfg

def check_credentials(cfg):
    try:
        with mailbox(cfg, "INBOX"):
            pass
        if cfg["enable_send"]:
            with smtp_connection(cfg) as smtp:
                smtp.login(cfg.get("smtp_username") or cfg.get("imap_username") or cfg["email"], cfg.get("smtp_password") or cfg["password"])
    except (imaplib.IMAP4.error, smtplib.SMTPAuthenticationError) as err:
        raise BridgeAuthError("Authentication failed") from err
    except (OSError, smtplib.SMTPException, ValueError) as err:
        raise BridgeError("Mailbox unavailable") from err

class MailboxClient:
    def __init__(self, hass, tools, permission_source=None):
        self.hass, self.tools = hass, tools
        self._permission_source = permission_source or (lambda: {})

    @property
    def permissions(self):
        return self._permission_source()

    def _check_permission(self, name):
        required = ACTION_PERMISSIONS.get(name)
        if required and self.permissions.get(required) is not True:
            raise BridgeError("This operation is disabled for this account")

    async def call(self, name, arguments):
        if name not in self.tools:
            raise BridgeError("Unknown tool")
        self._check_permission(name)
        def execute():
            # Recheck after queued work reaches the executor, before any IMAP/SMTP I/O.
            self._check_permission(name)
            return self.tools[name](**arguments)
        try:
            result = await self.hass.async_add_executor_job(execute)
        except SearchError as err:
            raise BridgeError(str(err)) from err
        except BridgeError:
            raise
        except Exception as err:
            raise BridgeError("Mail operation failed; verify delivery before retrying") from err
        return {"structuredContent": result if isinstance(result, dict) else {"folders": result}}


class AccountRouter:
    def __init__(self):
        self.accounts = {}

    async def call(self, name, arguments):
        if name == "list_accounts":
            return {"structuredContent": {"accounts": [
                {"account_id": key, "email": email,
                 "enable_send": client.permissions.get("enable_send", False),
                 "permissions": client.permissions}
                for key, (email, enabled, client) in self.accounts.items()]}}
        args = dict(arguments)
        account = args.pop("account_id", None)
        if account not in self.accounts:
            raise BridgeError("Select a valid account_id from list_accounts")
        result = await self.accounts[account][2].call(name, args)
        if name == "search_mail":
            data = result["structuredContent"]
            for message in data.get("messages", []):
                message["account_id"] = account
        return result
