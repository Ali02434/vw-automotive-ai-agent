from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

from agent.shops import _is_product_page, find_products


def test_finds_three_internal_products():
    root = "https://shop.example/"
    pages = {
        root: '<h1>Shop</h1><span class="price">ab 200 €</span>'
              '<a href="/vw/golf-7/sportfahrwerk">1</a><a href="/products/federn-2">2</a>'
              '<a href="/weiter">Weiter</a><a href="https://outside.example/produkt/auspuff">Extern</a>',
        root + "weiter": '<a href="/produkt/auspuff-3">3</a>'
                         '<a href="/vw/golf-7/sportfahrwerk">Duplikat</a>',
        root + "vw/golf-7/sportfahrwerk": '<h1>VW Gewindefahrwerk</h1><nav>Menü</nav>'
              '<p>Preis 500 €</p><script type="application/ld+json">'
              '{"@graph":[{"mainEntity":{"@type":["Thing","Product"]}}]}</script>',
        root + "products/federn-2": '<h1>VW Tieferlegungsfedern</h1>'
              '<script>hidden</script><p>Preis 200 €</p>'
              '<button>In den Warenkorb</button>',
        root + "produkt/auspuff-3": '<h1>VW Sportauspuff</h1><p>Preis 700 €</p>'
              '<script type="application/ld+json">{"@type":"Product"}</script>',
    }

    def get(url, timeout):
        response = Mock(text=pages[url])
        response.raise_for_status.return_value = None
        return response

    with patch("agent.shops.requests.get", side_effect=get) as request:
        products = find_products(root)

    assert len(products) == 3
    assert len({p["url"] for p in products}) == 3
    assert all("Preis" in p["text"] for p in products)
    assert all("Menü" not in p["text"] and "hidden" not in p["text"] for p in products)
    assert all(call.args[0] in pages for call in request.call_args_list)


def test_malformed_json_and_category_are_not_products():
    malformed = BeautifulSoup('<h1>VW Fahrwerk</h1><script type="application/ld+json">{broken</script>',
                              "html.parser")
    category = BeautifulSoup('<h1>Fahrwerke</h1><div class="price">ab 200 €</div>'
                             '<a href="/products/fahrwerk">Ansehen</a>', "html.parser")
    malformed_with_fallback = BeautifulSoup(str(malformed) + '<p>249 €</p>'
                                            '<button>Add to cart</button>', "html.parser")
    assert not _is_product_page(malformed)
    assert not _is_product_page(category)
    assert _is_product_page(malformed_with_fallback)


def test_skips_menu_and_other_vehicles():
    # Kategorieseite wie bei abtrading: Menü zuerst, Produktlinks ohne Modell in der Adresse
    root = "https://shop.example/golf-8-gti-tuning/"
    product = '<h1>{}</h1><p>Preis 100 €</p><script type="application/ld+json">{{"@type":"Product"}}</script>'
    pages = {
        root: '<nav><a href="/bremsentuning/">Bremsentuning</a></nav>'
              '<a href="/goto/m1">Maxton Heckdiffusor passend für Golf 8 GTI</a>'
              '<a href="/goto/m2">KW V1 Gewindefahrwerk passend für VW Golf VIII GTI</a>',
        "https://shop.example/bremsentuning/": '<a href="/goto/p1">Bremse</a>',
        "https://shop.example/goto/p1": product.format("Bremsen-Montagesatz für Porsche 911"),
        "https://shop.example/goto/m1": product.format("Maxton Heckdiffusor passend für Golf 8 GTI"),
        "https://shop.example/goto/m2": product.format("KW V1 Gewindefahrwerk passend für VW Golf VIII GTI"),
    }

    def get(url, timeout):
        response = Mock(text=pages[url])
        response.raise_for_status.return_value = None
        return response

    with patch("agent.shops.requests.get", side_effect=get) as request:
        products = find_products(root, limit=3, vehicle_keywords=["golf 8", "golf viii"])

    urls = [p["url"] for p in products]
    assert urls == ["https://shop.example/goto/m1", "https://shop.example/goto/m2"]
    # das Menü (Bremsentuning) wurde gar nicht besucht
    assert "https://shop.example/bremsentuning/" not in [c.args[0] for c in request.call_args_list]


def test_product_for_other_vehicle_is_ignored():
    root = "https://shop.example/produkt/bremse/"
    page = ('<h1>Bremsen-Montagesatz für Porsche 911</h1><p>Preis 14 €</p>'
            '<script type="application/ld+json">{"@type":"Product"}</script>')

    def get(url, timeout):
        response = Mock(text=page)
        response.raise_for_status.return_value = None
        return response

    with patch("agent.shops.requests.get", side_effect=get):
        assert find_products(root, vehicle_keywords=["golf 8"]) == []


def test_category_page_that_looks_like_product_page():
    # wie bei csr-automotive: Kategorieseite mit Preisen und Warenkorb-Buttons in der Liste
    root = "https://shop.example/vw/golf/golf-8/"
    pages = {
        root: '<h1>Tuningteile passend für VW Golf 8</h1><span class="price">159 €</span>'
              '<button>In den Warenkorb</button>'
              '<a href="/detail/abc">CSR Frontlippe Frontspoiler für VW Golf 8</a>',
        "https://shop.example/detail/abc": '<h1>CSR Frontlippe Frontspoiler für VW Golf 8</h1>'
              '<p>Preis 159 €</p><script type="application/ld+json">{"@type":"Product"}</script>',
    }

    def get(url, timeout):
        response = Mock(text=pages[url])
        response.raise_for_status.return_value = None
        return response

    with patch("agent.shops.requests.get", side_effect=get):
        products = find_products(root, vehicle_keywords=["golf 8"])

    assert [p["url"] for p in products] == ["https://shop.example/detail/abc"]


def test_unfitting_product_page_is_not_followed():
    # Eine unpassende Produktseite (z. B. Duftbaum) darf den Agenten nicht wegführen
    root = "https://shop.example/golf-8/"
    product = '<h1>{}</h1><p>Preis 10 €</p><script type="application/ld+json">{{"@type":"Product"}}</script>{}'
    pages = {
        root: '<a href="/p/duft">Duftbaum Golf 8</a><a href="/p/spoiler">Spoiler Golf 8</a>',
        "https://shop.example/p/duft": product.format("Duftbaum für Golf 8", '<a href="/andere/">Mehr</a>'),
        "https://shop.example/andere/": '<a href="/p/x">X</a>',
        "https://shop.example/p/spoiler": product.format("Heckspoiler für Golf 8", ""),
    }

    def get(url, timeout):
        response = Mock(text=pages[url])
        response.raise_for_status.return_value = None
        return response

    with patch("agent.shops.requests.get", side_effect=get) as request:
        products = find_products(root, vehicle_keywords=["golf 8"])

    assert [p["url"] for p in products] == ["https://shop.example/p/spoiler"]
    assert "https://shop.example/andere/" not in [c.args[0] for c in request.call_args_list]
