# vw-automotive-ai-agent
The agent collects automotive offers, extracts structured product data, stores it in SQLite, and prepares delta reports for email delivery.

## Prerequisites

Before you start, make sure the following is installed on your machine:
- **Python 3.14** (check with `python --version`)
- **Git**
- **Visual Studio Code** with the **Python** extension by Microsoft
- **Ollama** to run the language model locally: https://ollama.com
  After installing Ollama, download the model used by the agent:
  ```
  ollama pull ministral-3:3b
  ```
  Ollama runs in the background on `http://localhost:11434`. The model and
  address can be changed in `config.yaml`.

## Installation

1. Clone the repository and open the folder:
   ```
   git clone https://github.com/Ali02434/vw-automotive-ai-agent.git
   cd vw-automotive-ai-agent
   ```

2. Create a virtual environment:
   ```
   python -m venv .venv
   ```

3. Activate it:
   - Windows (PowerShell):
     ```
     .venv\Scripts\Activate.ps1
     ```
     If you get an error that running scripts is disabled, run this once and try again:
     ```
     Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
     ```
   - macOS / Linux:
     ```
     source .venv/bin/activate
     ```
   You will see `(.venv)` at the start of the terminal line when it is active.

4. Install the dependencies:
   ```
   python -m pip install -r requirements.txt
   ```

5. In VS Code, select the interpreter from `.venv`:
   `Ctrl+Shift+P` → **Python: Select Interpreter** → choose the entry with `.venv`.
   Copy `.env.example` to `.env`. For Brave search, set `BRAVE_API_KEY`. For email delivery, configure the SMTP relay and recipients using the [email guide](doc/e-mail-versand.md).

## Usage

Make sure Ollama is running, then start a search run in one of two ways:

- **In VS Code:** open **Run and Debug**, select **Suchlauf starten** and click ▶.
- **In the terminal** (with `.venv` active):
  ```
  python main.py
  ```

Search and database settings are stored in `config.yaml`.

| Setting | Description |
|---|---|
| `shop_source` | `brave` discovers shops through Brave Search, `config` uses the listed shops |
| `search_terms` | Search queries sent to Brave |
| `exclude_domains` | Sites that are skipped because they are not shops (e.g. YouTube, forums) |
| `max_shops` | Maximum number of shops per search run |
| `products_per_shop` | Maximum number of products per shop |
| `limit` | Maximum number of products saved per search run |
| `vehicle_keywords` | Only products matching one of these terms are kept (e.g. `golf 8`) |
| `search_areas` | Areas to keep. Products with another area are skipped |
| `min_price`, `max_price` | Price range. `null` means no limit |
| `shops` | Fixed shop list, used when `shop_source` is `config` |
| `llm.model` | Ollama model used for extraction |
| `llm.url` | Address of the Ollama server |
| `database.path` | Path to the local SQLite database |
| `report_output` | `mail`, `excel` or `beides` (both). Controls how the delta report is delivered |
| `report_folder` | Folder for the Excel delta reports |
| `export_folder` | Folder for the database export |

## Delta report and email

Every search run ends with a delta report. It lists all products that are new or whose price changed since the last run. The report is stored in the database (`delta_reports`) and sent by email automatically when recipients are configured. The email shows new and changed products as a table (name, price, shop, area, link) and attaches the full report as an Excel file. If nothing changed, the email says so.

Products are matched by URL and, within the same shop, by name, so repeated runs do not create duplicates. Only a price change counts as a change. Text fields such as the description are updated in the database but do not appear in the report, because the language model words them slightly differently on every run.

The email settings go into `.env`. Leave `EMAIL_RECEIVERS` empty to run without email. Example for testing with a Gmail account (requires 2-step verification and an [app password](https://myaccount.google.com/apppasswords)):

```
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_SECURITY=starttls
EMAIL_SENDER=your.name@gmail.com
EMAIL_PASSWORD=your16letterapppassword
EMAIL_RECEIVERS=first@example.com,second@example.com
```

Any address can receive the report, including Outlook. Sending through a private Outlook.com account does not work, because Microsoft only accepts OAuth there. In production, use the company SMTP relay instead. Usually it needs no password, so `EMAIL_PASSWORD` stays empty.

Besides the email, every run saves the report as an Excel file, e.g. `reports/delta-report-lauf-12.xlsx`. The file contains a filterable table with all fields and clickable links. Set `report_output: "excel"` to skip the email entirely, or `"mail"` to skip the file.

To export all stored products to Excel, run **Datenbank exportieren** in VS Code or:

```
python main.py --export
```

The file is saved as `exports/produkte-<date>.xlsx`. Close an open Excel file before exporting again on the same day.

To resend a stored report without a new search (e.g. after a failed delivery), pass the run ID:

```
python main.py --send-report 3
```

All settings, the editable email template and error handling are described in the [email guide](doc/e-mail-versand.md).

## Handover

| Feature | Documentation |
|---|---|
| #7 · Search limits and filters | [Settings in `config.yaml`](#usage) |
| #22 · Shop discovery | Brave Search in [agent/search.py](agent/search.py), product pages in [agent/shops.py](agent/shops.py) |
| #8 · Product extraction | [Output schema and examples](doc/ticket-8-produktextraktion.md), [classification options and aliases](classification.yaml) |
| #9 · SQLite storage | [UML model, migration, and timestamp behavior](doc/datenmodell.md) |
| #12 · Delta report | [Report behavior](doc/datenmodell.md#delta-report-im-prototyp), [example CSV](doc/beispiel-delta-report.csv) |
| #10, #11 · Duplicates and changes | [Delta report and email](#delta-report-and-email), `speichere_produkt` in [main.py](main.py) |
| #17, #32 · Excel report and export | [agent/excel.py](agent/excel.py), [Delta report and email](#delta-report-and-email) |
| #33 · Email as table | `_als_html` and `_als_text` in [agent/mail.py](agent/mail.py) |
| #13 · Email delivery | [SMTP setup, editable template, and retry](doc/e-mail-versand.md) |

Run the automated tests with `python -m pytest -q`.

## Project structure

```
vw-automotive-ai-agent/
├── main.py            # Entry point: starts a search run
├── config.yaml        # Settings (search terms, limits, filters, model)
├── classification.yaml # Product classification options and aliases
├── requirements.txt   # Python dependencies
├── agent/
│   ├── settings.py    # Loads config.yaml
│   ├── search.py      # Finds shops with the Brave Search API
│   ├── database.py    # SQLite database  
│   ├── shops.py       # Finds product pages in a shop 
│   ├── llm.py         # Extraction with the local LLM 
│   ├── report.py      # Delta report
│   ├── excel.py       # Excel report and database export
│   └── mail.py        # SMTP delivery
├── templates/         # Editable email text
├── doc/               # Handover documentation
├── test_*.py          # Automated tests (pytest)
├── data/              # Local database files (not committed)
└── .vscode/
    └── launch.json    # "Suchlauf starten" run configuration
```

## Team

- Franco Reque Ucancial
- Ali Sener
- Halil Yesilöz

Project with Companies, Leibniz Universität Hannover

## Duplikate in VS Code prüfen

Nach dem Suchlauf in der Befehlspalette **Duplikate prüfen** öffnen. Dort lassen sich Angebote zweier Shops vergleichen, zusammenführen oder getrennt lassen. Die [Duplikat- und Rechercheanleitung](doc/duplikate-und-webrecherche.md) erklärt die lokale Installation der Erweiterung, die Prüfansicht und die Meldungen des Brave-Suchlaufs.
