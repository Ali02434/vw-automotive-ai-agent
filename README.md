# VW-KI-Agent

Der Agent recherchiert online nach Fahrzeugmodifikationen und speichert passende
Produktangebote mit Quell-URL in SQLite. Das lokale Modell in Ollama steuert die
Recherche. Playwright öffnet Google und die vom Modell ausgewählten Seiten in
einem lokalen Chromium-Browser und liest Treffer, Seitentext und Links aus.

## Voraussetzungen

- Python 3.14 und Git
- [Ollama](https://ollama.com) mit einem Modell, das Werkzeugaufrufe und
  strukturierte Ausgaben unterstützt
- Internetverbindung für die direkte Google-Suche und die ausgewählten Webseiten
- Optional Visual Studio Code mit der Python-Erweiterung von Microsoft

## Installation

1. Repository klonen und eine virtuelle Umgebung erstellen.

   ```bash
   git clone https://github.com/Ali02434/vw-automotive-ai-agent.git
   cd vw-automotive-ai-agent
   python -m venv .venv
   ```

2. Die Umgebung unter Linux oder macOS mit `source .venv/bin/activate` aktivieren.
   Unter Windows PowerShell lautet der Befehl `.venv\Scripts\Activate.ps1`.

3. Abhängigkeiten und Chromium installieren und das Standardmodell laden.

   ```bash
   python -m pip install -r requirements.txt
   python -m playwright install chromium
   ollama pull qwen3:8b
   ```

Für die Recherche sind weder ein Konto noch API-Schlüssel erforderlich.
Die E-Mail-Einstellungen in `.env.example` sind für den späteren Delta-Report
vorgesehen.

## Suchlauf starten

Ollama muss laufen. Danach im Terminal `python main.py` ausführen. In Visual
Studio Code zuerst den Python-Interpreter aus `.venv` auswählen und unter
**Run and Debug** die Konfiguration **Suchlauf starten** ausführen.

Das dauerhafte Suchthema steht als `SEARCH_TOPIC` in
[`agent/search_topic.py`](agent/search_topic.py). Voreingestellt ist
**Kfz-Tuning-Teile**. Der Agent verwendet diese Suchphrase bei jedem Lauf für
Google Deutschland und verarbeitet standardmäßig die fünf obersten
unterschiedlichen organischen Treffer-URLs. Mehrere Treffer können vom selben
Shop stammen. Ein Treffer kann sowohl eine Produktseite als auch eine
Übersichtsseite sein. Bei Übersichtsseiten kann das Modell relevante Links
desselben Hosts öffnen. Die Konsole zeigt den Fortschritt und die Anzahl der
gespeicherten oder bereits vorhandenen Angebote.

| Einstellung in `config.yaml` | Bedeutung |
|---|---|
| `search_limit` | Maximale Anzahl der Google-Einstiegstreffer, standardmäßig 5 |
| `pages_per_result` | Maximale Anzahl der Seitenabrufe pro Einstiegstreffer inklusive Einstiegsseite, standardmäßig 3. Erlaubt sind 1 bis 5. |
| `limit` | Maximale Anzahl übernommener Produkte pro Lauf, standardmäßig 100. |
| `llm.model`, `llm.url` | Lokales Ollama-Modell und Serveradresse |
| `database.path` | SQLite-Datei, standardmäßig `data/products.db`. Relative Pfade beziehen sich auf das Repository. |
| `areas` | Vorgesehene Modifikationsbereiche für die spätere Klassifikation |

Der Browser nutzt die Internetverbindung des Rechners. Ollama verarbeitet die
Seiteninhalte lokal. Google kann automatisierte Suchanfragen durch eine
Sperre oder ein CAPTCHA unterbrechen. In diesem Fall gibt der Agent eine
Fehlermeldung aus.

## Entwicklung und Übergabe

- [Code- und Architekturdokumentation](docs/CODE_DOKUMENTATION.md)
- Tests mit `python -m pytest -q`. Die Browsertests verwenden Chromium mit
  lokalen Testseiten. Der Test des Suchlaufs simuliert die Modellantworten und
  speichert in einer temporären SQLite-Datenbank.
- [GitHub-Tickets](https://github.com/Ali02434/vw-automotive-ai-agent/issues)

## Team

Franco Reque Ucancial, Ali Sener und Halil Yesilöz

Project with Companies, Leibniz Universität Hannover
