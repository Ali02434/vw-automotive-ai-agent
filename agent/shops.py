"""Find product pages in configured shops."""

import json
import re
import sys
from dataclasses import dataclass
from collections import deque
from urllib.parse import urljoin, urlsplit, urldefrag

import requests
from bs4 import BeautifulSoup

from agent.search import safe_url, web_host


@dataclass
class CrawlStats:
    attempted: int = 0
    readable: int = 0


MODIFICATION = re.compile(
    r"fahrwerk|feder|auspuff|abgas|endrohr|ansaug|ladeluft|intercooler|bremse|"
    r"spoiler|lippe|diffusor|schweller|ansatz|bodykit|downpipe|stabilisator|"
    r"felge|spurverbreiterung|distanzscheibe|tieferlegung|chiptuning", re.I
)


def _normalize(text):
    """Kleinschreibung und - / _ als Leerzeichen, damit "Golf-8" und "golf 8" gleich sind."""
    return re.sub(r"[-_/]+", " ", text.lower())


def _fits_vehicle(text, vehicle_keywords):
    """Prüft, ob einer der Fahrzeug-Begriffe im Text vorkommt. Ohne Begriffe passt alles."""
    if not vehicle_keywords:
        return True
    text = _normalize(text)
    for keyword in vehicle_keywords:
        if _normalize(keyword) in text:
            return True
    return False


def _is_product_page(soup):
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            pending = [json.loads(script.string or "")]
        except ValueError:
            continue
        while pending:
            item = pending.pop()
            if isinstance(item, dict):
                types = item.get("@type", [])
                if isinstance(types, str):
                    types = [types]
                if isinstance(types, list) and any(
                    isinstance(t, str) and t.rsplit("/", 1)[-1] == "Product" for t in types
                ):
                    return True
                pending.extend(item.values())
            elif isinstance(item, list):
                pending.extend(item)

    price = soup.select_one('[itemprop="price"], [class*="price"], [id*="price"]')
    price = price or soup.find(string=re.compile(r"(?:€|\$|£)\s*\d|\d[\d.,]*\s*(?:€|\$|£|EUR|USD)"))
    cart = soup.select_one('form.cart, [name="add-to-cart"], .single_add_to_cart_button')
    if not cart:
        cart = any(re.search(r"in den warenkorb|add to cart|buy now|jetzt kaufen",
                             button.get_text(" ", strip=True) + " " + button.get("value", ""), re.I)
                   for button in soup.select('button, input[type="submit"]'))
    return bool(soup.find("h1") and price and cart)


def find_products(shop_url, limit=3, max_pages=40, vehicle_keywords=None, *, stats=None):
    """Return product URLs and visible text found by following internal links."""
    stats = CrawlStats() if stats is None else stats
    host = web_host(shop_url)
    queue, seen, products = deque([shop_url]), set(), []

    while queue and len(seen) < max_pages and len(products) < limit:
        url = queue.popleft()
        if url in seen:
            continue
        seen.add(url)
        stats.attempted += 1
        try:
            if not web_host(url):
                raise ValueError("ungültige HTTP(S)-Adresse")
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "")
            if isinstance(content_type, str) and content_type and not any(kind in content_type.lower()
                                        for kind in ("text/html", "application/xhtml+xml")):
                raise ValueError("kein HTML")
            soup = BeautifulSoup(response.text, "html.parser")
            visible = soup.body or soup
            if not visible.get_text(" ", strip=True):
                raise ValueError("kein lesbarer Inhalt")
        except (requests.RequestException, ValueError) as exc:
            reason = str(exc) if not isinstance(exc, requests.RequestException) else type(exc).__name__
            if isinstance(exc, requests.RequestException) and exc.response is not None:
                reason = f"HTTP {exc.response.status_code}"
            print(f"Abruf fehlgeschlagen: {safe_url(url)} ({reason})", file=sys.stderr)
            continue

        stats.readable += 1
        title = soup.find("h1")
        if _is_product_page(soup):
            title_text = title.get_text(" ", strip=True) if title else ""
            # nur Modifikationen, die zum gesuchten Fahrzeug passen
            if MODIFICATION.search(title_text) and _fits_vehicle(title_text, vehicle_keywords):
                for tag in soup.select("script, style, nav, header, footer, noscript"):
                    tag.decompose()
                products.append({"url": url, "text": soup.get_text(" ", strip=True)})
                continue
            # Nur die Startseite trotzdem weiter durchsuchen: Manche Kategorieseiten sehen
            # wie Produktseiten aus (Preise und Warenkorb-Buttons in der Liste), z. B. bei
            # csr-automotive.com. Bei anderen unpassenden Produktseiten hier aufhören.
            if url != shop_url:
                continue

        # Menü, Kopf- und Fußzeile ignorieren, damit der Agent bei der Produktliste bleibt
        for tag in soup.select("nav, header, footer, aside"):
            tag.decompose()

        links = []
        for link in soup.select("a[href]"):
            try:
                target = urldefrag(urljoin(url, link["href"])).url
            except ValueError:
                continue
            if web_host(target) == host and target not in seen:
                # passt der Link zum Fahrzeug? (Adresse oder Linktext)
                fits = _fits_vehicle(target + " " + link.get_text(" ", strip=True), vehicle_keywords)
                links.append((target, fits))

        # zuerst Links zum Fahrzeug, dann Links mit "vw" oder "/produkt/" in der Adresse
        links.sort(key=lambda item: (not item[1],
                                     "vw" not in urlsplit(item[0]).path,
                                     "/produkt/" not in urlsplit(item[0]).path))
        queue.extendleft(reversed([target for target, fits in links]))

    return products
