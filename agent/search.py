"""Discover shops through Brave Search."""

import os
import sys
from urllib.parse import urlsplit

import requests
from dotenv import load_dotenv

load_dotenv()


class SearchError(RuntimeError):
    """Expected failure during web research."""


def web_host(url):
    try:
        parts = urlsplit(url)
        if parts.scheme in ("http", "https") and parts.hostname and not parts.username:
            return parts.hostname.removeprefix("www.")
    except (TypeError, ValueError, AttributeError):
        pass
    return None


def safe_url(url):
    if not web_host(url):
        return "(ungültige URL)"
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname}{parts.path}"


def _results(term, api_key):
    try:
        response = requests.get(
            "https://api.search.brave.com/res/v1/web/search",
            headers={"X-Subscription-Token": api_key, "Accept": "application/json"},
            params={"q": term, "count": 10, "country": "de", "result_filter": "web"},
            timeout=30,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        status = exc.response.status_code if exc.response is not None else None
        reason = "HTTP " + str(status) if status else type(exc).__name__
        if status == 429:
            reason += " (Rate-Limit erreicht)"
        raise SearchError(f"Brave-Suche für {term!r} fehlgeschlagen: {reason}") from None

    try:
        data = response.json()
        if data["type"] != "search" or not isinstance(data["query"]["original"], str):
            raise ValueError
        results = data["web"]["results"] if "web" in data else []
        if not isinstance(results, list):
            raise ValueError
        return results
    except (KeyError, TypeError, ValueError):
        raise SearchError(f"Brave-Suche für {term!r}: unerwartetes Antwortformat.") from None


def find_shops(config):
    api_key = os.getenv("BRAVE_API_KEY")
    if not api_key or not api_key.strip():
        raise SearchError("BRAVE_API_KEY fehlt in der Umgebung oder .env.")

    shops = {}
    seen_web_results = False
    for term in config["search_terms"]:
        results = _results(term, api_key)
        valid = [(item["url"], web_host(item["url"])) for item in results
                 if isinstance(item, dict) and isinstance(item.get("url"), str)
                 and web_host(item["url"])]
        if len(valid) < len(results):
            print(f"Brave-Suche für {term!r}: {len(results) - len(valid)} ungültige Treffer.",
                  file=sys.stderr)
        if results and not valid:
            raise SearchError(f"Brave-Suche für {term!r}: alle Treffer sind ungültig.")
        seen_web_results |= bool(valid)
        for url, domain in valid:
            if any(domain == excluded or domain.endswith("." + excluded)
                   for excluded in config["exclude_domains"]):
                continue
            if domain not in shops:
                shops[domain] = url
                print(f"Shop gefunden: {safe_url(url)}")
            if len(shops) >= config["max_shops"]:
                return list(shops.values())
    if not shops:
        reason = "alle Shop-Treffer herausgefiltert" if seen_web_results else "keine Webtreffer"
        print(f"Brave-Suche abgeschlossen: {reason}.")
    return list(shops.values())
