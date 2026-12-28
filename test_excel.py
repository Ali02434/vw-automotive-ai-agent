from contextlib import closing

from openpyxl import load_workbook

from agent.database import connect, init_db, save_product
from agent.excel import exportiere_datenbank, report_als_excel
from agent.report import EMPTY_REPORT

REPORT = (
    "status,name,beschreibung,preis,url,bereich,kategorie,modifikation,legalitaet,quelle,quellentyp,tags\n"
    "neu,Heckspoiler,Spoiler aus ABS,229.0,https://shop.example/spoiler,Exterieur,Karosserie,,,shop.example,Shop,\"Optik, ABE\"\n"
    "geändert,Gewindefahrwerk,KW V1,1229.0,https://shop.example/kw,Antriebsstrang,Fahrwerk,Gewindefahrwerk,,shop.example,Shop,\n"
)


def test_report_als_excel(tmp_path):
    pfad = report_als_excel(REPORT, 7, tmp_path)
    assert pfad.name == "delta-report-lauf-7.xlsx"

    blatt = load_workbook(pfad).active
    assert blatt["A1"].value == "Status"
    assert blatt["B2"].value == "Heckspoiler"
    assert blatt["C2"].value == 229.0
    assert blatt["J2"].value == "Optik, ABE"
    assert blatt["A3"].value == "geändert"
    assert blatt["K3"].hyperlink.target == "https://shop.example/kw"
    assert "Produkte" in blatt.tables


def test_leerer_report(tmp_path):
    blatt = load_workbook(report_als_excel(EMPTY_REPORT, 8, tmp_path)).active
    assert blatt["A1"].value == EMPTY_REPORT


def test_datenbank_export(tmp_path):
    with closing(connect(tmp_path / "test.db")) as connection:
        init_db(connection)
        save_product({"url": "https://shop.example/spoiler", "name": "Heckspoiler", "preis": 229,
                      "tags": ["Optik"]}, connection)
        pfad = exportiere_datenbank(connection, tmp_path / "exports")

    blatt = load_workbook(pfad).active
    kopf = [zelle.value for zelle in blatt[1]]
    assert "Erstellt am (UTC)" in kopf
    assert blatt["B2"].value == "Heckspoiler"
    assert blatt["C2"].value == 229.0
    assert blatt.max_row == 2
