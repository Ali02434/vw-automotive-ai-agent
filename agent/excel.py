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

    if not zeilen:
        blatt["A1"] = leer_text
        blatt.column_dimensions["A"].width = 50
        mappe.save(pfad)
        return pfad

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
    tabelle = Table(displayName="Produkte", ref=f"A1:{letzte_spalte}{len(zeilen) + 1}")
    tabelle.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    blatt.add_table(tabelle)
    blatt.freeze_panes = "A2"

    mappe.save(pfad)
    return pfad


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
    pfad = _ordner(ordner) / f"produkte-{date.today().isoformat()}.xlsx"
    return schreibe_tabelle(produkte, EXPORT_SPALTEN, pfad, "Produkte",
                            "Die Datenbank enthält noch keine Produkte.")
