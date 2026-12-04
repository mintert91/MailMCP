"""Expose the local mail add-on through HA's authenticated native MCP server."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import llm
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import BridgeError, MailboxClient
from .const import CONF_API_TOKEN, CONF_BACKEND_URL, DOMAIN
from .llm import MailboxAPI


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    client = MailboxClient(async_get_clientsession(hass), entry.data[CONF_BACKEND_URL],
                           entry.data[CONF_API_TOKEN])
    try:
        await client.check()
    except BridgeError as err:
        raise ConfigEntryNotReady("Mailbox-Add-on ist nicht erreichbar oder lehnt das interne Token ab") from err
    api = MailboxAPI(hass=hass, id=DOMAIN, name="Mailbox MCP", requires_admin=True)
    api.client = client
    entry.async_on_unload(llm.async_register_api(hass, api))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return True
