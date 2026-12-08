import os
import requests
from urllib.parse import urlsplit
from dotenv import load_dotenv

load_dotenv()


def find_shops(config):
    """Sucht mit der Brave Search API nach Online-Shops und gibt deren URLs zurück."""
    api_key = os.getenv("BRAVE_API_KEY")
    if not api_key:
        print("Kein BRAVE_API_KEY in der .env gefunden.")
        return []

    shops = []
    gesehene_domains = []

    for begriff in config["search_terms"]:
        r = requests.get(
            "https://api.search.brave.com/res/v1/web/search",
            headers={"X-Subscription-Token": api_key, "Accept": "application/json"},
            params={"q": begriff, "count": 10, "country": "de"},
            timeout=30
        )
        r.raise_for_status()

        for treffer in r.json().get("web", {}).get("results", []):
            url = treffer["url"]
            domain = urlsplit(url).netloc

            # Seiten, die keine Shops sind, überspringen (z. B. YouTube)
            if any(ausschluss in domain for ausschluss in config["exclude_domains"]):
                continue
            # pro Shop nur ein Treffer
            if domain in gesehene_domains:
                continue

            gesehene_domains.append(domain)
            shops.append(url)
            print(f"Shop gefunden: {url}")

            if len(shops) >= config["max_shops"]:
                return shops

    return shops
