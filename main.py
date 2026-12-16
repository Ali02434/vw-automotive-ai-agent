import time
from contextlib import closing

from agent.settings import loadconfig
from agent.shops import find_products
from agent.llm import extract_info
from agent.database import connect, get_db_path, init_db, save_product
from agent.search import find_shops


def passt_zum_filter(result,config):
    if result["bereich"] is not None and result["bereich"] not in config["search_areas"]:
        return False

    preis = result["preis"]
    if isinstance(preis, (int,float)):
        if config["min_price"] is not None and preis < config["min_price"]:
            return False
        if config["max_price"] is not None and preis > config["max_price"]:
            return False
    return True

if __name__ == "__main__":
    start = time.time()
    config = loadconfig()

    with closing(connect(get_db_path(config))) as connection:
        init_db(connection)
        if config["shop_source"] == "brave":
            shops = find_shops(config)
        else:
            shops = config["shops"]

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

    print(f"Dauer: {time.time() - start:.0f} Sekunden")
