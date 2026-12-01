# GitHub-Issues – VW-KI-Agent

Grundlage: *Anforderungsspezifikation VW-KI-Agent*, Version v04, insbesondere Abschnitte 2–7 und Abnahme-Testfälle T01–T08.

Die Liste ist als Arbeitsplanung für drei Personen angelegt. Die aktualisierte Recherche nutzt Google-Treffer zum dauerhaft festgelegten Thema. Die Verweise auf Version v04 bleiben zur Nachverfolgung erhalten. Die Nummern in dieser Datei bezeichnen Positionen im Arbeitsplan. Die tatsächlichen GitHub-Issues zur Recherche sind #27 (Google-Suche), #22 (Webwerkzeug zum Lesen) und #28 (Produkt- und Relevanzbewertung). Ein zeitgesteuerter Suchlauf bleibt eine spätere Erweiterung.

## Übersicht

| Nr. | GitHub-Issue | Typ | Labels | Milestone |
|---|---|---|---|---|
| 01 | Projektstruktur und lokale Konfiguration einrichten | Task | `enhancement` | Prototype |
| 02 | LLM-gesteuerte Google-Recherche zum festen Thema implementieren | Task | `enhancement` | Prototype |
| 03 | Produkte und Relevanz anhand gelesener Seiten mit Ollama erkennen | Task | `llm` | Prototype |
| 04 | SQLite-Datenbank für den Prototyp anlegen | Task | `datenbank` | Prototype |
| 05 | Vollständigen Prototyp-Suchlauf in Visual Studio Code ermöglichen | Feature | `enhancement`, `test` | Prototype |
| 06 | Recherchethema, Suchgrenzen und Produktfilter pflegen | Feature | `enhancement` | Kernfunktionen |
| 07 | Alle Produktfelder nach festem Schema extrahieren | Task | `llm`, `test` | Kernfunktionen |
| 08 | Datenbank um vollständige Felder und Zeitstempel erweitern | Task | `datenbank` | Kernfunktionen |
| 09 | Doppelte Produkte bei wiederholten Suchläufen vermeiden | Task | `duplicate`, `datenbank` | Kernfunktionen |
| 10 | Inhaltliche Änderungen an bestehenden Produkten erkennen | Task | `datenbank`, `enhancement` | Kernfunktionen |
| 11 | Delta-Report mit Neuzugängen und Änderungen erzeugen | Feature | `enhancement` | Kernfunktionen |
| 12 | Delta-Report nach dem Suchlauf per E-Mail versenden | Feature | `enhancement` | Kernfunktionen |
| 13 | Kernfunktionen anhand dynamischer Google-Treffer prüfen | Task | `test` | Kernfunktionen |
| 14 | Mögliche Duplikate zwischen verschiedenen Shops markieren | Feature | `duplicate`, `llm` | Feinschliff |
| 15 | Duplikate manuell bestätigen oder verwerfen | Feature | `duplicate`, `datenbank` | Feinschliff |
| 16 | Datenbank als Excel-Datei exportieren | Feature | `datenbank` | Feinschliff |
| 17 | Fehlgeschlagene Webabrufe überspringen und protokollieren | Task | `enhancement` | Feinschliff |
| 18 | Manuelles Löschen von Einträgen ermöglichen | Task | `datenbank` | Feinschliff |
| 19 | Abnahmetests und technische Übergabedokumentation fertigstellen | Task | `documentation`, `test`, `llm` | Feinschliff |

## Milestone: Prototype (fällig: 27.11.2026)

### 01 – Projektstruktur und lokale Konfiguration einrichten

**Typ:** Task\
**Labels:** `enhancement`\
**Milestone:** Prototype

## Aufgabe
Eine ausführbare Python-Projektstruktur bereitstellen. Recherchethema, Google-Trefferlimit, lokales Sprachmodell und Chromium-Installation werden an den dokumentierten Stellen gepflegt.

## Akzeptanzkriterien
- [ ] Das Projekt lässt sich lokal in Visual Studio Code öffnen und starten.
- [ ] Das Suchthema steht in einer Python-Datei. Die Beispielkonfiguration zeigt Suchgrenzen und die Ollama-Anbindung.
- [ ] Die Browserrecherche startet ohne API-Schlüssel. Eine .env.example zeigt die vorgesehenen E-Mail-Einstellungen.
- [ ] Die README beschreibt Einrichtung und Start des Suchlaufs.

**Bezug zur Anforderungsspezifikation:** Q01, Q04, Q05, Q06


### 02 – LLM-gesteuerte Google-Recherche zum festen Thema implementieren

**Typ:** Task\
**Labels:** `enhancement`\
**Milestone:** Prototype

## Aufgabe
Ollama startet die Google-Suche zum festen Recherchethema. Playwright liest die obersten organischen Treffer in Chromium aus. Ollama fordert die Einstiegsseite und bei Bedarf angebotene Unterseiten über dasselbe Browserwerkzeug an.

## Akzeptanzkriterien
- [ ] Die Suchanfrage entspricht dem dauerhaft hinterlegten Thema in agent/search_topic.py.
- [ ] Die Recherche verarbeitet standardmäßig die fünf obersten eindeutigen organischen Treffer in Rangfolge.
- [ ] Ein Modell-Werkzeug fordert den sichtbaren Seiteninhalt aus Chromium an. Das Modell kann bei Bedarf Links desselben Hosts auswählen.
- [ ] Seiteninhalt und aufgelöste Quell-URL sind für die spätere Verarbeitung verfügbar. Einzelne Abruffehler sind erkennbar.

**Bezug zur Anforderungsspezifikation:** R01, R05


### 03 – Produkte und Relevanz anhand gelesener Seiten mit Ollama erkennen

**Typ:** Task\
**Labels:** `llm`\
**Milestone:** Prototype

## Aufgabe
Das lokale Ollama-Modell bewertet gelesene Seiten anhand des Recherchethemas und extrahiert die ersten strukturierten Produktdaten aus konkreten Angeboten.

## Akzeptanzkriterien
- [ ] Für eine passende Angebotsseite werden Name, Beschreibung, Preis und belegte Quell-URL ausgegeben.
- [ ] Beispielseiten ohne konkrete Produkte bleiben ohne Eintrag. Dazu zählen reine Kategorien, Ratgeber und Foren.
- [ ] Fehlende Beschreibungen und Preise werden als null ausgegeben. Die Ausgabe und die Zuordnung zur gelesenen Quellseite werden geprüft.
- [ ] Das Modell ist in config.yaml austauschbar. Die Produktauswertung findet lokal in Ollama statt.

**Bezug zur Anforderungsspezifikation:** R04, Q02


### 04 – SQLite-Datenbank für den Prototyp anlegen

**Typ:** Task\
**Labels:** `datenbank`\
**Milestone:** Prototype

## Aufgabe
Eine erste SQLite-Datenbank mit den für die Demo benötigten Produktfeldern anlegen und die Speicherung aus Python implementieren.

## Akzeptanzkriterien
- [ ] Die Datenbank wird bei Bedarf automatisch angelegt.
- [ ] Mindestens Produktname, Beschreibung, Preis und Quell-URL können gespeichert werden.
- [ ] Ein gespeicherter Datensatz lässt sich nach einem Neustart wieder auslesen.

**Bezug zur Anforderungsspezifikation:** Q01, R09


### 05 – Vollständigen Prototyp-Suchlauf in Visual Studio Code ermöglichen

**Typ:** Feature\
**Labels:** `enhancement`, `test`\
**Milestone:** Prototype

## Aufgabe
Den LLM-gesteuerten Suchlauf vom dauerhaften Thema über Google und Chromium bis zur lokalen Produktextraktion und SQLite-Speicherung verbinden.

## Akzeptanzkriterien
- [ ] Ein Suchlauf kann über die Run-Funktion in Visual Studio Code oder mit python main.py ausgelöst werden.
- [ ] Mindestens ein passendes Angebot aus einem gefundenen Google-Treffer wird mit Quell-URL ohne manuelle Freigabe gespeichert.
- [ ] Browsertests prüfen Google- und Produktseiten in Chromium. Ein reproduzierbarer Test prüft den Suchlauf mit simulierten Modellantworten und einer temporären SQLite-Datenbank.
- [ ] Ein Live-Demo-Lauf verwendet das dokumentierte Setup mit Ollama und Playwright ohne Recherche-API-Schlüssel.

**Bezug zur Anforderungsspezifikation:** R02, R09, Q06; Zwischenziel 27.11.2026



## Milestone: Kernfunktionen (fällig: 20.12.2026)

### 06 – Recherchethema, Suchgrenzen und Produktfilter pflegen

**Typ:** Feature\
**Labels:** `enhancement`\
**Milestone:** Kernfunktionen

## Aufgabe
Das dauerhafte Recherchethema in einer Python-Datei pflegen. Die Anzahl organischer Google-Treffer, Seitenabrufe pro Treffer und übernommener Produkte separat in YAML einstellen. Modifikationsbereiche, Preisklasse und eine Begrenzung aktueller Ergebnisse für den Initiallauf bleiben Teil dieses Tickets.

## Akzeptanzkriterien
- [ ] Das Thema in agent/search_topic.py wird bei jedem Suchlauf verwendet.
- [ ] Suchlimit, Abruflimit pro Treffer und Produktlimit sind unabhängig einstellbar. Standardmäßig werden bis zu fünf organische Google-Treffer geprüft.
- [ ] Bereich und Preisklasse lassen sich ohne Codeänderung einstellen.
- [ ] Der Initiallauf lässt sich anhand der vereinbarten Begrenzung aktueller Ergebnisse und des Produktlimits eingrenzen.

**Bezug zur Anforderungsspezifikation:** R01, R03, R12, R15


### 07 – Alle Produktfelder nach festem Schema extrahieren

**Typ:** Task\
**Labels:** `llm`, `test`\
**Milestone:** Kernfunktionen

## Aufgabe
Die LLM-Extraktion auf das vollständige Datenschema erweitern und das Ausgabeformat validieren: Bereich, Kategorie, Modifikation, Beschreibung, Legalität, Preis, Quelle, Quellentyp und Tags. Die Quell-URL muss erhalten bleiben.

## Akzeptanzkriterien
- [ ] Jeder extrahierte Datensatz enthält alle neun definierten Felder sowie die Quell-URL.
- [ ] Die Ausgabe hat ein festes, programmatisch prüfbares Format.
- [ ] Beispielseiten werden mit erwarteten Extraktionsergebnissen getestet.

**Bezug zur Anforderungsspezifikation:** R04, R05; T01


### 08 – Datenbank um vollständige Felder und Zeitstempel erweitern

**Typ:** Task\
**Labels:** `datenbank`\
**Milestone:** Kernfunktionen

## Aufgabe
Das SQLite-Schema auf alle erforderlichen Produktfelder erweitern. Neue Produkte automatisch speichern und Erstellungs- sowie Änderungsdatum konsistent verwalten. Das Schema soll später erweiterbar bleiben.

## Akzeptanzkriterien
- [ ] Alle Felder der Extraktion einschließlich Quell-URL werden gespeichert.
- [ ] Jeder neue Eintrag erhält ein Erstellungsdatum.
- [ ] Ein Änderungsdatum wird bei einer tatsächlichen Änderung gesetzt; das Erstellungsdatum bleibt erhalten.

**Bezug zur Anforderungsspezifikation:** R05, R06, R09, Q03


### 09 – Doppelte Produkte bei wiederholten Suchläufen vermeiden

**Typ:** Task\
**Labels:** `duplicate`, `datenbank`\
**Milestone:** Kernfunktionen

## Aufgabe
Vor der Speicherung anhand normalisierter Quell-URL und Produktkennung bzw. Produktnamen prüfen, ob ein Eintrag bereits vorhanden ist.

## Akzeptanzkriterien
- [ ] Ein identisches Produkt desselben Shops wird nur einmal gespeichert.
- [ ] Ein direkt wiederholter Suchlauf erzeugt keine zusätzlichen Duplikate.
- [ ] Unveränderte Einträge behalten ihre bisherigen Zeitstempel.

**Bezug zur Anforderungsspezifikation:** R07; T03


### 10 – Inhaltliche Änderungen an bestehenden Produkten erkennen

**Typ:** Task\
**Labels:** `datenbank`, `enhancement`\
**Milestone:** Kernfunktionen

## Aufgabe
Erneut gefundene Produkte mit der gespeicherten Version vergleichen und nur inhaltliche Änderungen übernehmen. Die Änderungen müssen für den Delta-Report erkennbar sein.

## Akzeptanzkriterien
- [ ] Eine geänderte Produktangabe wird in der Datenbank aktualisiert.
- [ ] Bei einer echten Änderung wird das Änderungsdatum gesetzt.
- [ ] Unveränderte Produkte werden nicht als geändert gemeldet.

**Bezug zur Anforderungsspezifikation:** R06, R10


### 11 – Delta-Report mit Neuzugängen und Änderungen erzeugen

**Typ:** Feature\
**Labels:** `enhancement`\
**Milestone:** Kernfunktionen

## Aufgabe
Nach jedem Suchlauf einen Bericht erstellen, der neue und inhaltlich geänderte Produkte seit dem vorherigen Lauf als CSV-Text auflistet. Quell-URLs müssen enthalten sein.

## Akzeptanzkriterien
- [ ] Der Report unterscheidet neue von geänderten Einträgen.
- [ ] Die Produktliste liegt als CSV-Text für den E-Mail-Text vor und enthält Quell-URLs.
- [ ] Falls nichts neu oder geändert ist, enthält der Report eine eindeutige Leermeldung.

**Bezug zur Anforderungsspezifikation:** R10, R11; UC02


### 12 – Delta-Report nach dem Suchlauf per E-Mail versenden

**Typ:** Feature\
**Labels:** `enhancement`\
**Milestone:** Kernfunktionen

## Aufgabe
Den erzeugten Delta-Report nach einem erfolgreichen Suchlauf an einen konfigurierten Empfänger senden. Die CSV-Liste steht direkt im Text der E-Mail, nicht nur im Anhang.

## Akzeptanzkriterien
- [ ] Eine Test-E-Mail wird erfolgreich an einen konfigurierten Empfänger gesendet.
- [ ] Der E-Mail-Text enthält die CSV-Liste mit neuen und geänderten Einträgen.
- [ ] Passwörter und Versand-Zugangsdaten stehen nicht im Repository.

**Bezug zur Anforderungsspezifikation:** R11, Q04; T05


### 13 – Kernfunktionen anhand dynamischer Google-Treffer prüfen

**Typ:** Task\
**Labels:** `test`\
**Milestone:** Kernfunktionen

## Aufgabe
Den vollständigen Suchlauf mit den ersten fünf organischen Google-Treffern zum konfigurierten Thema prüfen. Rangfolge und Testangebote für reproduzierbare Prüfungen in Beispieldaten festhalten und einen Live-Lauf dokumentieren.

## Akzeptanzkriterien
- [ ] Der Test prüft, dass bis zu fünf organische Treffer in Rangfolge ausgewertet werden und getrennte Abruf- und Produktgrenzen eingehalten werden.
- [ ] Ein wiederholter Lauf mit denselben Quellen erzeugt keine doppelten Produkte.
- [ ] Neue und geänderte Produkte erscheinen im per E-Mail versendeten Delta-Report.
- [ ] Der Live-Test dokumentiert Suchthema, analysierte Treffer, relevante Produkte und Quell-URLs.

**Bezug zur Anforderungsspezifikation:** T01, T02, T03, T05; Zwischenziel 20.12.2026



## Milestone: Feinschliff (fällig: 10.01.2027)

### 14 – Mögliche Duplikate zwischen verschiedenen Shops markieren

**Typ:** Feature\
**Labels:** `duplicate`, `llm`\
**Milestone:** Feinschliff

## Aufgabe
Shopübergreifende Duplikatkandidaten in zwei Schritten erkennen: zuerst Kategorie und normalisierten Produktnamen vergleichen, danach bei ähnlichen Treffern lokal per LLM prüfen. Kandidaten mit eindeutiger ID markieren, aber nicht automatisch zusammenführen.

## Akzeptanzkriterien
- [ ] Ein Beispielprodukt aus zwei Shops wird als möglicher Duplikatkandidat erkannt.
- [ ] Der Kandidat erhält eine eindeutige ID für die spätere Entscheidung.
- [ ] Ohne Bestätigung findet keine Zusammenführung statt.

**Bezug zur Anforderungsspezifikation:** R08; T04


### 15 – Duplikate manuell bestätigen oder verwerfen

**Typ:** Feature\
**Labels:** `duplicate`, `datenbank`\
**Milestone:** Feinschliff

## Aufgabe
Einen Befehl in Visual Studio Code bereitstellen, um einen Duplikatkandidaten anhand seiner ID zu bestätigen oder abzulehnen. Bei Bestätigung Quellen und Preisbereich zusammenführen; bei Ablehnung getrennt lassen.

## Akzeptanzkriterien
- [ ] Ein Kandidat kann über seine ID bestätigt oder abgelehnt werden.
- [ ] Bei Bestätigung werden die zusätzliche Shop-Quelle, Preis-Minimum/-Maximum und Änderungsdatum aktualisiert.
- [ ] Bei Ablehnung bleiben die Einträge getrennt.

**Bezug zur Anforderungsspezifikation:** R08; Abschnitt 5 der Spezifikation


### 16 – Datenbank als Excel-Datei exportieren

**Typ:** Feature\
**Labels:** `datenbank`\
**Milestone:** Feinschliff

## Aufgabe
Einen Befehl zum Exportieren aller gespeicherten Modifikationen in eine Excel-Datei (.xlsx) ergänzen.

## Akzeptanzkriterien
- [ ] Der Export lässt sich über Visual Studio Code ausführen.
- [ ] Die erzeugte Excel-Datei enthält alle Einträge und Felder einschließlich Quellen und Zeitstempeln.
- [ ] Die Datei lässt sich in einem Tabellenprogramm öffnen.

**Bezug zur Anforderungsspezifikation:** R14; T06


### 17 – Fehlgeschlagene Webabrufe überspringen und protokollieren

**Typ:** Task\
**Labels:** `enhancement`\
**Milestone:** Feinschliff

## Aufgabe
Fehler der Google-Suche sowie ungültige oder nicht erreichbare Seiten aus der dynamischen Recherche behandeln. Ein einzelner fehlgeschlagener Seitenabruf unterbricht die übrige Recherche nicht.

## Akzeptanzkriterien
- [ ] Ein fehlgeschlagener Seitenabruf wird verständlich protokolliert. Weitere Google-Treffer können verarbeitet werden.
- [ ] Ein Fehler der Google-Suche oder ein Lauf, bei dem kein Treffer lesbar ist, ist über Fehlermeldung und Exitcode erkennbar.
- [ ] Echte leere Suchergebnisse sind von einem Suchfehler unterscheidbar.
- [ ] Google-Sperren und unerwartete Änderungen des Ergebnislayouts werden als Fehler gemeldet. Bereits gespeicherte Produkte bleiben erhalten.

**Bezug zur Anforderungsspezifikation:** UC01 Erweiterung 3a; Abschnitt 6


### 18 – Manuelles Löschen von Einträgen ermöglichen

**Typ:** Task\
**Labels:** `datenbank`\
**Milestone:** Feinschliff

## Aufgabe
Eine einfache Möglichkeit schaffen, einen Datenbankeintrag gezielt über seine ID zu löschen. Einträge dürfen nicht allein wegen ihres Alters automatisch entfernt werden.

## Akzeptanzkriterien
- [ ] Ein ausgewählter Eintrag kann über einen Befehl gezielt gelöscht werden.
- [ ] Andere Einträge bleiben dabei unverändert.
- [ ] Es gibt keine automatische Löschung nur aufgrund des Erstellungsdatums.

**Bezug zur Anforderungsspezifikation:** R13


### 19 – Abnahmetests und technische Übergabedokumentation fertigstellen

**Typ:** Task\
**Labels:** `documentation`, `test`, `llm`\
**Milestone:** Feinschliff

## Aufgabe
Die vereinbarten Abnahmetests und die Nutzung des Agenten dokumentieren. Eine separate Code-Dokumentation erklärt Module, Werkzeugaufrufe und Datenfluss. Die Abnahme prüft den Modellwechsel und den Umgang mit Zugangsdaten.

## Akzeptanzkriterien
- [ ] Die README beschreibt Installation, Recherchethema, Google-Trefferlimit, Suchlauf, Delta-Report, Duplikatentscheidung und Excel-Export.
- [ ] Eine eigenständige Code-Dokumentation erklärt alle Module in agent/, öffentliche Schnittstellen, Datenfluss und Fehlerverhalten.
- [ ] Der Wechsel zwischen zwei kompatiblen lokalen Modellkonfigurationen erfolgt ohne Codeänderung.
- [ ] Die Abnahmetests T01–T08 sowie die Kriterien zur dynamischen Google-Recherche sind durchgeführt und dokumentiert.
- [ ] Im öffentlichen Repository befinden sich keine Passwörter oder API-Schlüssel.

**Bezug zur Anforderungsspezifikation:** Q02, Q04, Q05, Q06; T01–T08; Übergabe bis 22.01.2027


---

## Hinweise zur Planung

- `Bug` erst verwenden, wenn ein tatsächlicher Fehler beobachtet wird; für geplante neue Funktionen `Feature` oder `Task` nutzen.
- `question`, `invalid`, `wontfix`, `help wanted` und `accessibility` werden für die oben beschriebenen Implementierungsaufgaben nicht benötigt.
- Der Termin der Abschlusspräsentation/Übergabe ist laut Spezifikation der **22.01.2027**; der vorhandene Milestone **Feinschliff** endet bereits am **10.01.2027**. Das letzte Ticket umfasst deshalb auch die Vorbereitung der Übergabe.
- Die Prototyp-Recherche nutzt standardmäßig fünf organische Google-Treffer. Für die Abnahme sind ein reproduzierbarer Test mit simulierten Antworten und ein dokumentierter Live-Lauf vorgesehen.
