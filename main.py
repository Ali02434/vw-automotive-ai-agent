"""Startet die Google-Recherche und speichert gefundene Produkte lokal."""

import logging
import sqlite3
from contextlib import closing

from agent.database import connect, get_db_path, init_db, save_product
from agent.llm import ModelError
from agent.research import research_products
from agent.search_topic import SEARCH_TOPIC
from agent.settings import loadconfig
from agent.shops import WebError, browser_session

LOGGER = logging.getLogger(__name__)


def main():
    """Führt den Suchlauf aus und liefert den Exitcode für Terminal und VS Code."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    count = 0
    try:
        config = loadconfig()
        with closing(connect(get_db_path(config))) as connection, browser_session() as browser:
            init_db(connection)
            for product in research_products(config, SEARCH_TOPIC, browser):
                save_product(product, connection)
                LOGGER.info("Gespeichert oder bereits vorhanden: %s (%s)",
                            product["name"], product["url"])
                count += 1
    except (ValueError, WebError, ModelError, sqlite3.Error) as error:
        LOGGER.error("Suchlauf abgebrochen: %s", error)
        return 1

    LOGGER.info("Suchlauf abgeschlossen. Verarbeitete Produkte: %d", count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
