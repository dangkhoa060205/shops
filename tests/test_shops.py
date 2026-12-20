from app.main import SHOP_NAME


def test_healthz(client):
    data = client.get("/healthz").json()
    assert data["status"] == "ok"
    assert data["service"] == "shops"


def test_storefront_shows_shop_name(client):
    response = client.get("/")
    assert response.status_code == 200
    assert SHOP_NAME in response.text


def test_sample_products_seeded(client):
    products = client.get("/api/products").json()
    assert len(products) == 4
    assert products[0]["name"] == "Áo thun DevOps"


def test_create_and_get_product(client):
    created = client.post("/api/products", json={"name": "Mũ", "price": 50000, "stock": 3})
    assert created.status_code == 201
    product_id = created.json()["id"]
    assert client.get(f"/api/products/{product_id}").json()["name"] == "Mũ"


def test_create_product_rejects_negative_price(client):
    response = client.post("/api/products", json={"name": "Lỗi", "price": -1, "stock": 1})
    assert response.status_code == 422


def test_get_missing_product(client):
    assert client.get("/api/products/999").status_code == 404


def test_reserve_decreases_stock(client):
    response = client.post("/api/products/1/reserve", json={"quantity": 2})
    assert response.status_code == 200
    body = response.json()
    assert body["stock_left"] == 18
    assert float(body["unit_price"]) == 150000
    assert client.get("/api/products/1").json()["stock"] == 18


def test_reserve_out_of_stock(client):
    response = client.post("/api/products/4/reserve", json={"quantity": 6})
    assert response.status_code == 409


def test_product_images_served(client):
    response = client.get("/static/products/ao-thun.svg")
    assert response.status_code == 200
    assert "svg" in response.headers["content-type"]
