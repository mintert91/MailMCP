# Changelog

## [0.5.1](https://github.com/mintert91/MailMCP/compare/0.5.0...0.5.1) (2026-12-08)


### Bug Fixes

* bound IMAP search header downloads ([edfebf2](https://github.com/mintert91/MailMCP/commit/edfebf236b67fd7b724fd0f8dc6408dd31b6bbff))
* bound IMAP search header downloads ([45633dc](https://github.com/mintert91/MailMCP/commit/45633dc70324d54eb5b8f2753e73751af460d3cc))
* reduce IMAP round trips for searches ([dfd137a](https://github.com/mintert91/MailMCP/commit/dfd137ae4d5a1d08bd3934783b3991e3ed8c70ab))
* reduce IMAP round trips for searches ([b2d7923](https://github.com/mintert91/MailMCP/commit/b2d7923a905ad2d0b356e3822f06442b95aa3735))
* require approval for IMAP changes and add a read-only API ([23fa3af](https://github.com/mintert91/MailMCP/commit/23fa3afd7afa33edf0bebd7515dabf73b295cadc))
* require approval for IMAP changes and add a read-only API ([e527268](https://github.com/mintert91/MailMCP/commit/e527268a52ef8a094fec8a06392cde5c74417f25))
* require independent approval before sending email ([5a90bc8](https://github.com/mintert91/MailMCP/commit/5a90bc83d2a3141f372d284cda3178521e3c4dfe))
* require independent approval before sending email ([e3ebdbc](https://github.com/mintert91/MailMCP/commit/e3ebdbc170863a6476a5600d11e54c471a2ebc50))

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
