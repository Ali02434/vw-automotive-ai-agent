# Duplikate prüfen und Webfehler verstehen

## VS Code einrichten

1. Im Verzeichnis `vscode-duplicates` einmal `npx --yes @vscode/vsce package --allow-missing-repository` ausführen.
2. In VS Code **Extensions: Install from VSIX…** auswählen und die erzeugte VSIX installieren. Voraussetzung ist die Microsoft-Erweiterung **Python**.
3. Den Projektordner öffnen. Über **Python: Select Interpreter** die Umgebung auswählen, in der `requirements.txt` installiert ist.
4. Über **Suchlauf starten** oder `python main.py` recherchieren. Mit `F1` die Befehlspalette öffnen, **Duplikate prüfen** auswählen und nach Produktname, Shop oder Kandidaten-ID suchen.

Die Prüfansicht arbeitet mit der Datenbank aus `config.yaml`. Sie benötigt für bereits gespeicherte Kandidaten weder Brave noch einen laufenden Ollama-Server.

Fehlt der Befehl und steht unten links **Restricted Mode**, ist die Erweiterung für diesen Ordner deaktiviert. Wenn du dem Projektordner vertraust, klicke auf **Restricted Mode** und gib den geöffneten Ordner frei. Danach den Befehl erneut mit `F1` aufrufen.

## Vom Angebot zur Entscheidung

```mermaid
flowchart TD
    A["Zwei gespeicherte Angebote"] --> B{"Verschiedene Shops, gleiche bekannte Kategorie und ähnlicher Name oder gleiche erkennbare Artikelnummer?"}
    B -->|Nein| C["Angebote bleiben getrennt"]
    B -->|Ja| D{"Wie bewertet Ollama die Produktidentität?"}
    D -->|Verschieden| C
    D -->|"Plausibel oder begründet unsicher"| E["Offener Kandidat mit ID und Belegen"]
    E --> F["VS Code: Duplikate prüfen"]
    F --> G["Angebote, Teilenummern und Ausführung vergleichen"]
    G --> H{"Deine Entscheidung"}
    H -->|Zusammenführen| I["Vorschau der Quellen und Preisgrenzen bestätigen"]
    I --> J["Ein gemeinsames Produkt mit einzelnen Shop-Angeboten"]
    H -->|Getrennt lassen| K["Ablehnung speichern, Angebote getrennt lassen"]
    H -->|Später prüfen| L["Kandidat bleibt offen"]
```

In der Prüfliste stehen plausible Kandidaten zuerst. Im Vergleich helfen die Belege und die offene Frage dabei, zu entscheiden, ob beide Shops dieselbe Ausführung anbieten.

## Einen Kandidaten entscheiden

Im fiktiven Beispiel bieten zwei Shops denselben Eibach-Federsatz an. Die Modellbegründung verweist auf die übereinstimmende Teilenummer. Vor der Bestätigung Hersteller, Teilenummer und Ausführung anhand beider Shop-Links prüfen. Bei abweichendem Lieferumfang beispielsweise **Getrennt lassen** wählen. Wenn noch eine Angabe fehlt, bleibt der Kandidat über **Später prüfen** offen.

![Vergleichsansicht mit zwei fiktiven Angeboten](duplikat-vergleich.png)

**Zusammenführen** ordnet die Angebote demselben Produkt zu. In der Vorschau stehen alle beteiligten Angebote und die Preisgrenzen je Einheit. Der Excel-Export zeigt die Gruppe unter **Produkte** und die einzelnen Preise und Links unter **Angebote**. **Getrennt lassen** speichert die Ablehnung dauerhaft.

## Wie die Erkennung arbeitet

- Verglichen werden verschiedene Shop-Hosts und dieselbe bekannte Kategorie. Die Namensvorauswahl verwendet normalisierte Namen, eine Token-Ähnlichkeit ab 0,75, eine Zeichenähnlichkeit ab 0,85 oder dieselbe erkennbare Artikelnummer. Unterschiedliche Formulierungen ohne diese Hinweise können übersehen werden.
- Ollama bewertet Produktidentität anhand von Titel und Beschreibung. Nur plausible und begründet unsichere Paare gelangen in die Liste. Preisunterschiede spielen für die Identität keine Rolle. Die Modellbegründung ist ein Prüfhinweis. Ein Mensch entscheidet.
- Schema 5 ergänzt `duplicate_candidates`, `product_groups` und `product_group_members`. Die Gruppen-ID ist die kleinste Angebots-ID der Gruppe. Angebots-URLs, Einzelpreise und IDs bleiben erhalten. Preisgrenzen entstehen aus den aktuellen Angeboten, je Preiseinheit. Bei `ab 100` bleibt die obere Grenze offen. Unbekannte Preise werden ausgelassen.
- Die CLI bietet `python -m agent.duplicates list` und `python -m agent.duplicates show ID`. `confirm ID --version VERSION` und `reject ID --version VERSION` verwenden den Versionswert von `show`. Sie schreiben JSON auf stdout. Bei einem Fehler schreiben sie ein JSON-Fehlerobjekt auf stderr und liefern Exitcode 1.

## Webrecherche

Die [Brave-Anleitung](brave-webrecherche.md) erklärt Suchfehler und Exitcodes.
