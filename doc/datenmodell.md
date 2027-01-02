# UML-Datenmodell für SQLite

Das Modell umfasst die Produktdaten aus #8 und #9, die Suchläufe und Delta-Reports aus #12 sowie den Versandstatus aus #13.

## Delta-Report im Prototyp

Nach einem erfolgreichen Suchlauf zeigt der Report, welche Angebote neu sind oder sich geändert haben. Jede Zeile enthält den Status `neu` oder `geändert`, die aktuellen Produktdaten und den Link zum Angebot. Fehlende Angaben bleiben leer. Gibt es keine Änderungen, erscheint „Keine neuen oder geänderten Produkte.“

Die [Beispiel-CSV](beispiel-delta-report.csv) zeigt ein neues Angebot für Ambientebeleuchtung und einen Klappenauspuff, dessen Preis von 699,90 € auf 749,90 € gestiegen ist. Beide Angebote sind fiktiv. Beim Import in Excel sind **UTF-8** und **Komma** als Trennzeichen zu wählen.

Der Suchlauf zeigt den Report im Terminal an und speichert denselben CSV-Inhalt im Feld `delta_reports.message_body`. Die Beispieldatei macht diesen Inhalt separat vorzeigbar. Die Änderungsereignisse der Demo stammen aus festen Beispielen. Die automatische Zuordnung folgt mit #10 und #11. Der [E-Mail-Versand](e-mail-versand.md) verwendet denselben gespeicherten Text.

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

Der Suchlauf initialisiert das Schema beim Start. Version 1 ergänzt die Produktfelder aus #9. Version 3 überführt bekannte Bestandsklassifikationen in ihre Kennungen und erhält Zeitstempel sowie bislang nicht zuordenbare Bestandswerte. Version 4 ergänzt die Delta-Reports aus #12. SQLite führt die Migrationen in einer Transaktion aus. Die Python-Schnittstelle liefert Einzelpreise als Zahlen, Preisintervalle und offene Grenzen als Text und Tags als Liste. Teilaktualisierungen erhalten ausgelassene Felder. Für die drei Klassifikationsfelder kann eine bekannte untergeordnete Auswahl fehlende übergeordnete Werte ergänzen.

## Suchläufe, Änderungen und Reports für #12 und #13

1. Jeder Suchlauf hat eine eigene ID und den Status `running`, `succeeded` oder `failed`. Beim Ende erhält er `finished_at`. Alle Zeitstempel im Modell werden in UTC als ISO 8601 gespeichert.
2. `record_product_change` nimmt bereits klassifizierte Ereignisse als `new` oder `changed` entgegen. `snapshot_json` hält dabei die übergebenen Produktdaten einschließlich Quell-URL fest. Der Aufrufer kann den Produkteintrag und das Ereignis in derselben Transaktion speichern. Bis zur Anbindung von #10 und #11 kommen diese Ereignisse in den Tests aus festen Beispielen. Bestehende Produkte bilden den Ausgangsbestand.
3. Ein erfolgreicher Suchlauf erzeugt einen Delta-Report aus den gespeicherten, noch keinem Report zugeordneten Änderungen. Dazu zählen auch Ereignisse aus einem abgebrochenen Lauf. Pro Produkt-ID erscheint der jüngste Stand. Ein zuerst als `new` erfasstes Produkt erscheint dabei als `neu`. Ansonsten lautet der Status `geändert`. Die Zuordnung der Ereignisse, das Speichern des CSV-Texts und der erfolgreiche Laufabschluss erfolgen atomar. Ein wiederholter Abschluss derselben Lauf-ID liefert ihren gespeicherten Report. Ohne offene Ereignisse lautet der Bericht „Keine neuen oder geänderten Produkte.“
4. Der Report startet mit `delivery_status = pending`. Nach erfolgreicher Übergabe an SMTP setzt der Agent `sent` und `sent_at`. Bei einem SMTP-Fehler steht der Bericht mit Status `failed` für einen erneuten Versand bereit. Die [Versanddokumentation](e-mail-versand.md) beschreibt die Einrichtung und den Betrieb.

Die SMTP-Zugangsdaten liegen in der lokalen Konfiguration außerhalb der Datenbank.

## Shopübergreifende Produktidentität

Schema 5 ergänzt Kandidaten und bestätigte Produktgruppen. `products` bleibt die Tabelle für einzelne Shop-Angebote. `duplicate_candidates` speichert ein sortiertes Angebotspaar, die Modellbegründung und die menschliche Entscheidung. `product_group_members` ordnet bestätigte Angebote einer `product_groups`-Zeile mit Änderungsdatum zu. Preisgrenzen werden aus den aktuellen Einzelangeboten abgeleitet. Siehe [Duplikat- und Rechercheanleitung](duplikate-und-webrecherche.md).
