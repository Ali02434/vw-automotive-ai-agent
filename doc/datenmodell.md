# UML-Datenmodell für SQLite

Das Zielmodell umfasst die Produktdaten aus #8 und #9, die Suchläufe und Änderungen für #12 sowie den Versandstatus für #13. Die Tabelle `products` ist implementiert. Die übrigen Tabellen gehören zum Zielmodell für #12 und #13.

```mermaid
classDiagram
    class products {
        +INTEGER id PK
        +TEXT name
        +TEXT bereich
        +TEXT kategorie
        +TEXT modifikation
        +TEXT beschreibung
        +TEXT legalitaet
        +TEXT preis
        +TEXT quelle
        +TEXT quellentyp
        +TEXT tags
        +TEXT url UNIQUE NOT NULL
        +TEXT created_at NOT NULL
        +TEXT updated_at
    }
    class search_runs {
        +INTEGER id PK
        +TEXT started_at NOT NULL
        +TEXT finished_at
        +TEXT status NOT NULL
    }
    class product_changes {
        +INTEGER id PK
        +INTEGER product_id FK NOT NULL
        +INTEGER run_id FK NOT NULL
        +INTEGER report_id FK
        +TEXT change_type NOT NULL
        +TEXT occurred_at NOT NULL
        +TEXT snapshot_json NOT NULL
    }
    class delta_reports {
        +INTEGER id PK
        +INTEGER run_id FK UNIQUE NOT NULL
        +TEXT created_at NOT NULL
        +TEXT message_body NOT NULL
        +TEXT delivery_status NOT NULL
        +TEXT sent_at
    }
    products "1" -- "0..*" product_changes : hat
    search_runs "1" -- "0..*" product_changes : erfasst
    search_runs "1" -- "0..1" delta_reports : erzeugt
    delta_reports "0..1" -- "0..*" product_changes : enthält
```

## Produktdaten für #8 und #9

### Erweiterbare Auswahllisten

`bereich`, `kategorie` und `modifikation` sind fachliche Enums aus [classification.yaml](../classification.yaml). Eine Kategorie gehört zu einem Bereich, eine Modifikation zu einer Kategorie. SQLite speichert für bekannte Werte die stabilen Kennungen. Report und Python-Ausgabe verwenden die lesbaren Bezeichnungen.

| Ebene | Kennung | Bezeichnung |
|---|---|---|
| Bereich | `antriebsstrang` | Antriebsstrang |
| Kategorie | `abgasanlage` | Abgasanlage |
| Modifikation | `klappenauspuff` | Klappenauspuff |

„Abgassystem“ ist ein Alias für `abgasanlage`. Beide Schreibweisen ergeben denselben Datenbankwert und ändern `updated_at` beim erneuten Speichern nicht. Ein unbekannter Wert kann bei der Extraktion als `null` angegeben werden. Ist die Modifikation eindeutig, ergeben sich daraus Kategorie und Bereich.

Der Katalog enthält eine erweiterbare Startauswahl. Für einen neuen Wert einen Eintrag mit eindeutiger Kennung und `label` in `classification.yaml` ergänzen. Kategorien und Modifikationen erhalten zusätzlich `parent` mit der übergeordneten Kennung. Alternative Schreibweisen kommen unter `aliases`. Bestehende Kennungen bleiben bei einer Umbenennung erhalten. Neue Einträge benötigen keine SQLite-Migration und stehen beim nächsten Programmstart zur Verfügung.

| Feld | Speicherregel |
|---|---|
| `id` | Stabiler Primärschlüssel. Bestehende IDs werden bei der Migration übernommen. |
| `url` | Vollständiger Link zur Angebotsseite, eindeutig und nicht leer. |
| `quelle` | Bezeichnung oder Hostname der Quelle. Die Extraktion liefert aktuell den Hostnamen. |
| `quellentyp` | Quellenklasse. Der aktuelle Suchlauf liefert `Shop`. |
| `preis` | EUR-Preis als kanonischer Text. Damit lassen sich Einzelpreise wie `699.90`, offene Grenzen wie `ab 150` und Preisintervalle wie `120-450+ pro Sitz` speichern. Ohne Angabe ist der Wert `NULL`. |
| `tags` | JSON-Array in SQLite `TEXT`. Ein klassifizierter Datensatz ohne Tags erhält `[]`. Bei Bestandszeilen kann `NULL` für bislang fehlende Klassifizierung stehen. |
| `created_at` | Beim ersten Einfügen einmalig in UTC setzen. Bei Migration und Aktualisierungen beibehalten. |
| `updated_at` | Bei einem neuen Produkt zunächst `NULL`. Bei Änderungen an normalisierten Fachfeldern auf den Zeitpunkt der letzten tatsächlichen Änderung setzen. Bei einer unveränderten Wiederholung und bei der Migration beibehalten. |

Preis und Tags werden vor dem Inhaltsvergleich kanonisch geschrieben. `699.9` und `699.90` bezeichnen denselben Preis. Ebenso bedeuten dieselben Tags in anderer Reihenfolge keine Änderung. Bestehende numerische Preise werden bei der Migration als EUR-Preise übernommen. Neue Fachfelder erhalten bei Bestandsdaten zunächst `NULL`, wenn dafür keine Angabe gespeichert war.

Der Suchlauf initialisiert das Schema beim Start. Version 1 ergänzt die Produktfelder aus #9. Version 3 überführt bekannte Bestandsklassifikationen in ihre Kennungen und erhält Zeitstempel sowie bislang nicht zuordenbare Bestandswerte. SQLite führt die Migrationen in einer Transaktion aus. Die Python-Schnittstelle liefert Einzelpreise als Zahlen, Preisintervalle und offene Grenzen als Text und Tags als Liste. Teilaktualisierungen erhalten ausgelassene Felder. Für die drei Klassifikationsfelder kann eine bekannte untergeordnete Auswahl fehlende übergeordnete Werte ergänzen.

## Suchläufe, Änderungen und Reports für #12 und #13

1. Jeder Suchlauf hat eine eigene ID und den Status `running`, `succeeded` oder `failed`. Beim Ende erhält er `finished_at`. Alle Zeitstempel im Modell werden in UTC als ISO 8601 gespeichert.
2. Ein neues oder inhaltlich geändertes Produkt erzeugt in derselben SQLite-Transaktion einen Eintrag in `product_changes`. `change_type` ist `new` oder `changed`. `snapshot_json` hält die Produktdaten einschließlich Quell-URL zum Zeitpunkt der Änderung fest. Eine unveränderte Wiederholung erzeugt keinen Eintrag. `created_at` und `updated_at` am Produkt behalten ihre eigene Bedeutung.
3. Ein erfolgreicher Suchlauf erzeugt einen Delta-Report aus offenen Änderungen, einschließlich bereits gespeicherter Änderungen aus abgebrochenen Läufen. Pro Produkt erscheint der jüngste Stand. War das Produkt unter den offenen Änderungen bereits neu, bleibt es im Report als `neu` gekennzeichnet. Die Zuordnung der Änderungen über `report_id` und das Speichern von `message_body` erfolgen in derselben Transaktion. Ohne offene Änderungen enthält der Report die Leermeldung. Suchläufe werden in Serie verarbeitet, damit die offenen Änderungen eindeutig zugeordnet werden.
4. Der Report startet mit `delivery_status = pending`. Nach erfolgreicher Übergabe an SMTP setzt der Versand `sent` und `sent_at`. Bei einem Versandfehler wird der Status `failed` gesetzt. Der bereits gespeicherte Text kann erneut versendet werden. Ein Abbruch zwischen der SMTP-Annahme und der lokalen Statusaktualisierung lässt den Zustellstatus offen.

Die SMTP-Zugangsdaten liegen in der lokalen Konfiguration außerhalb der Datenbank.
