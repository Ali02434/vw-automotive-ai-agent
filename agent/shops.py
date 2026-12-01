"""Lokale Browserwerkzeuge für Google-Treffer und sichtbare Seiteninhalte."""

from contextlib import contextmanager
from ipaddress import ip_address
from socket import SOCK_STREAM, getaddrinfo, gaierror
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

SEARCH_URL = "https://www.google.de/search"
GOOGLE_HOSTS = {"www.google.de", "google.de", "www.google.com", "google.com"}
NAVIGATION_TIMEOUT = 20_000
NO_RESULTS = (
    "keine ergebnisse", "keine treffer", "keine entsprechenden dokumente",
    "did not match any documents", "no results found",
)

# Die verlinkten Überschriften stehen im organischen Ergebnisbereich in Rangfolge.
_RESULT_LINKS = """
    root => Array.from(root.querySelectorAll('a[href]'))
        .filter(link => link.querySelector('h3')?.getClientRects().length &&
            !link.closest('[data-text-ad], [data-ad], [data-pla], #tads, #bottomads, g-scrolling-carousel'))
        .map(link => link.href)
"""

_VISIBLE_PAGE = """
    () => {
        const main = document.querySelector('main, [role="main"], article');
        const root = main?.innerText.trim() ? main : document.body;
        const links = Array.from(root.querySelectorAll('a[href]'))
            .filter(link => link.getClientRects().length)
            .map(link => [(link.innerText || link.getAttribute('aria-label') || '').trim(), link.href]);
        return {content: root.innerText.trim().slice(0, 5000), links};
    }
"""


class WebError(RuntimeError):
    """Der Browser konnte eine Suche oder einzelne Seite nicht verarbeiten."""


def web_url(value):
    """Übernimmt HTTP(S)-URLs ohne Zugangsdaten und Seitenfragment."""
    if not isinstance(value, str) or "\\" in value or any(char.isspace() for char in value):
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme in ("https", "http") and parts.hostname and parts.username is None:
            if parts.port in (None, 80, 443):
                return parts._replace(fragment="").geturl()
    except ValueError:
        pass
    return None


def _public_host(host):
    """Erlaubt öffentliche Adressen für die vom Agenten gewählten Seiten."""
    if "." not in host and ":" not in host:
        return False
    try:
        addresses = getaddrinfo(host, None, type=SOCK_STREAM)
    except gaierror:
        return False
    return bool(addresses) and all(ip_address(record[4][0]).is_global for record in addresses)


def _organic_url(value):
    """Entpackt Google-Weiterleitungslinks und verwirft Google-interne Ziele."""
    url = web_url(value)
    if url is None:
        return None
    parts = urlsplit(url)
    if parts.hostname in GOOGLE_HOSTS and parts.path == "/url":
        params = parse_qs(parts.query)
        url = web_url((params.get("q") or params.get("url") or [None])[0])
    if url and urlsplit(url).hostname not in GOOGLE_HOSTS:
        return url
    return None


def _is_google_search(url):
    """Stellt sicher, dass ein Verweis zur Google-Ergebnisseite führt."""
    parts = urlsplit(url)
    return parts.hostname in GOOGLE_HOSTS and parts.path == "/search"


@contextmanager
def browser_session():
    """Öffnet für einen Suchlauf einen Chromium-Kontext ohne Benutzerprofil."""
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(
                channel="chromium", chromium_sandbox=True, timeout=NAVIGATION_TIMEOUT
            )
        except PlaywrightError:
            raise WebError(
                "Chromium konnte nicht starten. Installiere den Browser mit "
                "'python -m playwright install chromium'."
            ) from None
        try:
            try:
                context = browser.new_context(
                    locale="de-DE", accept_downloads=False, service_workers="block"
                )
                context.set_default_timeout(NAVIGATION_TIMEOUT)
                page = context.new_page()
            except PlaywrightError:
                raise WebError("Der Chromium-Browserkontext konnte nicht angelegt werden.") from None
            yield BrowserTools(page)
        finally:
            browser.close()


class BrowserTools:
    """Liest Google und Shop-Seiten in demselben lokalen Browser-Tab."""

    def __init__(self, page):
        self.page = page

    def _open(self, url):
        """Navigiert zu einer Seite und liefert ihren HTTP-Status."""
        try:
            response = self.page.goto(url, wait_until="domcontentloaded")
        except PlaywrightTimeout:
            raise WebError("Browser: Zeitlimit beim Seitenabruf überschritten.") from None
        except PlaywrightError:
            raise WebError("Browser: Seitenabruf fehlgeschlagen.") from None
        if response is None:
            raise WebError("Browser: Der Seitenabruf lieferte keine HTTP-Antwort.")
        return response.status

    def _google_result_page(self, url):
        """Öffnet die Trefferliste und behandelt Googles Einwilligungsdialog."""
        status = self._open(url)
        reject = self.page.get_by_role("button", name="Alle ablehnen", exact=True)
        consent_redirect = urlsplit(self.page.url).hostname in {
            "consent.google.de", "consent.google.com"
        }
        if consent_redirect or reject.count():
            try:
                reject.click(timeout=5000)
                if consent_redirect:
                    self.page.wait_for_url(_is_google_search, wait_until="domcontentloaded")
            except PlaywrightError:
                raise WebError("Google-Suche: Einwilligungsdialog konnte nicht abgeschlossen werden.") from None
        if status == 429 or urlsplit(self.page.url).path.startswith("/sorry"):
            raise WebError("Google-Suche: Google hat die automatisierte Suche blockiert.")
        if status >= 400 or not _is_google_search(self.page.url):
            raise WebError(f"Google-Suche: Ergebnisseite nicht verfügbar (HTTP {status}).")

    def search_google(self, topic, limit):
        """Liefert bis zu limit eindeutige organische Treffer in sichtbarer Reihenfolge."""
        url = f"{SEARCH_URL}?{urlencode({'q': topic, 'hl': 'de', 'gl': 'de'})}"
        visited = set()
        urls = {}
        while url and url not in visited and len(visited) < limit:
            visited.add(url)
            self._google_result_page(url)
            root = self.page.locator("#rso")
            try:
                # Die Ergebniselemente können nach der ersten Browsernavigation erscheinen.
                if not root.count():
                    text = self.page.locator("body").inner_text().casefold()
                    if any(marker in text for marker in NO_RESULTS):
                        break
                    try:
                        root.wait_for(state="attached", timeout=2500)
                    except PlaywrightTimeout:
                        if urlsplit(self.page.url).path.startswith("/sorry"):
                            raise WebError("Google-Suche: Google hat die automatisierte Suche blockiert.") from None
                        raise WebError("Google-Suche: Organischer Ergebnisbereich fehlt.") from None
                for link in root.evaluate(_RESULT_LINKS):
                    target = _organic_url(link)
                    if target:
                        urls[target] = None
                        if len(urls) >= limit:
                            return list(urls)

                next_link = self.page.locator("#pnnext, a[rel='next']").first
                url = next_link.evaluate("link => link.href") if next_link.count() else None
            except PlaywrightError:
                raise WebError("Google-Suche: Trefferliste konnte nicht gelesen werden.") from None
            if url and not _is_google_search(url):
                break
        return list(urls)

    def read_page(self, url):
        """Liefert sichtbaren Text, Links und die aufgelöste Quell-URL."""
        target = web_url(url)
        if target is None or not _public_host(urlsplit(target).hostname):
            raise WebError("Browser: Die URL ist keine erreichbare öffentliche Webadresse.")
        status = self._open(target)
        if not 200 <= status < 300:
            raise WebError(f"Browser: Die Seite lieferte HTTP {status}.")
        source = web_url(self.page.url)
        if source is None or not _public_host(urlsplit(source).hostname):
            raise WebError("Browser: Die Weiterleitung führt zu keiner öffentlichen Webadresse.")
        try:
            result = self.page.evaluate(_VISIBLE_PAGE)
        except PlaywrightError:
            raise WebError("Browser: Sichtbarer Seiteninhalt konnte nicht gelesen werden.") from None
        if not result["content"]:
            raise WebError("Browser: Die Seite lieferte keinen lesbaren Text.")
        return {"url": source, **result}
