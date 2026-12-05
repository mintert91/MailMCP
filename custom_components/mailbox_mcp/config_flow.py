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
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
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
                if entry:
                    return self.async_update_reload_and_abort(entry, data=user_input)
                return self.async_create_entry(title="Mailbox MCP", data=user_input)
        return self.async_show_form(step_id=step, errors=errors, data_schema=vol.Schema({
            vol.Required("email", default=old.get("email", "")): str,
            vol.Required("password"): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
            vol.Required("sent_folder", default=old.get("sent_folder", "Sent")): str,
            vol.Required("enable_send", default=old.get("enable_send", True)): bool,
        }))
