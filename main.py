import time
from contextlib import closing

from agent.settings import loadconfig
from agent.shops import find_products
from agent.llm import extract_info
from agent.database import connect, get_db_path, init_db, save_product
from agent.report import fail_search_run, finish_search_run, start_search_run
from agent.search import find_shops


if __name__ == "__main__":
    start = time.time()
    config = loadconfig()

    with closing(connect(get_db_path(config))) as connection:
        init_db(connection)
        run_id = start_search_run(connection)
        try:
            if config["shop_source"] == "brave":
                shops = find_shops(config)
            else:
                shops = config["shops"]

            for shop in shops:
                for product in find_products(shop, limit=min(3, config["limit"]),
                                             vehicle_keywords=config.get("vehicle_keywords")):
                    result = extract_info(product["text"], config, source_url=product["url"])
                    save_product(result, connection)
                    print(product["url"], result)
            report_body = finish_search_run(connection, run_id)
        except (Exception, KeyboardInterrupt):
            fail_search_run(connection, run_id)
            raise

    print(report_body.rstrip("\r\n"))
    print(f"Dauer: {time.time() - start:.0f} Sekunden")
