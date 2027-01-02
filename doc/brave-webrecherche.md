# Brave-Webrecherche und Fehlermeldungen

| Meldung | Bedeutung |
|---|---|
| Keine Webtreffer / alle Shop-Treffer herausgefiltert | Brave hat keine passenden Webtreffer geliefert oder die Domainfilter haben alle ausgeschlossen. Exitcode 0. |
| BRAVE_API_KEY fehlt | Den Brave-Schlüssel in `.env` eintragen. Exitcode 1. |
| HTTP 429 (Rate-Limit erreicht) | Das Limit des Brave-Kontos prüfen und später erneut starten. Exitcode 1. |
| Unerwartetes Antwortformat | Die Brave-Antwort entspricht nicht dem erwarteten Suchformat. Exitcode 1. |
| Abruf fehlgeschlagen | Die angegebene Seite wurde übersprungen. Der Agent versucht weitere Seiten und Shops. |
| Keine der abgerufenen Seiten war lesbar | Der Suchlauf erhält Status `failed` und Exitcode 1. Gespeicherte Daten bleiben erhalten. |
| Ollama-Duplikatprüfung unvollständig | Ollama starten oder Modellkonfiguration prüfen. Ausstehende Paare werden beim nächsten Lauf erneut geprüft. |
| Keine offenen Duplikatkandidaten | Es liegen aktuell keine prüfbaren Paare vor. |

Für eine Abnahme mit echten Diensten zuerst Brave-Zugang und Ollama-Modell prüfen, dann `python main.py` ausführen. Für die automatisierten Szenarien `python -m pytest -q` verwenden.
