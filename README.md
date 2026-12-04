# Mailbox MCP

Eigener Mail-MCP für mailbox.org: Home-Assistant-OS-Add-on für IMAP/SMTP plus
Custom Integration für Zugriff über die vorhandene Nabu-Casa-URL.

## Verbindung

ChatGPT verbindet sich über Nabu Casa mit dem nativen Home-Assistant-MCP-Server.
Die Integration leitet Mail-Aufrufe lokal an das Add-on weiter; nur dieses greift auf mailbox.org zu.

Der öffentliche MCP-Endpunkt ist:

```text
https://DEINE-ADRESSE.ui.nabu.casa/api/mcp/mailbox_mcp
```

Home Assistant übernimmt den OAuth-Login, PKCE, Ausstellung und Prüfung von
Access-Tokens sowie die Erneuerung über Refresh-Tokens. Es gibt keinen zusätzlichen
OAuth-Server im Add-on und keinen zusätzlichen öffentlichen Port.
Die Integration registriert die API-ID `mailbox_mcp` beim nativen MCP-Server.
Dieser einzelne Endpunkt bietet nur die Mail-Werkzeuge an.

**Voraussetzung:** aktuelles Home Assistant Core mit nativer MCP-OAuth-Unterstützung,
`llm.ToolAnnotations`, `llm.ToolResult` und individuellen `/api/mcp/<API-ID>`-Endpunkten.
Die Implementierung orientiert sich am dokumentierten API-Vertrag im Dezember 2026;
für ältere Core-Versionen ist die Kompatibilität nicht zugesichert.

## Funktionen

| Öffentliches Werkzeug | Funktion |
| --- | --- |
| `mailbox_mcp__list_folders` | IMAP-Ordner auflisten |
| `mailbox_mcp__search_mail` | Nach Text, Absender, Betreff, Datum oder ungelesenen Nachrichten suchen |
| `mailbox_mcp__read_mail` | E-Mail lesen, ohne sie als gelesen zu markieren |
| `mailbox_mcp__create_draft` | Text-E-Mail mit An, CC und BCC vorbereiten |
| `mailbox_mcp__send_draft` | Entwurf senden und im Gesendet-Ordner ablegen |

## Privates GitHub-Repository als Add-on-Quelle

Private Repository-URL: `https://github.com/mintert91/MailMCP`.
Die Datei `repository.yaml` im Hauptverzeichnis macht das Repository als
Add-on-Quelle erkennbar. Ein privates Repository benötigt zusätzlich einen
authentifizierten Git-Zugriff des Home-Assistant-Supervisors; die bloße URL
und die ChatGPT-GitHub-Verbindung reichen dafür nicht. Das Repository bleibt privat.
Alternativ ist die folgende lokale Installation möglich.

Der Add-on-Store installiert nur das Add-on. Die begleitende Custom Integration
muss zusätzlich nach `/config/custom_components/mailbox_mcp` kopiert werden.
Bei Repository-Installation unterscheidet sich der interne Add-on-Hostname vom
lokalen Standard `local-mailbox-mcp`; diesen bei der Einrichtung entsprechend anpassen.

## 1. Add-on installieren

1. Den Unterordner `mailbox_mcp` nach `/addons/mailbox_mcp` auf dem HA-Host kopieren,
   z. B. per Samba oder SSH.
2. In **Einstellungen → Add-ons → Add-on-Store** nach Updates suchen/neu laden.
   Unter **Lokale Add-ons** „Mailbox MCP“ installieren.
3. Unter **Konfiguration** die vollständige mailbox.org-Adresse als `email`, das
   Mail-Passwort als `password` und ein eigenes zufälliges `api_token` eintragen.
   Bei Zwei-Faktor-Anmeldung ein mailbox.org-App-Passwort verwenden.
4. Internes Token erzeugen:
   `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'`.
   Mindestens 32 Zeichen sind erforderlich.
5. `sent_folder` anpassen, falls dein Gesendet-Ordner anders heißt. `enable_send: false`
   sperrt Entwurf und Versand. Add-on starten.

IMAP verwendet TLS auf Port 993, SMTP TLS auf Port 465. Mail-Zugangsdaten liegen nur
in der Add-on-Konfiguration. Der Host-Port 8000 ist standardmäßig **nicht freigegeben**;
HA Core erreicht das Add-on über das interne Supervisor-Netz.

## 2. Integration installieren

1. Den Projektordner `custom_components/mailbox_mcp` nach
   `/config/custom_components/mailbox_mcp` in Home Assistant kopieren.
2. Home Assistant neu starten.
3. Die native Integration **Model Context Protocol** aktivieren/einrichten, falls sie
   noch nicht eingerichtet ist. Nicht mit **Model Context Protocol Client** verwechseln.
4. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** „Mailbox MCP“ wählen.
5. Die interne Add-on-URL `http://local-mailbox-mcp:8000/mcp` und dasselbe `api_token`
   wie im Add-on eintragen. Das Formular prüft Verbindung und Werkzeugliste.
   Bei Installation aus einem anderen Add-on-Repository den entsprechenden internen
   Add-on-Hostnamen verwenden. Der Standard gilt für ein lokales Add-on.
6. Das Token ist ausschließlich für **HA → Add-on**. Es ist weder dein Mail-Passwort
   noch das OAuth-Token, das ChatGPT verwendet. Änderungen sind über **Neu konfigurieren**
   möglich.

Die API benötigt ein aktives Home-Assistant-Administratorkonto. Sie prüft dies auch
vor jedem Werkzeugaufruf. Ein separater nicht administrativer Mail-Benutzer wird
von dieser ersten Integration nicht unterstützt.

**Bestehende MCP-Verbindungen:** Falls der Haupt-Endpunkt `/api/mcp` auf „alle
AI-Werkzeuge“ eingestellt ist, kann er auch die neu registrierte Mail-API enthalten.
Für die bestehende Smart-Home-Verbindung die gewünschten APIs ausdrücklich auswählen,
falls dort keine Mail-Werkzeuge angeboten werden sollen.

## 3. ChatGPT mit OAuth verbinden

- MCP-URL: `https://DEINE-ADRESSE.ui.nabu.casa/api/mcp/mailbox_mcp`
- Authentifizierung: **OAuth**.
- Im Anmeldefenster bei deiner Home-Assistant-Instanz mit einem Administrator anmelden.
- Kein statisches Add-on-Token in ChatGPT eintragen.

Die OAuth-Discovery und Token-Endpunkte kommen vom nativen Home Assistant MCP-Server.
Nach Ablauf eines Access-Tokens kann der Client mit dem Refresh-Token ein neues
anfordern. Widerruf, Ablauf des Refresh-Tokens oder gesperrte Benutzer erfordern
gegebenenfalls eine neue Anmeldung. Der Client muss den Refresh selbst ausführen;
das Add-on erneuert keine ChatGPT-Tokens.

Die Nabu-Casa-Fernzugriffs-URL muss aktiv sein. Die Integration benötigt weder einen
zusätzlichen Reverse Proxy noch einen öffentlichen Add-on-Port. Die OAuth-Anmeldung
ist eine Home-Assistant-Autorisierung mit den Rechten dieses HA-Benutzers, kein neu
eingeführter, technisch ausschließlich auf Mail eingeschränkter OAuth-Scope.

## Versand und Datenhaltung

Der Client soll den vollständigen Entwurf anzeigen und erst auf Versandauftrag des
Nutzers `send_draft` mit `confirmation: SEND` aufrufen. Das ist eine Client-Regel,
keine technisch verifizierte menschliche Freigabe.

Entwürfe liegen in `/data/drafts.sqlite3`, verfallen nach 24 Stunden und überstehen
Neustarts. Eine atomare Statusänderung verhindert erneuten Versand desselben Entwurfs.
Bei einem Verbindungsabbruch kann der Zustellstatus unklar sein: Postfach prüfen
und nicht blind einen neuen Entwurf senden. Das gilt auch für `sending` nach einem
Absturz. Die HA-Integration wiederholt keine Anfragen automatisch.

Nach Abschluss wird der Text aus dem Datenbankeintrag entfernt; HA-Backups können
Zugangsdaten und Entwürfe enthalten. Das interne Token liegt zusätzlich im
Konfigurationseintrag der Integration. Es wird nicht an ChatGPT weitergereicht.

## Entwicklung und Tests

```sh
python3 -m venv .venv
.venv/bin/pip install -r mailbox_mcp/requirements.txt httpx
.venv/bin/python -m unittest discover -s mailbox_mcp/tests -v
.venv/bin/python -m unittest discover -s tests -v
```

Ohne installierte Pakete laufen die Mail-Logik- und Bridge-Transporttests mit der
Python-Standardbibliothek. Die zusätzlichen echten SDK- und HA-Vertragstests werden
dann ausdrücklich übersprungen. CI enthält getrennte Jobs für das Add-on (mit SDK,
Docker-Build) und die Integration (mit Home Assistant Core).

Lokaler Add-on-Start mit nicht versionierter `options.json`:

```sh
MAILBOX_OPTIONS="$PWD/options.json" MAILBOX_DRAFT_DB="$PWD/drafts.sqlite3" .venv/bin/python mailbox_mcp/app.py
```

Noch kein bestätigter Live-Test gegen mailbox.org, HA OS oder den Nabu-Casa-OAuth-Flow.
Die Versionierung erfolgt im privaten GitHub-Repository `mintert91/MailMCP`.
Eine lokale Git-Verknüpfung kann in dieser Arbeitsumgebung wegen des gesperrten
Schreibzugriffs auf `.git` nicht eingerichtet werden.

## Grenzen

- Ein Postfach; Text-E-Mails versenden, keine Anhänge versenden/herunterladen.
- HTML-Mails werden als HTML-Text zurückgegeben, nicht ausgeführt.
- Suchfilter unterstützen ASCII, Mailtexte und Betreffzeilen Unicode.
- Nicht-ASCII-Ordnernamen derzeit als IMAP modified UTF-7 angeben.
- Lesen bis 10 MiB Nachrichtengröße und 100.000 Zeichen Text; Suchergebnisse bis 100.
- Kein Löschen, Verschieben oder automatisches Antworten.

## Technische Referenzen

- https://www.home-assistant.io/integrations/mcp_server/
- https://contributors.home-assistant.io/core/internals/llm-api/
- https://contributors.home-assistant.io/core/internals/auth-api/
- https://github.com/modelcontextprotocol/python-sdk
- https://kb.mailbox.org/de/privat/e-mail/e-mail-konfiguration/
