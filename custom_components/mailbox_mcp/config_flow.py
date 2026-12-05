try:
    import probatio as vol
except ImportError:
    import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from .client import configuration, check_credentials, BridgeError, BridgeAuthError
from .const import DOMAIN

class MailboxConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self._form("user", user_input)

    async def async_step_reconfigure(self, user_input=None):
        return await self._form("reconfigure", user_input, self._get_reconfigure_entry())

    async def _form(self, step, user_input, entry=None):
        errors = {}
        old = entry.data if entry else {}
        if user_input is not None:
            try:
                cfg = configuration(user_input)
                await self.hass.async_add_executor_job(check_credentials, cfg)
            except BridgeAuthError:
                errors["base"] = "invalid_auth"
            except ValueError:
                errors["base"] = "invalid_config"
            except BridgeError:
                errors["base"] = "cannot_connect"
            else:
                if not entry:
                    await self.async_set_unique_id(cfg["imap_host"].lower() + ":" + str(cfg["imap_port"]) + ":" + (cfg.get("imap_username") or cfg["email"]))
                    self._abort_if_unique_id_configured()
                if entry:
                    # Do not change mailbox identity on an existing draft database.
                    previous = configuration(entry.data) if "email" in entry.data else None
                    if previous and any(previous.get(key) != cfg.get(key) for key in ("email", "imap_host", "imap_port", "imap_username")):
                        return self.async_abort(reason="account_identity_changed")
                    return self.async_update_reload_and_abort(entry, data=user_input)
                return self.async_create_entry(title=cfg["email"], data=user_input)
        return self.async_show_form(step_id=step, errors=errors, data_schema=vol.Schema({
            vol.Required("imap_host", default=old.get("imap_host", "imap.mailbox.org")): str,
            vol.Required("imap_port", default=old.get("imap_port", 993)): vol.All(int, vol.Range(min=1, max=65535)),
            vol.Optional("imap_username", default=old.get("imap_username", "")): str,
            vol.Optional("smtp_host", default=old.get("smtp_host", "smtp.mailbox.org")): str,
            vol.Required("smtp_port", default=old.get("smtp_port", 465)): vol.All(int, vol.Range(min=1, max=65535)),
            vol.Required("smtp_security", default=old.get("smtp_security", "tls")): vol.In(["tls", "starttls"]),
            vol.Optional("smtp_username", default=old.get("smtp_username", "")): str,
            vol.Optional("smtp_password"): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
            vol.Required("email", default=old.get("email", "")): str,
            vol.Required("password"): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
            vol.Required("sent_folder", default=old.get("sent_folder", "Sent")): str,
            vol.Required("enable_send", default=old.get("enable_send", True)): bool,
        }))
