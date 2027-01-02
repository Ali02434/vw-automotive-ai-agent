# Shopübergreifende Duplikaterkennung

- Verglichen werden verschiedene Shop-Hosts und dieselbe bekannte Kategorie. Die Namensvorauswahl verwendet normalisierte Namen, eine Token-Ähnlichkeit ab 0,75, eine Zeichenähnlichkeit ab 0,85 oder dieselbe erkennbare Artikelnummer. Unterschiedliche Formulierungen ohne diese Hinweise können übersehen werden.
- Ollama bewertet Produktidentität anhand von Titel und Beschreibung. Nur plausible und begründet unsichere Paare gelangen in die Liste. Preisunterschiede spielen für die Identität keine Rolle. Die Modellbegründung ist ein Prüfhinweis. Ein Mensch entscheidet.
