from time import time

from agent.settings import loadconfig
from agent.shops import find_products
from agent.llm import extract_info
from agent.database import save_product
import time


if __name__ == "__main__":
    config = loadconfig()
    for shop in config["shops"]:
        for product in find_products(shop, limit=min(3, config["limit"])):
            result = extract_info(product["text"], config)
            save_product({**result, "url":product["url"]})
            print(product["url"], result)
  
    start = time.time()
    # ... Suchlauf ...
    print(f"Dauer: {time.time() - start:.0f} Sekunden")