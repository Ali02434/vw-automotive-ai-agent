"""Speichert den Delta-Report und den Datenbank-Export als Excel-Datei."""

import csv
import io
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from agent.database import list_products
from agent.report import EMPTY_REPORT
from agent.duplicates import price_ranges

PROJEKT_ORDNER = Path(__file__).resolve().parent.parent

# Jede Spalte: (Feld, Überschrift, Breite)
REPORT_SPALTEN = [
    ("status", "Status", 11),
    ("name", "Name", 40),
    ("preis", "Preis (€)", 11),
    ("quelle", "Shop", 24),
    ("bereich", "Bereich", 16),
    ("kategorie", "Kategorie", 16),
    ("modifikation", "Modifikation", 18),
    ("legalitaet", "Legalität", 30),
    ("beschreibung", "Beschreibung", 60),
    ("tags", "Tags", 24),
    ("url", "Link", 40),
]

EXPORT_SPALTEN = [
    ("id", "ID", 6),
    ("name", "Name", 40),
    ("preis", "Preis (€)", 11),
    ("quelle", "Shop", 24),
    ("bereich", "Bereich", 16),
    ("kategorie", "Kategorie", 16),
    ("modifikation", "Modifikation", 18),
    ("legalitaet", "Legalität", 30),
    ("beschreibung", "Beschreibung", 60),
    ("tags", "Tags", 24),
    ("quellentyp", "Quellentyp", 12),
    ("url", "Link", 40),
    ("created_at", "Erstellt am (UTC)", 22),
    ("updated_at", "Geändert am (UTC)", 22),
]


def _ordner(ordner):
    """Relative Ordner liegen im Projektordner."""
    pfad = Path(ordner)
    if not pfad.is_absolute():
        pfad = PROJEKT_ORDNER / pfad
    return pfad


def _zellwert(wert):
    if isinstance(wert, list):
        return ", ".join(wert)
    if wert == "":
        return None
    return wert


def _als_zahl(preis):
    """Preise wie "1229.0" werden zur Zahl, Texte wie "ab 100" bleiben Text."""
    if preis is None or preis == "":
        return None
    try:
        return float(preis)
    except (TypeError, ValueError):
        return preis


def schreibe_tabelle(zeilen, spalten, pfad, blattname, leer_text):
    """Schreibt die Zeilen als formatierte Excel-Tabelle und gibt den Pfad zurück."""
    if isinstance(pfad, (str, Path)):
        pfad = Path(pfad)
        pfad.parent.mkdir(parents=True, exist_ok=True)

    mappe = Workbook()
    blatt = mappe.active
    blatt.title = blattname
    _fuellen(blatt, zeilen, spalten, leer_text)
    mappe.save(pfad)
    return pfad


def _fuellen(blatt, zeilen, spalten, leer_text):
    if not zeilen:
        blatt["A1"] = leer_text
        blatt.column_dimensions["A"].width = 50
        return

    # Kopfzeile
    blatt.append([ueberschrift for feld, ueberschrift, breite in spalten])

    # Eine Zeile pro Produkt
    for zeile in zeilen:
        werte = []
        for feld, ueberschrift, breite in spalten:
            wert = zeile.get(feld)
            if feld == "preis":
                wert = _als_zahl(wert)
            werte.append(_zellwert(wert))
        blatt.append(werte)

    # Spaltenbreiten, Umbruch und Preisformat
    for nummer, (feld, ueberschrift, breite) in enumerate(spalten, start=1):
        buchstabe = get_column_letter(nummer)
        blatt.column_dimensions[buchstabe].width = breite
        for zelle in blatt[buchstabe][1:]:
            zelle.alignment = Alignment(wrap_text=True, vertical="top")
            if feld == "preis" and isinstance(zelle.value, float):
                zelle.number_format = "#,##0.00"
            if feld == "url" and zelle.value:
                zelle.hyperlink = zelle.value
                zelle.font = Font(color="0563C1", underline="single")

    # Als Excel-Tabelle mit Filter in der Kopfzeile
    letzte_spalte = get_column_letter(len(spalten))
    tabelle = Table(displayName="Angebote" if blatt.title == "Angebote" else "Produkte", ref=f"A1:{letzte_spalte}{len(zeilen) + 1}")
    tabelle.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    blatt.add_table(tabelle)
    blatt.freeze_panes = "A2"



def report_zeilen(body):
    """Liest den gespeicherten CSV-Report als Liste von Zeilen."""
    if body.strip() == EMPTY_REPORT:
        return []
    return list(csv.DictReader(io.StringIO(body)))


def report_als_excel(body, run_id, ordner="reports"):
    """Speichert den Delta-Report eines Suchlaufs als Excel-Datei."""
    pfad = _ordner(ordner) / f"delta-report-lauf-{run_id}.xlsx"
    return schreibe_tabelle(report_zeilen(body), REPORT_SPALTEN, pfad, "Delta-Report", EMPTY_REPORT)


def report_als_bytes(body):
    """Erstellt die Excel-Datei des Reports im Speicher, z. B. für den Mail-Anhang."""
    puffer = io.BytesIO()
    schreibe_tabelle(report_zeilen(body), REPORT_SPALTEN, puffer, "Delta-Report", EMPTY_REPORT)
    return puffer.getvalue()


def exportiere_datenbank(connection, ordner="exports"):
    """Exportiert alle gespeicherten Produkte als Excel-Datei."""
    produkte = list_products(connection)
    zuordnung = dict(connection.execute("SELECT product_id, group_id FROM product_group_members"))
    geaendert = dict(connection.execute("SELECT id, updated_at FROM product_groups"))
    angebote = {}
    for produkt in produkte:
        gruppe = zuordnung.get(produkt["id"], produkt["id"])
        angebote.setdefault(gruppe, []).append({**produkt, "produkt_id": gruppe})
    uebersicht = []
    for gruppe, zeilen in angebote.items():
        erster = zeilen[0]
        preise = []
        for preis in price_ranges(zeilen):
            einheit = f" pro {preis['unit']}" if preis["unit"] else ""
            preise.append(f"{preis['min'] or 'offen'} bis {preis['max'] or 'offen'} EUR{einheit}")
        uebersicht.append({
            **erster,
            "updated_at": geaendert.get(gruppe, erster["updated_at"]),
            "quellen": ", ".join(sorted({zeile["quelle"] or zeile["url"] for zeile in zeilen})),
            "preisbereich": "; ".join(preise),
        })
    pfad = _ordner(ordner) / f"produkte-{date.today().isoformat()}.xlsx"
    pfad.parent.mkdir(parents=True, exist_ok=True)
    mappe = Workbook()
    produkte_blatt = mappe.active
    produkte_blatt.title = "Produkte"
    spalten = EXPORT_SPALTEN + [("quellen", "Quellen", 34), ("preisbereich", "Preisbereich", 34)]
    _fuellen(produkte_blatt, uebersicht, spalten, "Die Datenbank enthält noch keine Produkte.")
    _fuellen(mappe.create_sheet("Angebote"), [row for rows in angebote.values() for row in rows],
             [("produkt_id", "Produkt-ID", 13), *EXPORT_SPALTEN], "Keine Angebote.")
    mappe.save(pfad)
    return pfad
