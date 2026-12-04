"""Configure only the internal add-on URL/token; mail passwords stay in the add-on."""
try:
    import probatio as vol
except ImportError:
    import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .client import BridgeAuthError, BridgeError, MailboxClient
from .const import CONF_API_TOKEN, CONF_BACKEND_URL, DEFAULT_URL, DOMAIN


class MailboxConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors = {}
        if user_input is not None:
            try:
                client = MailboxClient(async_get_clientsession(self.hass),
                    user_input[CONF_BACKEND_URL], user_input[CONF_API_TOKEN])
                await client.check()
            except BridgeAuthError:
                errors["base"] = "invalid_auth"
            except ValueError:
                errors["base"] = "invalid_config"
            except BridgeError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title="Mailbox MCP", data={
                    CONF_BACKEND_URL: client.url, CONF_API_TOKEN: user_input[CONF_API_TOKEN]})
        return self.async_show_form(step_id="user", errors=errors, data_schema=vol.Schema({
            vol.Required(CONF_BACKEND_URL, default=DEFAULT_URL): str,
            vol.Required(CONF_API_TOKEN): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        }))

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            try:
                client = MailboxClient(async_get_clientsession(self.hass),
                    user_input[CONF_BACKEND_URL], user_input[CONF_API_TOKEN])
                await client.check()
            except BridgeAuthError:
                errors["base"] = "invalid_auth"
            except ValueError:
                errors["base"] = "invalid_config"
            except BridgeError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(entry, data_updates={
                    CONF_BACKEND_URL: client.url, CONF_API_TOKEN: user_input[CONF_API_TOKEN]})
        return self.async_show_form(step_id="reconfigure", errors=errors, data_schema=vol.Schema({
            vol.Required(CONF_BACKEND_URL, default=entry.data[CONF_BACKEND_URL]): str,
            vol.Required(CONF_API_TOKEN): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        }))
