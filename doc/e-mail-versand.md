# Delta-Report per E-Mail

Nach einem erfolgreichen Suchlauf verschickt der Agent den gespeicherten Delta-Report per Mail. Neue und geänderte Produkte stehen getrennt als Tabelle mit Name, Preis, Shop, Bereich und Link, lange Namen werden nach 80 Zeichen gekürzt. Mailprogramme ohne HTML zeigen dieselbe Liste als Text. Alle Felder hängen als Excel-Datei an. Bei einem Lauf ohne Änderungen enthält die Mail nur die Leermeldung und keinen Anhang. Die [Beispiel-CSV](beispiel-delta-report.csv) zeigt das Datenformat.

## Versand konfigurieren

`.env.example` nach `.env` kopieren und die Angaben des SMTP-Relays eintragen. `.env` ist von Git ausgeschlossen. Für den Betrieb können dieselben Werte auch als Umgebungsvariablen gesetzt werden. Diese haben Vorrang.

| Einstellung | Bedeutung |
|---|---|
| `EMAIL_RECEIVERS` | Eine oder mehrere kommagetrennte Empfängeradressen. Leer bedeutet, dass der Agent Berichte speichert und den Mailversand überspringt. |
| `EMAIL_HOST`, `EMAIL_PORT` | Adresse und Port des SMTP-Relays. Standardport 587 für STARTTLS, 465 für direktes TLS, 25 ohne TLS. |
| `EMAIL_SECURITY` | `starttls` als Standard, `ssl` für direktes TLS oder `none` für einen lokalen SMTP-Testserver ohne Anmeldung. |
| `EMAIL_SENDER` | Adresse, die das Relay als Absender akzeptiert. |
| `EMAIL_USERNAME`, `EMAIL_PASSWORD` | Zugangsdaten, sofern das Relay eine Anmeldung verlangt. Bei gesetztem Passwort ist standardmäßig die Absenderadresse der Benutzername. |
| `EMAIL_SUBJECT` | Einzeiliger Betreff der E-Mail. |
| `EMAIL_TEMPLATE` | Pfad zur UTF-8-Textvorlage. Relative Pfade beginnen im Projektverzeichnis. Standard ist `templates/delta-report.txt`. |

## Excel statt Mail

Zusätzlich zur Mail speichert der Agent jeden Report als Excel-Datei, z. B. `reports/delta-report-lauf-12.xlsx`. In der `config.yaml` legt `report_output` fest, wie der Report ausgegeben wird: `mail`, `excel` oder `beides` (Standard). Mit `excel` braucht der Agent keine Mail-Zugangsdaten. Der Ordner lässt sich mit `report_folder` ändern, zum Beispiel auf einen mit OneDrive oder SharePoint synchronisierten Ordner.

## Betreff und Mailtext ändern

Den Betreff in `EMAIL_SUBJECT` setzen. Für eine eigene Anrede, Einleitung oder Signatur die [Standardvorlage](../templates/delta-report.txt) kopieren, bearbeiten und unter `EMAIL_TEMPLATE` eintragen. `$report` muss in der Vorlage stehen und wird durch die Produkttabelle oder die Leermeldung ersetzt. `$run_id` lässt sich optional für die Suchlauf-ID verwenden. Ein literales Dollarzeichen wird als `$$` geschrieben.

## Betrieb und Fehlerfälle

`main.py` schließt den Suchlauf ab und speichert den Bericht, bevor [agent/mail.py](../agent/mail.py) ihn an SMTP übergibt. `delta_reports.delivery_status` beginnt mit `pending`. Nach Annahme durch das Relay setzt der Agent `sent` und die UTC-Zeit `sent_at`. Bei einem SMTP-Fehler bleibt der Text in SQLite und der Status wechselt auf `failed`. Fehler in der Mailkonfiguration lassen den Bericht für einen späteren Versand offen.

Der Suchlauf bleibt bei einem Versandfehler erfolgreich gespeichert. Das Programm meldet den Fehler und die Suchlauf-ID im Terminal und endet mit Exitcode `1`. Nach Korrektur der Einstellungen lässt sich derselbe Bericht gezielt versenden, zum Beispiel für Suchlauf `17`.

```bash
python main.py --send-report 17
```

Dieser Befehl startet keine neue Suche. Berichte mit Status `sent` werden übersprungen. SQLite serialisiert die Versandversuche, damit zwei Prozesse denselben Bericht nicht gleichzeitig verschicken. Falls die Verbindung unmittelbar nach der SMTP-Übergabe abbricht, kann der Status offen bleiben. In diesem Fall vor einem manuellen Wiederholungsversuch den Relay-Status prüfen.

## Versand prüfen

`python -m pytest -q test_mail.py` prüft unter anderem Tabelle, Textversion und Excel-Anhang, eine bearbeitete Vorlage, Empfängerablehnung und den erneuten Versand. Für die Abnahme beim Betreiber ein freigegebenes SMTP-Relay und ein Testpostfach konfigurieren. Einen vorhandenen Bericht mit einem neuen und einem geänderten Testangebot versenden und im Postfach prüfen, ob beide Produkte samt Links in der Tabelle stehen und die Excel-Datei anhängt.

Der Versandstatus lässt sich lokal in SQLite nachsehen.

```bash
python -m sqlite3 data/products.db "SELECT run_id, delivery_status, sent_at FROM delta_reports ORDER BY run_id DESC LIMIT 10"
```
