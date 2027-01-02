import argparse
import sys
import time
from contextlib import closing
from agent.llm import extract_info
from agent.excel import exportiere_datenbank, report_als_excel
from agent.mail import MailError, load_mail_settings, send_delta_report
from agent.duplicates import scan
from agent.search import SearchError, find_shops
from agent.settings import loadconfig
from agent.shops import CrawlStats, find_products
from agent.database import connect, get_db_path, init_db, save_product, get_product_by_url
from agent.report import fail_search_run, finish_search_run, start_search_run, record_product_change


def passt_zum_filter(result, config):
    bereiche = config.get("search_areas")

    if bereiche and result["bereich"] is not None and result["bereich"] not in bereiche:
        return False

    preis = result["preis"]
    if isinstance(preis, (int, float)):
        if config["min_price"] is not None and preis < config["min_price"]:
            return False
        if config["max_price"] is not None and preis > config["max_price"]:
            return False
    return True

def ist_duplikat(result, connection):
    """Gibt es schon ein Produkt mit gleichem Namen aus demselben Shop unter einer anderen URL?"""
    zeile = connection.execute(
        "SELECT url FROM products WHERE name = ? AND quelle = ? AND url != ?",
        (result.get("name"), result.get("quelle"), result["url"]),
    ).fetchone()
    return zeile is not None

def speichere_produkt(result, connection, run_id):
    """Speichert ein Produkt und merkt es für den Delta-Report vor, wenn es neu oder geändert ist"""
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        vorher = get_product_by_url(result["url"], connection)
        if vorher is None and ist_duplikat(result, connection):
            return "duplikat"
        produkt = save_product(result, connection)
        if vorher is None:
            status = "new"
        elif produkt["preis"] != vorher["preis"]:
            status = "changed"
        else:
            return None
        record_product_change(connection, run_id, produkt, status)
    return status


    
def _search(config, connection):
    start = time.monotonic()
    run_id = start_search_run(connection)
    try:
        shops = find_shops(config) if config["shop_source"] == "brave" else config["shops"]
        gespeichert = 0
        aenderungen = 0
        stats = CrawlStats()
        for shop in shops:
            if gespeichert >= config["limit"]:
                break
            for product in find_products(shop, limit=config.get("products_per_shop",3),
                                         vehicle_keywords=config.get("vehicle_keywords"), stats=stats):
                result = extract_info(product["text"], config, source_url=product["url"])
                if not passt_zum_filter(result, config):
                    print("Übersprungen (Bereich/Preis):", product["url"])
                    continue
                status = speichere_produkt(result, connection, run_id)
                gespeichert += 1
                aenderungen += status in ("new", "changed")
                print(status or "unverändert", product["url"], result)
                if gespeichert >= config["limit"]:
                    break
        print(f"Webabrufe: {stats.attempted} versucht, {stats.readable} lesbar, "
              f"{stats.attempted - stats.readable} fehlgeschlagen. "
              f"{aenderungen} Angebote neu oder mit geändertem Preis.")
        if stats.attempted and not stats.readable:
            raise SearchError("Keine der abgerufenen Seiten war lesbar.")
        new_candidates, pending = scan(connection, config)
        print(f"Duplikate: {new_candidates} neu, {pending} offen. "
              "In VS Code: Duplikate prüfen.")
        body = finish_search_run(connection, run_id)
    except (Exception, KeyboardInterrupt):
        fail_search_run(connection, run_id)
        raise

    print(f"Delta-Report für Suchlauf {run_id}")
    print(body.rstrip("\r\n"))
    print(f"Dauer: {time.monotonic() - start:.0f} Sekunden")
    return run_id


def speichere_excel_report(connection, run_id, config):
    """Speichert den Delta-Report des Suchlaufs als Excel-Datei."""
    body = connection.execute(
        "SELECT message_body FROM delta_reports WHERE run_id = ?", (run_id,)
    ).fetchone()[0]
    try:
        pfad = report_als_excel(body, run_id, config.get("report_folder", "reports"))
    except PermissionError:
        print("Excel-Report konnte nicht gespeichert werden. Ist die Datei geöffnet?", file=sys.stderr)
        return None
    print(f"Excel-Report gespeichert: {pfad}")
    return pfad


def main(argv=None):
    parser = argparse.ArgumentParser(description="Produktsuche und Versand des Delta-Reports")
    parser.add_argument("--send-report", type=int, metavar="SUCHLAUF_ID",
                        help="einen vorhandenen Delta-Report ohne neue Suche versenden")
    parser.add_argument("--export", action="store_true",
                        help="alle gespeicherten Produkte als Excel-Datei exportieren")
    args = parser.parse_args(argv)
    config = loadconfig()

    ausgabe = config.get("report_output", "beides")
    if ausgabe not in ("mail", "excel", "beides"):
        print("report_output in config.yaml muss mail, excel oder beides sein.", file=sys.stderr)
        return 1

    with closing(connect(get_db_path(config))) as connection:
        init_db(connection)

        if args.export:
            try:
                pfad = exportiere_datenbank(connection, config.get("export_folder", "exports"))
            except PermissionError:
                print("Export fehlgeschlagen. Ist die Excel-Datei noch geöffnet?", file=sys.stderr)
                return 1
            print(f"Export gespeichert: {pfad}")
            return 0

        try:
            run_id = args.send_report if args.send_report is not None else _search(config, connection)
        except SearchError as exc:
            print(f"Suchlauf fehlgeschlagen: {exc}", file=sys.stderr)
            return 1

        if args.send_report is None and ausgabe in ("excel", "beides"):
            speichere_excel_report(connection, run_id, config)
        if args.send_report is None and ausgabe == "excel":
            return 0

        try:
            mail_settings = load_mail_settings()
            if mail_settings is None:
                if args.send_report is not None:
                    raise MailError("EMAIL_RECEIVERS ist leer. Der Mailversand ist deaktiviert.")
                return 0
            sent = send_delta_report(connection, run_id, mail_settings)
        except MailError as exc:
            print(f"E-Mail für Suchlauf {run_id} fehlgeschlagen. {exc}", file=sys.stderr)
            print(f"Erneuter Versand: python main.py --send-report {run_id}", file=sys.stderr)
            return 1

        status = "an SMTP übergeben" if sent else "bereits an SMTP übergeben"
        print(f"E-Mail für Suchlauf {run_id} {status}.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())