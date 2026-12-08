import time

from agent.settings import loadconfig
from agent.shops import find_products
from agent.llm import extract_info
from agent.database import save_product
from agent.search import find_shops


if __name__ == "__main__":
    start = time.time()
    config = loadconfig()

    if config["shop_source"] == "brave":
        shops = find_shops(config)
    else:
        shops = config["shops"]

    for shop in shops:
        for product in find_products(shop, limit=min(3, config["limit"]),
                                     vehicle_keywords=config.get("vehicle_keywords")):
            result = extract_info(product["text"], config)
            save_product({**result, "url": product["url"]})
            print(product["url"], result)

    print(f"Dauer: {time.time() - start:.0f} Sekunden")
