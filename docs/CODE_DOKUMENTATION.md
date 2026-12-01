# Code- und Architekturdokumentation

Der Suchlauf übersetzt ein festes Recherchethema in konkrete, belegte
Produktangebote. Ollama entscheidet, welche Recherchewerkzeuge es aufruft und
welche Angebote zum Thema passen. Python führt die Werkzeugaufrufe aus,
prüft ihre Eingaben und speichert die Ergebnisse.

```mermaid
flowchart TD
    Start["main.py lädt Suchthema und Konfiguration"]
    Search["Ollama fordert search_google an"]
    Google["Chromium öffnet Google und liefert organische Treffer in Rangfolge"]
    Read["Ollama wählt Startseite und passende Unterseiten"]
    Reader["Chromium liefert sichtbaren Text und Links"]
    Extract["Ollama extrahiert passende Angebote"]
    Validate["Python prüft Felder und ordnet Quell-URLs zu"]
    Store["SQLite speichert neue oder geänderte Angebote"]
    Start --> Search --> Google --> Read --> Reader
    Reader -->|"Weitere passende Links im Abrufbudget"| Read
    Reader --> Extract --> Validate --> Store
```

## Module und Schnittstellen

| Datei | Aufgabe und wichtigste Schnittstelle |
|---|---|
| [`main.py`](../main.py) | Einstieg für Terminal und Visual Studio Code. `main()` lädt YAML, startet Chromium, iteriert über den Suchlauf und übergibt jedes Produkt einzeln an SQLite. |
| [`agent/__init__.py`](../agent/__init__.py) | Markiert das Paket und beschreibt seinen Zweck. |
| [`agent/search_topic.py`](../agent/search_topic.py) | `SEARCH_TOPIC` enthält genau die Phrase, nach der Google bei jedem Lauf sucht. |
| [`agent/settings.py`](../agent/settings.py) | `loadconfig()` liest `config.yaml` relativ zum Repository und prüft Suchgrenzen und die Ollama-Konfiguration. |
| [`agent/research.py`](../agent/research.py) | `research_products(config, topic, browser)` verbindet Modell und Webwerkzeuge. Der Generator liefert validierte Produkt-Dictionaries in der Reihenfolge der ausgewerteten Einstiegstreffer. |
| [`agent/shops.py`](../agent/shops.py) | `browser_session()` startet Chromium mit einem eigenen Browserkontext. `BrowserTools.search_google()` liest geordnete URLs aus der Google-Ergebnisseite. `BrowserTools.read_page()` liefert sichtbaren Text, Links und die aufgelöste Quell-URL. `WebError` meldet Browser- und Suchfehler. |
| [`agent/llm.py`](../agent/llm.py) | `chat()` ist der HTTP-Client für Ollamas `/api/chat`. `tool_calls()` liest die Werkzeuganfragen. `extract_products()` fordert JSON gemäß `PRODUCT_SCHEMA` an und prüft Felder und Quellen vor der Rückgabe. |
| [`agent/database.py`](../agent/database.py) | `save_product()` legt Angebote an oder aktualisiert geänderte Angebote derselben Quell-URL. `get_product_by_url()`, `get_product_by_id()` und `list_products()` lesen gespeicherte Angebote. |
| [`agent/report.py`](../agent/report.py) | Vorgesehener Ort für den Delta-Report. Der aktuelle Stand meldet Ergebnisse auf der Konsole. |

## Ablauf und Grenzen

1. Ollama fordert `search_google` an. Das Werkzeug erhält die Suchphrase aus
   `SEARCH_TOPIC`. Der Suchadapter liest verlinkte Überschriften im organischen Ergebnisbereich in ihrer
   Seitenreihenfolge. Doppelte URLs ohne Fragment zählen einmal. Wenn nötig,
   folgt der Browser dem Link zur nächsten Google-Ergebnisseite.
2. Jeder Google-Treffer bekommt eine eigene Modellunterhaltung. Die Startseite
   hat die ID `0`. Nach einem Abruf stellt Python dem Modell bis zu 30 neue
   Links desselben Hosts mit IDs, Titeln und URL-Pfaden zur Auswahl. Das Modell
   entscheidet, welche davon es öffnet. Ein Werkzeugaufruf akzeptiert nur eine
   bereits angebotene, ungelesene ID. `pages_per_result` zählt auch die
   Startseite und fehlgeschlagene Abrufe. Bei einer Weiterleitung wird der
   Zielhost geprüft, wobei der Präfix `www.` für dieselbe Website zulässig ist.
3. Der Extraktionsschritt bekommt pro gelesener Seite bis zu 5.000 Zeichen.
   Das Modell bewertet die Relevanz anhand des Themas und liefert pro Seite
   höchstens ein konkretes Angebot. Reine Übersichtsseiten und Foren sollen
   eine leere Produktliste ergeben. Kürzere Seitenausschnitte und die
   Abrufgrenzen können dazu führen, dass ein Angebot im Suchlauf fehlt.
4. Python validiert Name, Beschreibung, Preis und Seiten-ID. Die Seiten-ID wird
   gegen erfolgreich gelesene Seiten geprüft. Python setzt die Quell-URL aus
   dem Abruf, bevor das Produkt an die Speicherung geht. Die inhaltliche
   Relevanz sowie die Übereinstimmung von Beschreibung und Preis mit dem
   Seitentext bewertet das Modell.
5. Die Recherche übernimmt jede Quell-URL pro Lauf einmal und berücksichtigt
   das Produktlimit. SQLite verwendet die Quell-URL zur Identifikation eines
   Angebots, auch über mehrere Läufe hinweg. Unveränderte Angebote behalten
   ihre Zeitstempel.

### Produktdaten

| Schlüssel | Inhalt |
|---|---|
| `name` | Produktname als Text, erforderlich |
| `beschreibung` | Produktbeschreibung als Text oder `null` |
| `preis` | Numerischer Preis ohne Währung oder `null` |
| `url` | Quell-URL der gelesenen Angebotsseite, von Python zugeordnet |

SQLite ergänzt eine interne ID, `created_at` für die Anlage und `updated_at`
für die letzte inhaltliche Änderung. Zeitstempel werden in UTC gespeichert. Das
vollständige Produktschema, der Vergleich von Angeboten verschiedener Shops und
der Delta-Report gehören zur weiteren Ticketplanung.

### Fehlerverhalten und Betrieb

- Eine leere Google-Trefferliste oder erfolgreich gelesene Seiten ohne
  passende Produkte können regulär zu null Angeboten führen.
- Fehler beim Seitenabruf werden protokolliert. Der Agent kann mit weiteren
  Google-Treffern fortfahren. Wenn kein Treffer lesbar ist, endet der Suchlauf
  mit Exitcode 1.
- Fehler bei Google, bei der Modellkommunikation, bei der JSON-Validierung
  oder beim Schreiben in SQLite führen zu Exitcode 1. Bereits geschriebene
  Produkte bleiben gespeichert.
- Playwright startet einen eigenen Browserkontext. Google erhält die
  Suchphrase. Der Browser ruft die vom Modell ausgewählten öffentlichen URLs
  direkt ab. Die Extraktion der Produktdaten findet im lokalen Ollama statt.
- Google kann Anfragen blockieren oder das Layout seiner Trefferliste ändern.
  Der Adapter meldet eine Sperre oder einen fehlenden Ergebnisbereich als
  Fehler. Die Browserrecherche nutzt keine API-Schlüssel und keine API-Kontingente.

## Änderungen entwickeln und prüfen

| Gewünschte Änderung | Stelle im Code |
|---|---|
| Anderes dauerhaftes Suchthema | `agent/search_topic.py` |
| Andere Trefferzahl, anderes Modell oder anderer Datenbankpfad | `config.yaml` |
| Google-Selektoren oder Browserabruf anpassen | `agent/shops.py`, unter Beibehaltung der Rückgabeformate |
| Auswahl von Unterseiten oder Abrufbudget ändern | `agent/research.py` und gegebenenfalls `agent/settings.py` |
| Produktschema um Felder erweitern | `agent/llm.py` für Modellantwort und Validierung, `agent/database.py` für Speicherung und Migration |

`python -m pytest -q` prüft die Browserwerkzeuge mit echtem Chromium und
lokalen HTML-Testantworten. Ein eigener Test prüft den regulären Einstiegspunkt
mit simulierten Modellantworten und einer temporären SQLite-Datenbank. Ein
Live-Lauf mit `python main.py` setzt den installierten Chromium-Browser, eine
Internetverbindung und ein laufendes, kompatibles Ollama-Modell voraus. Für die Abnahme sind Suchphrase, Google-Rangfolge,
ausgewählte Produkt-URLs und gespeicherte Felder zu protokollieren.

[Schnittstelle für Ollama-Chat](https://docs.ollama.com/api/chat) ·
[Playwright für Python](https://playwright.dev/python/docs/library) ·
[Google-Hilfe zu ungewöhnlichem Datenverkehr](https://support.google.com/websearch/answer/86640)
