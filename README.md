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
| `limit` | Product limit, capped at three offers per shop by the current search entry point |
| `llm.model` | Ollama model used for extraction |
| `llm.url` | Address of the Ollama server |
| `shops` | Online shops the agent searches |
| `database.path` | Path to the local SQLite database |

## Handover

| Feature | Documentation |
|---|---|
| #8 · Product extraction | [Output schema and examples](doc/ticket-8-produktextraktion.md), [classification options and aliases](classification.yaml) |
| #9 · SQLite storage | [UML model, migration, and timestamp behavior](doc/datenmodell.md) |
| #12 · Delta report | [Report behavior](doc/datenmodell.md#delta-report-im-prototyp), [example CSV](doc/beispiel-delta-report.csv) |
| #13 · Email delivery | [SMTP setup, editable template, and retry](doc/e-mail-versand.md) |

The report consumes classified change events. Automatic product matching and change detection are tracked in #10 and #11. Run the automated tests with `python -m pytest -q`.

## Project structure

```
vw-automotive-ai-agent/
├── main.py            # Entry point: starts a search run
├── config.yaml        # Settings (limit, model, shops)
├── classification.yaml # Product classification options and aliases
├── requirements.txt   # Python dependencies
├── agent/
│   ├── settings.py    # Loads config.yaml
│   ├── database.py    # SQLite database  
│   ├── shops.py       # Fetches shop pages 
│   ├── llm.py         # Extraction with the local LLM 
│   ├── report.py      # Delta report
│   └── mail.py        # SMTP delivery
├── templates/         # Editable email text
├── data/              # Local database files (not committed)
└── .vscode/
    └── launch.json    # "Suchlauf starten" run configuration
```

## Team

- Franco Reque Ucancial
- Ali Sener
- Halil Yesilöz

Project with Companies, Leibniz Universität Hannover
