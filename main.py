import argparse
import sys
import time
from contextlib import closing

from agent.database import connect, get_db_path, init_db, save_product
from agent.llm import extract_info
from agent.mail import MailError, load_mail_settings, send_delta_report
from agent.report import fail_search_run, finish_search_run, start_search_run
from agent.search import find_shops
from agent.settings import loadconfig
from agent.shops import find_products


def passt_zum_filter(result, config):
    if result["bereich"] is not None and result["bereich"] not in config["search_areas"]:
        return False

    preis = result["preis"]
    if isinstance(preis, (int, float)):
        if config["min_price"] is not None and preis < config["min_price"]:
            return False
        if config["max_price"] is not None and preis > config["max_price"]:
            return False
    return True


def _search(config, connection):
    start = time.monotonic()
    run_id = start_search_run(connection)
    try:
        shops = find_shops(config) if config["shop_source"] == "brave" else config["shops"]
        gespeichert = 0
        for shop in shops:
            if gespeichert >= config["limit"]:
                break
            for product in find_products(shop, limit=config["products_per_shop"],
                                         vehicle_keywords=config.get("vehicle_keywords")):
                result = extract_info(product["text"], config, source_url=product["url"])
                if not passt_zum_filter(result, config):
                    print("Übersprungen (Bereich/Preis):", product["url"])
                    continue
                save_product(result, connection)
                gespeichert += 1
                print(product["url"], result)
                if gespeichert >= config["limit"]:
                    break
        body = finish_search_run(connection, run_id)
    except (Exception, KeyboardInterrupt):
        fail_search_run(connection, run_id)
        raise

    print(f"Delta-Report für Suchlauf {run_id}")
    print(body.rstrip("\r\n"))
    print(f"Dauer: {time.monotonic() - start:.0f} Sekunden")
    return run_id


def main(argv=None):
    parser = argparse.ArgumentParser(description="Produktsuche und Versand des Delta-Reports")
    parser.add_argument("--send-report", type=int, metavar="SUCHLAUF_ID",
                        help="einen vorhandenen Delta-Report ohne neue Suche versenden")
    args = parser.parse_args(argv)
    config = loadconfig()

    with closing(connect(get_db_path(config))) as connection:
        init_db(connection)
        run_id = args.send_report if args.send_report is not None else _search(config, connection)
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