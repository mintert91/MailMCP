import imaplib
import smtplib
import ssl
from .mail import mailbox, addresses

class BridgeError(Exception):
    pass

class BridgeAuthError(BridgeError):
    pass

def configuration(data):
    addresses([data["email"]])
    if not data["password"] or not data["sent_folder"]:
        raise ValueError("Missing configuration")
    return {**data, "imap_host": "imap.mailbox.org", "imap_port": 993,
            "smtp_host": "smtp.mailbox.org", "smtp_port": 465}

def check_credentials(cfg):
    try:
        with mailbox(cfg, "INBOX"):
            pass
        if cfg["enable_send"]:
            with smtplib.SMTP_SSL(cfg["smtp_host"], cfg["smtp_port"], context=ssl.create_default_context(), timeout=20) as smtp:
                smtp.login(cfg["email"], cfg["password"])
    except (imaplib.IMAP4.error, smtplib.SMTPAuthenticationError) as err:
        raise BridgeAuthError("Authentication failed") from err
    except (OSError, smtplib.SMTPException, ValueError) as err:
        raise BridgeError("Mailbox unavailable") from err

class MailboxClient:
    def __init__(self, hass, tools):
        self.hass, self.tools = hass, tools

    async def call(self, name, arguments):
        if name not in self.tools:
            raise BridgeError("Unknown tool")
        try:
            result = await self.hass.async_add_executor_job(lambda: self.tools[name](**arguments))
        except Exception as err:
            raise BridgeError("Mail operation failed; verify delivery before retrying") from err
        return {"structuredContent": result if isinstance(result, dict) else {"folders": result}}
