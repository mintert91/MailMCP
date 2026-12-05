"""Account-specific policy, independent of stored server credentials."""
PERMISSION_KEYS = ("enable_send", "enable_move", "enable_trash", "enable_mark_read", "enable_attachments")
ACTION_PERMISSIONS = {
    "create_draft": "enable_send",
    "send_draft": "enable_send",
    "move_mail": "enable_move",
    "trash_mail": "enable_trash",
    "read_attachment": "enable_attachments",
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


def account_options(data, previous, submitted):
    """Validate settings without allowing server credentials into options."""
    permissions = {key: value for key, value in submitted.items() if key != "trash_folder"}
    result = permission_options(data, previous, permissions)
    folder = submitted.get("trash_folder", previous.get("trash_folder", ""))
    if not isinstance(folder, str) or any(c in folder for c in "\r\n\x00") or not folder.isascii():
        raise ValueError("Use a raw ASCII IMAP folder name")
    return {**result, "trash_folder": folder}
