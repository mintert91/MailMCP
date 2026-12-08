from homeassistant.helpers import llm as ha_llm
from homeassistant.exceptions import ConfigEntryNotReady
from .client import MailboxClient, AccountRouter, configuration
from .mail import build_tools
from .const import DOMAIN
from .llm import MailboxAPI
from .permissions import account_permissions

async def async_setup_entry(hass, entry):
    if "email" not in entry.data:
        raise ConfigEntryNotReady("Reconfigure legacy Mailbox MCP entry")
    current_permissions = lambda: account_permissions(entry.data, entry.options)
    cfg = configuration({**entry.data, **current_permissions(), "trash_folder": entry.options.get("trash_folder", "")})
    cfg["approval_scope"] = entry.entry_id
    cfg["approval_key_path"] = hass.config.path(
        ".storage", f"mailbox_mcp_{entry.entry_id}.approval.pub")
    tools = await hass.async_add_executor_job(build_tools, cfg, hass.config.path(".storage", f"mailbox_mcp_{entry.entry_id}.sqlite3"))
    if DOMAIN not in hass.data:
        router = AccountRouter()
        api = MailboxAPI(hass=hass, id=DOMAIN, name="Mail MCP", requires_admin=True)
        api.client = router
        readonly_api = MailboxAPI(
            hass=hass, id=f"{DOMAIN}_readonly", name="Mail MCP (read only)", requires_admin=True)
        readonly_api.client = router
        unregister_full = ha_llm.async_register_api(hass, api)
        try:
            unregister_readonly = ha_llm.async_register_api(hass, readonly_api)
        except Exception:
            unregister_full()
            raise

        def unregister():
            unregister_readonly()
            unregister_full()

        hass.data[DOMAIN] = (router, unregister)
    router, _ = hass.data[DOMAIN]
    router.accounts[entry.entry_id] = (cfg["email"], cfg["enable_send"], MailboxClient(hass, tools, current_permissions))
    entry.async_on_unload(entry.add_update_listener(async_options_updated))
    return True

async def async_options_updated(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)

async def async_unload_entry(hass, entry):
    router, unregister = hass.data[DOMAIN]
    router.accounts.pop(entry.entry_id, None)
    if not router.accounts:
        unregister()
        del hass.data[DOMAIN]
    return True
