from homeassistant.helpers import llm
from homeassistant.exceptions import ConfigEntryNotReady
from .client import MailboxClient, configuration
from .mail import build_tools
from .const import DOMAIN
from .llm import MailboxAPI

async def async_setup_entry(hass, entry):
    if "email" not in entry.data:
        raise ConfigEntryNotReady("Reconfigure legacy Mailbox MCP entry")
    cfg = configuration(entry.data)
    tools = await hass.async_add_executor_job(build_tools, cfg, hass.config.path(".storage", f"mailbox_mcp_{entry.entry_id}.sqlite3"))
    api = MailboxAPI(hass=hass, id=DOMAIN, name="Mailbox MCP", requires_admin=True)
    api.client = MailboxClient(hass, tools)
    entry.async_on_unload(llm.async_register_api(hass, api))
    return True

async def async_unload_entry(hass, entry):
    return True
