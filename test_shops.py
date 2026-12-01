"""Browser-Vertragstests mit echten HTML-Seiten und simuliertem Netzwerk."""

from urllib.parse import parse_qs, urlsplit

import pytest

from agent import shops


@pytest.fixture
def browser():
    """Öffnet Chromium und liefert die Browserwerkzeuge des normalen Suchlaufs."""
    with shops.browser_session() as browser:
        yield browser


def test_google_preserves_organic_order_and_paginates(browser):
    queries = []

    def respond(route):
        query = parse_qs(urlsplit(route.request.url).query)
        queries.append(query)
        if "start" not in query:
            body = """
                <div id=tads><a href="https://ads.example/"><h3>Anzeige</h3></a></div>
                <div id=rso>
                    <div data-text-ad><a href="https://ads.example/"><h3>Anzeige</h3></a></div>
                    <a href="https://shop.example/#start"><h3>Erstes Ergebnis</h3></a>
                    <a href="/url?q=https%3A%2F%2Fzweiter.example%2F"><h3>Zweites Ergebnis</h3></a>
                    <a href="https://shop.example/#produkte"><h3>Duplikat</h3></a>
                </div>
                <a id=pnnext href="/search?q=Kfz-Tuning-Teile&start=10">Weiter</a>
            """
        else:
            body = """
                <div id=rso>
                    <a href="https://dritter.example/"><h3>Drittes Ergebnis</h3></a>
                    <a href="https://vierter.example/"><h3>Viertes Ergebnis</h3></a>
                </div>
            """
        route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)

    browser.page.route("https://www.google.de/search?*", respond)

    assert browser.search_google("Kfz-Tuning-Teile", 3) == [
        "https://shop.example/", "https://zweiter.example/", "https://dritter.example/"
    ]
    assert [query["q"] for query in queries] == [["Kfz-Tuning-Teile"]] * 2


def test_google_captcha_is_reported_as_failure(browser):
    browser.page.route("https://www.google.de/search?*", lambda route: route.fulfill(
        status=429, content_type="text/html", body="CAPTCHA"
    ))
    with pytest.raises(shops.WebError, match="Google hat die automatisierte Suche blockiert"):
        browser.search_google("Kfz-Tuning-Teile", 5)


def test_google_empty_results_are_distinct_from_an_unrecognized_layout(browser):
    browser.page.route("https://www.google.de/search?*", lambda route: route.fulfill(
        content_type="text/html; charset=utf-8", body="<p>Keine Ergebnisse gefunden.</p>"
    ))
    assert browser.search_google("Kfz-Tuning-Teile", 5) == []
    browser.page.route("https://www.google.de/search?*", lambda route: route.fulfill(
        content_type="text/html", body="<p>Unknown layout</p>"
    ))
    with pytest.raises(shops.WebError, match="Ergebnisbereich fehlt"):
        browser.search_google("Kfz-Tuning-Teile", 5)


def test_browser_reads_rendered_text_and_keeps_distinct_links(browser, monkeypatch):
    monkeypatch.setattr(shops, "_public_host", lambda host: host == "shop.example")
    url = "https://shop.example/fahrwerke"
    browser.page.route(url, lambda route: route.fulfill(content_type="text/html", body="""
        <nav>Menü außerhalb des Inhalts</nav>
        <main>
            <h1>Gewindefahrwerke</h1>
            <script>document.write('<p>Ab 499,90 EUR</p>')</script>
            <a href="/angebot-1">Details</a>
            <a href="/angebot-2">Details</a>
            <a style="display:none" href="/versteckt">Versteckt</a>
        </main>
    """))

    page = browser.read_page(url)
    assert page["url"] == url
    assert "Ab 499,90 EUR" in page["content"]
    assert "Menü" not in page["content"]
    assert page["links"] == [
        ["Details", "https://shop.example/angebot-1"],
        ["Details", "https://shop.example/angebot-2"],
    ]


def test_browser_rejects_nonpublic_target(browser):
    with pytest.raises(shops.WebError, match="keine erreichbare öffentliche Webadresse"):
        browser.read_page("http://127.0.0.1/")
