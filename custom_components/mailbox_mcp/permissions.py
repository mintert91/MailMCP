"""Account-specific policy, independent of stored server credentials."""
PERMISSION_KEYS = ("enable_send", "enable_move", "enable_trash", "enable_mark_read")
ACTION_PERMISSIONS = {
    "create_draft": "enable_send",
    "send_draft": "enable_send",
    "move_mail": "enable_move",
    "trash_mail": "enable_trash",
    "mark_mail_read": "enable_mark_read",
}


def account_permissions(data, options):
    """Preserve legacy sending settings; new mutations are disabled by default."""
    defaults = {key: False for key in PERMISSION_KEYS}
    defaults["enable_send"] = data.get("enable_send", True) is True
    return {key: options.get(key, defaults[key]) is True for key in PERMISSION_KEYS}


def permission_options(data, previous, submitted):
    """Merge only known boolean settings; credentials can never enter options."""
    if set(submitted) - set(PERMISSION_KEYS):
        raise ValueError("Unknown permission setting")
    if any(type(value) is not bool for value in submitted.values()):
        raise ValueError("Permission values must be boolean")
    return {**account_permissions(data, previous), **submitted}
