# Third-party licensing

Mail MCP is an independent integration licensed under Apache-2.0.

| Component | License | Relationship |
| --- | --- | --- |
| [Home Assistant Core](https://github.com/home-assistant/core/blob/dev/LICENSE.md) | Apache-2.0 | Host application and native MCP API |
| [Python](https://docs.python.org/3/license.html) | PSF license and applicable bundled notices | Standard library, including IMAP, SMTP, TLS and SQLite interfaces |
| [Probatio](https://probatio.frenck.dev/project/license/) | MIT | Schema validation supplied by the host |
| [Voluptuous](https://github.com/alecthomas/voluptuous) | BSD-3-Clause | Optional fallback schema validation supplied by the host |

PDF extraction uses [pypdf](https://github.com/py-pdf/pypdf) (BSD-3-Clause), pinned to 7.2.0. The dependency is installed separately by Home Assistant and included in the CI dependency audit. The parser runs in a resource-limited subprocess.
It imports APIs supplied by Home Assistant and the Python runtime; it does not
bundle or redistribute these packages. Their original licenses and notices
remain applicable to those packages. If a future distribution bundles
dependencies, include the applicable upstream license texts and notices.

The earlier standalone add-on in the Git history used the
[official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk/blob/main/LICENSE)
(MIT). It is no longer a direct dependency of Mail MCP.

The project uses standard IMAP and SMTP protocols and does not incorporate
source code from the commercial mailmcp.ai service. Provider subscription terms,
authentication requirements and service policies are independent of this
software license.

Mail MCP is not affiliated with Home Assistant, mailbox.org or other mail providers.
