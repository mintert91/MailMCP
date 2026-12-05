# Changelog

## [0.4.1](https://github.com/mintert91/MailMCP/compare/0.5.0...0.4.1) (2026-12-05)


### Features

* configure account permissions without re-entering credentials ([f38f0a3](https://github.com/mintert91/MailMCP/commit/f38f0a3ab613aaa1f266835deffc49d1d45f281a))
* configure account permissions without re-entering credentials ([d3d702e](https://github.com/mintert91/MailMCP/commit/d3d702e41e59061a77945c86de7be23d8b15f0f1))
* extend mail search with Unicode filters and folder pagination ([c4ebaaa](https://github.com/mintert91/MailMCP/commit/c4ebaaa7d6aa89b8639acfefca719844bf14da59))
* extend mail search with Unicode, date range and folder pagination ([bfef0ae](https://github.com/mintert91/MailMCP/commit/bfef0ae32cc73afa51de194ef58d349ace0ddaa2))
* mark mail read or unread while preserving other flags ([d65d48a](https://github.com/mintert91/MailMCP/commit/d65d48a2c7edfef55b15348335337107d17b8967))
* mark mail read or unread without changing other flags ([b04ca84](https://github.com/mintert91/MailMCP/commit/b04ca844630ad12eeaafcb9ae0d9f39163395739))
* move email messages safely between IMAP folders ([7925f07](https://github.com/mintert91/MailMCP/commit/7925f0767be51721a627451567175160460ca461))
* move mail safely within an account using UID MOVE ([b283c94](https://github.com/mintert91/MailMCP/commit/b283c942e583bcf2970a796e531b7668efeed57c))
* move mail to a configurable or detected account Trash folder ([42de95d](https://github.com/mintert91/MailMCP/commit/42de95dd56c3757d1022639108f8b26f868047a4))
* move messages to account Trash without permanent deletion ([9dcdeb1](https://github.com/mintert91/MailMCP/commit/9dcdeb1b3d82df6102bd6406514f26af2e188dc7))
* read email attachment contents through MCP ([5d659d8](https://github.com/mintert91/MailMCP/commit/5d659d8f6cf30bb01ed6ee2ef4ae9ac83ba575fa))
* read email attachments with bounded text extraction ([db5230e](https://github.com/mintert91/MailMCP/commit/db5230e095f0e5f1c0d2032717f77c94369f30a0))


### Bug Fixes

* avoid LLM module shadowing during integration setup ([76d74c1](https://github.com/mintert91/MailMCP/commit/76d74c1f3c697a2c4d213a8cec0807dc991040e8))
* avoid shadowing Home Assistant LLM helper during setup ([29e6e6a](https://github.com/mintert91/MailMCP/commit/29e6e6ae562b5fe576cc018044ecb89f1e273a47))
* order integration manifest keys for Hassfest ([095cbb6](https://github.com/mintert91/MailMCP/commit/095cbb6ad9e56bb2844085171076c9cfe8e1a91b))


### Continuous Integration

* configure validation, security audit and automated releases ([7829e54](https://github.com/mintert91/MailMCP/commit/7829e54ce8fe8af5d33d3149abe0b56d8ade3257))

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
