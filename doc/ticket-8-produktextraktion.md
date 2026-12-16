# Ticket #8 · Produktextraktion

`main.py` reicht den gefundenen Seitentext und die Produkt-URL an `extract_info` weiter. Ollama erhält den Seitentext und ein JSON-Schema. Python prüft die Antwort vor der Weitergabe an SQLite auf Pflichtfelder, Wertebereiche und Datentypen.

| Fachfeld | Schlüssel | Ausgabe |
|---|---|---|
| Bereich | `bereich` | Bezeichnung aus `classification.yaml` oder `null` |
| Kategorie | `kategorie` | Bezeichnung einer Kategorie im gewählten Bereich oder `null` |
| Modifikation | `modifikation` | Bezeichnung einer Modifikation in der gewählten Kategorie oder `null` |
| Beschreibung | `beschreibung` | Text oder `null` |
| Legalität | `legalitaet` | Ausdrückliche Angabe der Seite als Text oder `null` |
| Preis | `preis` | Einzelpreis in EUR als Zahl, Preisintervall oder offene Preisgrenze als Text, sonst `null` |
| Quelle | `quelle` | Hostname der gefundenen Produkt-URL |
| Quellentyp | `quellentyp` | `Shop` im aktuellen Suchlauf |
| Tags | `tags` | Liste von Stichwörtern ohne Dopplungen, sonst `[]` |
| Separater Link zur Quelle | `url` | Die vom Suchlauf übergebene HTTP(S)-URL |
| Bestehender Produktname | `name` | Konkreter Angebotsname als Text oder `null` |

Ollama füllt die Fachfelder aus den ersten 4.000 Zeichen des Seitentextes aus. Für die drei Klassifikationsfelder erhält das Modell Auswahllisten mit Kennungen. Python prüft, ob die gewählten Werte zusammenpassen, und gibt die lesbaren Bezeichnungen zurück. Nennt der Produktname eine eindeutige Modifikation aus der gewählten Kategorie, kann Python damit einen fehlenden Wert ergänzen. `quelle`, `quellentyp` und `url` kommen aus dem Suchlauf. Für `legalitaet` übernimmt Python wörtlich belegte Passagen mit erkennbarem Zulassungsbezug. Ohne eine solche Passage ist der Wert `null`.

Das Preisformat unterscheidet Einzelpreise, Preisintervalle und offene Grenzen, etwa `699.90`, `"120-450"`, `"ab 150"`, `"150+"` und `"120-450+ pro Sitz"`. SQLite speichert seit #9 das vollständige Ergebnis. Das [UML-Datenmodell](datenmodell.md) beschreibt die Speicherregeln.

## Beispiel einer validierten Ausgabe

```json
{
  "name": "Klappenauspuff Golf 8 GTI",
  "bereich": "Antriebsstrang",
  "kategorie": "Abgasanlage",
  "modifikation": "Klappenauspuff",
  "beschreibung": "Regelt den Abgasklang.",
  "legalitaet": "eintragungspflichtig",
  "preis": 699.90,
  "quelle": "shop.example",
  "quellentyp": "Shop",
  "tags": ["Sound"],
  "url": "https://shop.example/golf-8/klappenauspuff?variante=2"
}
```

## Prüfen

`python -m pytest -q test_llm.py` prüft die Beispielseiten mit simulierten Ollama-Antworten. Die Fälle decken vollständige Daten, fehlende Angaben, Preisintervalle, falsche Typen, erfundene URLs und den Einstieg über `main.py` mit temporärer SQLite-Datei ab.

Für einen Live-Test muss Ollama mit dem Modell aus `config.yaml` laufen. Dieses Beispiel prüft die Extraktion einer lokalen Textprobe ohne Shop-Abfrage.

```bash
python - <<'PY'
from pprint import pprint
from agent.llm import extract_info
from agent.settings import loadconfig

pprint(extract_info(
    'Klappenauspuff Golf 8 GTI. Kategorie Abgasanlage. Preis 699,90 EUR. '
    'Der Klappenauspuff regelt den Abgasklang. Laut Anbieter eintragungspflichtig.',
    loadconfig(),
    source_url='https://shop.example/golf-8/klappenauspuff?variante=2',
))
PY
```
