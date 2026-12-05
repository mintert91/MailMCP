# Changelog

## [0.5.0](https://github.com/mintert91/MailMCP/compare/0.4.1...0.5.0) (2026-12-05)

### Features

- Configure independent per-account permissions without re-entering credentials.
- Move messages between folders and to a configurable or detected Trash folder.
- Mark messages as read or unread while preserving other flags.
- Read plain-text and PDF attachments, with bounded raw attachment retrieval.
- Search with Unicode, date ranges, recipient filters and multi-folder pagination.

### Fixes

- Fix Home Assistant LLM helper shadowing during integration setup.
- Update the isolated setup regression test for account options and permissions.

### Continuous Integration

- Require runtime dependency license compliance alongside security and integration checks.

## [0.4.1](https://github.com/mintert91/MailMCP/compare/0.4.0...0.4.1) (2026-12-05)


### Bug Fixes

* order integration manifest keys for Hassfest ([095cbb6](https://github.com/mintert91/MailMCP/commit/095cbb6ad9e56bb2844085171076c9cfe8e1a91b))


### Continuous Integration

* configure validation, security audit and automated releases ([7829e54](https://github.com/mintert91/MailMCP/commit/7829e54ce8fe8af5d33d3149abe0b56d8ade3257))

## 0.4.0

- Configurable IMAP and SMTP providers with multiple accounts.
- Native Home Assistant MCP endpoint and OAuth authentication.
- Separate draft storage and explicit account selection.
