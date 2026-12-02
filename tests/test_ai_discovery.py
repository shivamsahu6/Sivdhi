def test_llms_txt_includes_live_catalogue_and_database_backed_service_areas(monkeypatch):
    import app as app_module

    class FakeDatabase:
        closed = False

        def close(self):
            self.closed = True

    fake_db = FakeDatabase()

    def fake_catalogue(db, mode="normal"):
        assert db is fake_db
        if mode == "normal":
            return [{
                "id": 1,
                "display_name": "Cleaning",
                "subcategories": [{
                    "display_name": "Full Room Dusting",
                    "display_price": 149,
                    "description": "Dry dusting of a complete room.",
                }],
            }]
        if mode == "full-day":
            return [{
                "id": 2,
                "display_name": "Electrical",
                "subcategories": [{
                    "display_name": "Double Battery Inverter Installation",
                    "display_full_day_price": 500,
                }],
            }]
        raise AssertionError("Unexpected catalogue mode")

    areas = [{
        "slug": "bareilly-uttar-pradesh",
        "city": "Bareilly",
        "state": "Uttar Pradesh",
        "categories": [
            {"display_name": "Cleaning", "slug": "cleaning-1"},
            {"display_name": "Electrical", "slug": "electrical-2"},
        ],
    }]

    monkeypatch.setattr(app_module, "get_db", lambda: fake_db)
    monkeypatch.setattr(app_module, "list_customer_catalogue", fake_catalogue)
    monkeypatch.setattr(app_module, "customer_service_areas", lambda db: areas)

    with app_module.app.test_client() as client:
        response = client.get("/llms.txt")

    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert response.mimetype == "text/plain"
    assert "Full Room Dusting" in body
    assert "₹149.00" in body
    assert "https://sivdhi.duckdns.org/customer/category/1" in body
    assert "Double Battery Inverter Installation" in body
    assert "₹500.00" in body
    assert "https://sivdhi.duckdns.org/customer/category/2?mode=full-day" in body
    assert "Bareilly, Uttar Pradesh" in body
    assert "bareilly-uttar-pradesh" in body
    assert "https://sivdhi.duckdns.org/customer/service-areas/bareilly-uttar-pradesh/cleaning-1" in body
    assert "does not guarantee" in body
    assert fake_db.closed is True


def test_llms_txt_remains_available_when_catalogue_database_is_unavailable(monkeypatch):
    import app as app_module

    def unavailable_database():
        raise RuntimeError("Database temporarily unavailable")

    monkeypatch.setattr(app_module, "get_db", unavailable_database)

    with app_module.app.test_client() as client:
        response = client.get("/llms.txt")

    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert response.mimetype == "text/plain"
    assert "# Sivdhi" in body
    assert "Live service names, prices and city coverage could not be loaded" in body
