# Mailbox MCP

Home Assistant Integration für mailbox.org. Kein Add-on oder Docker erforderlich. Der native HA-MCP-Server übernimmt OAuth und Refresh-Tokens über Nabu Casa.

1. Privates Repository als ZIP herunterladen: https://github.com/mintert91/MailMCP/archive/refs/heads/main.zip (bei GitHub anmelden). Den enthaltenen Ordner `custom_components/mailbox_mcp` nach `/config/custom_components/mailbox_mcp` kopieren. HACS und der Marketplace unterstützen keine privaten Repositories. Falls du das Repository später öffentlich machst, kannst du es als benutzerdefinierte Integration im Marketplace hinzufügen.
2. Home Assistant neu starten (Core 2026.12 oder neuer).
3. Native Integration Model Context Protocol aktivieren.
4. Einstellungen → Geräte & Dienste → Integration hinzufügen → Mailbox MCP. Mailadresse, Passwort (bei 2FA App-Passwort), Gesendet-Ordner und Versandfreigabe eingeben. IMAP und optional SMTP werden ohne Versand geprüft.
5. ChatGPT: MCP-URL `https://DEINE-ADRESSE.ui.nabu.casa/api/mcp/mailbox_mcp`, OAuth, Anmeldung als HA-Administrator.

Mail-Werkzeuge: Ordner auflisten, suchen, lesen, Textentwurf erstellen und versenden. Versand erst auf ausdrücklichen Nutzerauftrag; diese Regel ist keine technisch verifizierte menschliche Freigabe. Persistenter Schutz vor doppeltem Versand eines Entwurfs; unbekannte Zustellung vor erneuten Versuchen prüfen. Ein Postfach, ASCII-Suchfilter, keine Anhänge. Zugriff für aktive HA-Administratoren; OAuth hat die Rechte des HA-Benutzers, keinen isolierten Mail-Scope. Der HA-Haupt-MCP-Endpunkt kann Mail-Werkzeuge ebenfalls anbieten, wenn alle APIs freigegeben sind. Zugangsdaten im HA-Konfigurationseintrag, Entwürfe in .storage; Backups schützen.

Umstieg von 0.2: altes Add-on stoppen, Integration neu konfigurieren; alte Entwürfe werden nicht übernommen.

Tests: `python -m unittest discover -s tests -v`. Live-Test in Home Assistant noch ausstehend.
