"""Service shops: quản lý sản phẩm, tồn kho và trang web bán hàng."""
import os
from contextlib import asynccontextmanager
from decimal import Decimal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import Integer, Numeric, String, select, text
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.db import Base, engine, get_session, lock_db

# Đổi dòng này ở các bài lab để thấy phiên bản mới được deploy.
SHOP_NAME = "Cửa hàng quà lưu niệm DevOps"


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 0))
    stock: Mapped[int] = mapped_column(Integer, default=0)


SAMPLE_PRODUCTS = [
    ("Áo thun DevOps", 150000, 20),
    ("Cốc in logo Kubernetes", 90000, 15),
    ("Sticker GitHub Actions", 20000, 100),
    ("Sổ tay Argo CD", 60000, 5),
]


def init_db() -> None:
    """Tạo bảng và thêm sản phẩm mẫu nếu bảng còn trống."""
    with engine.begin() as conn:
        lock_db(conn)
        Base.metadata.create_all(conn)
        with Session(bind=conn) as session:
            if session.scalar(select(Product.id).limit(1)) is None:
                session.add_all(
                    Product(name=n, price=Decimal(p), stock=s) for n, p, s in SAMPLE_PRODUCTS
                )
                session.flush()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="shops", lifespan=lifespan)

# Hình sản phẩm (SVG tự vẽ) nằm trong app/static/products/
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")


def app_version() -> str:
    # Helm truyền tag của image vào biến môi trường APP_VERSION.
    return os.getenv("APP_VERSION", "dev")


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    price: Decimal = Field(gt=0)
    stock: int = Field(ge=0)


class ProductOut(ProductIn):
    id: int


class ReserveIn(BaseModel):
    quantity: int = Field(gt=0)


class ReserveOut(BaseModel):
    product_id: int
    name: str
    unit_price: Decimal
    quantity: int
    stock_left: int


def to_out(p: Product) -> ProductOut:
    return ProductOut(id=p.id, name=p.name, price=p.price, stock=p.stock)


@app.get("/healthz")
def healthz(session: Session = Depends(get_session)) -> dict:
    # Kiểm tra cả kết nối database: mất database thì pod không còn "ready".
    session.execute(text("SELECT 1"))
    return {"status": "ok", "service": "shops", "version": app_version()}


@app.get("/api/products", response_model=list[ProductOut])
def list_products(session: Session = Depends(get_session)):
    return [to_out(p) for p in session.scalars(select(Product).order_by(Product.id))]


@app.get("/api/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int, session: Session = Depends(get_session)):
    product = session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
    return to_out(product)


@app.post("/api/products", response_model=ProductOut, status_code=201)
def create_product(data: ProductIn, session: Session = Depends(get_session)):
    product = Product(**data.model_dump())
    session.add(product)
    session.commit()
    return to_out(product)


@app.post("/api/products/{product_id}/reserve", response_model=ReserveOut)
def reserve(product_id: int, data: ReserveIn, session: Session = Depends(get_session)):
    """Service orders gọi API này để trừ tồn kho khi có đơn hàng."""
    product = session.get(Product, product_id, with_for_update=True)
    if product is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
    if product.stock < data.quantity:
        raise HTTPException(status_code=409, detail="Không đủ hàng trong kho")
    product.stock -= data.quantity
    session.commit()
    return ReserveOut(
        product_id=product.id,
        name=product.name,
        unit_price=product.price,
        quantity=data.quantity,
        stock_left=product.stock,
    )


@app.get("/", response_class=HTMLResponse)
def storefront() -> str:
    # Địa chỉ service orders mà trình duyệt gọi tới.
    # Trên Kubernetes để trống: Ingress chuyển /api/orders sang service orders.
    orders_url = os.getenv("ORDERS_PUBLIC_URL", "")
    html = STOREFRONT_HTML.replace("__SHOP_NAME__", SHOP_NAME)
    html = html.replace("__VERSION__", app_version())
    return html.replace("__ORDERS_URL__", orders_url)


STOREFRONT_HTML = """<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__SHOP_NAME__</title>
<style>
  /* Giao diện kiểu cửa hàng tiện lợi: đỏ - cam - trắng, thẻ sản phẩm bo tròn */
  :root { --red: #d71920; --red-dark: #a8121a; --orange: #f7941d; --bg: #f4f4f4; --text: #222; --muted: #6b6b6b; }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); }
  a { color: inherit; }
  .wrap { max-width: 1100px; margin: 0 auto; padding: 0 1rem; }

  .topbar { background: var(--red-dark); color: #fff; font-size: .8rem; }
  .topbar .wrap { display: flex; justify-content: space-between; padding: .35rem 1rem; gap: 1rem; flex-wrap: wrap; }

  header.main { background: var(--red); color: #fff; box-shadow: 0 2px 6px rgba(0,0,0,.15); }
  header.main .wrap { display: flex; align-items: center; gap: 1rem; padding: .8rem 1rem; flex-wrap: wrap; }
  .brand { display: flex; align-items: center; gap: .6rem; font-weight: 800; font-size: 1.3rem; letter-spacing: .3px; }
  .badge { width: 42px; height: 42px; border-radius: 50%; background: #fff; color: var(--red);
           display: grid; place-items: center; font-weight: 900; border: 3px solid var(--orange); }
  .search { flex: 1; min-width: 200px; }
  .search input { width: 100%; padding: .6rem 1rem; border: 0; border-radius: 999px; font-size: .95rem; }
  .customer { display: flex; align-items: center; gap: .4rem; font-size: .85rem; }
  .customer input { padding: .45rem .7rem; border: 0; border-radius: 6px; width: 150px; }

  nav.cats { background: #fff; border-bottom: 3px solid var(--orange); }
  nav.cats .wrap { display: flex; gap: .5rem; padding: .6rem 1rem; overflow-x: auto; }
  nav.cats button { border: 1px solid #ddd; background: #fff; border-radius: 999px; padding: .35rem .9rem;
                    font-size: .85rem; cursor: pointer; white-space: nowrap; }
  nav.cats button.active { background: var(--red); color: #fff; border-color: var(--red); }

  .hero { margin: 1.2rem 0; border-radius: 14px; color: #fff; padding: 1.6rem 1.8rem;
          background: linear-gradient(110deg, var(--red) 0%, var(--red) 55%, var(--orange) 100%);
          display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap; }
  .hero h2 { margin: 0 0 .3rem; font-size: 1.6rem; }
  .hero p { margin: 0; opacity: .95; }
  .hero .tag { background: #fff; color: var(--red); font-weight: 800; border-radius: 10px; padding: .6rem 1rem; font-size: 1.1rem; }

  h3.section { display: flex; align-items: center; gap: .5rem; margin: 1.5rem 0 .8rem; font-size: 1.15rem; }
  h3.section::before { content: ""; width: 6px; height: 1.2em; background: var(--red); border-radius: 3px; }

  #msg { min-height: 1.4rem; margin: .5rem 0; font-weight: 600; }
  #msg.ok { color: #1a7f37; } #msg.err { color: var(--red); }

  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 1rem; }
  .card { background: #fff; border-radius: 12px; overflow: hidden; box-shadow: 0 1px 4px rgba(0,0,0,.08);
          display: flex; flex-direction: column; transition: transform .15s, box-shadow .15s; }
  .card:hover { transform: translateY(-2px); box-shadow: 0 6px 16px rgba(0,0,0,.12); }
  .thumb img { width: 100%; height: 100%; object-fit: contain; display: block; }
  .thumb.pic { background: #fff4e6; }
  .thumb { height: 150px; display: grid; place-items: center; font-size: 2.6rem; font-weight: 900; color: #fff; }
  .body { padding: .8rem .9rem 1rem; display: flex; flex-direction: column; gap: .3rem; flex: 1; }
  .name { font-weight: 600; min-height: 2.6em; }
  .price { color: var(--red); font-weight: 800; font-size: 1.15rem; }
  .stock { font-size: .8rem; color: var(--muted); }
  .stock.low { color: var(--orange); font-weight: 700; }
  .buy { margin-top: auto; border: 0; border-radius: 999px; background: var(--red); color: #fff; font-weight: 700;
         padding: .55rem; cursor: pointer; }
  .buy:hover { background: var(--red-dark); }
  .buy:disabled { background: #bbb; cursor: not-allowed; }

  .panel { background: #fff; border-radius: 12px; box-shadow: 0 1px 4px rgba(0,0,0,.08); overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; }
  th { background: #fafafa; text-align: left; font-size: .8rem; text-transform: uppercase; color: var(--muted); }
  td, th { padding: .6rem .8rem; border-bottom: 1px solid #eee; }
  td.money { color: var(--red); font-weight: 700; white-space: nowrap; }

  footer { margin-top: 2rem; background: #2b2b2b; color: #ccc; font-size: .85rem; }
  footer .wrap { display: flex; justify-content: space-between; padding: 1rem; flex-wrap: wrap; gap: .5rem; }
  footer b { color: #fff; }
</style>
</head>
<body>
<div class="topbar"><div class="wrap">
  <span>Mở cửa 24/7 · Giao nhanh trong 30 phút</span>
  <span>Hotline: 1900 0000 (số minh họa)</span>
</div></div>

<header class="main"><div class="wrap">
  <div class="brand"><span class="badge" id="badge">CH</span><h1 style="font-size:inherit;margin:0">__SHOP_NAME__</h1></div>
  <div class="search"><input id="search" placeholder="Tìm sản phẩm..." oninput="render()"></div>
  <label class="customer">Khách: <input id="customer" value="Nguyễn Văn A"></label>
</div></header>

<nav class="cats"><div class="wrap" id="cats"></div></nav>

<main class="wrap">
  <section class="hero">
    <div>
      <h2>Ưu đãi hôm nay</h2>
      <p>Đặt hàng online, nhận tại cửa hàng gần nhất.</p>
    </div>
    <a class="tag" href="#products" style="text-decoration:none">Mua ngay</a>
  </section>

  <div id="msg"></div>

  <h3 class="section">Sản phẩm</h3>
  <div class="grid" id="products" style="scroll-margin-top:1rem"></div>

  <h3 class="section">Đơn hàng gần đây</h3>
  <div class="panel">
    <table><thead><tr><th>#</th><th>Khách</th><th>Sản phẩm</th><th>SL</th><th>Tổng</th></tr></thead>
    <tbody id="orders"></tbody></table>
  </div>
</main>

<footer><div class="wrap">
  <span>__SHOP_NAME__ · ứng dụng mẫu cho lab CI/CD</span>
  <span>shops: <b>__VERSION__</b> · orders: <b id="orders-version">?</b></span>
</div></footer>

<script>
const ORDERS = "__ORDERS_URL__";
// Hình của sản phẩm mẫu. Sản phẩm thêm mới chưa có hình sẽ hiện chữ cái đầu.
const IMAGES = {
  "Áo thun DevOps": "/static/products/ao-thun.svg",
  "Cốc in logo Kubernetes": "/static/products/coc.svg",
  "Sticker GitHub Actions": "/static/products/sticker.svg",
  "Sổ tay Argo CD": "/static/products/so-tay.svg",
};
const COLORS = ["#d71920", "#f7941d", "#e85d04", "#c1121f", "#ff7b00", "#9d0208"];
const vnd = n => Number(n).toLocaleString("vi-VN") + " đ";
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let products = [];
let filter = "all";

// Chữ cái đầu của tên cửa hàng làm huy hiệu
document.getElementById("badge").textContent =
  document.querySelector("h1").textContent.split(/\\s+/).map(w => w[0]).join("").slice(0, 2).toUpperCase();

function renderCats() {
  const cats = [["all", "Tất cả"], ["instock", "Còn hàng"], ["low", "Sắp hết"], ["cheap", "Dưới 100.000 đ"]];
  document.getElementById("cats").innerHTML = cats.map(([k, label]) =>
    `<button class="${k === filter ? "active" : ""}" onclick="filter='${k}';renderCats();render()">${label}</button>`).join("");
}

function render() {
  const q = document.getElementById("search").value.toLowerCase();
  const shown = products.filter(p =>
    p.name.toLowerCase().includes(q) &&
    (filter === "all" || (filter === "instock" && p.stock > 0) ||
     (filter === "low" && p.stock > 0 && p.stock <= 5) || (filter === "cheap" && Number(p.price) < 100000)));
  document.getElementById("products").innerHTML = shown.map(p => `
    <div class="card">
      ${IMAGES[p.name]
        ? `<div class="thumb pic"><img src="${IMAGES[p.name]}" alt="${esc(p.name)}" loading="lazy"></div>`
        : `<div class="thumb" style="background:${COLORS[p.id % COLORS.length]}">${esc(p.name[0])}</div>`}
      <div class="body">
        <div class="name">${esc(p.name)}</div>
        <div class="price">${vnd(p.price)}</div>
        <div class="stock ${p.stock > 0 && p.stock <= 5 ? "low" : ""}">
          ${p.stock > 0 ? (p.stock <= 5 ? "Sắp hết: còn " : "Còn ") + p.stock + " sản phẩm" : "Hết hàng"}</div>
        <button class="buy" onclick="buy(${p.id})" ${p.stock < 1 ? "disabled" : ""}>Mua 1</button>
      </div>
    </div>`).join("") || "<p>Không có sản phẩm phù hợp.</p>";
}

async function loadProducts() {
  products = await (await fetch("/api/products")).json();
  render();
}

async function loadOrders() {
  try {
    const h = await (await fetch(ORDERS + "/api/orders/healthz")).json();
    document.getElementById("orders-version").textContent = h.version;
    const items = await (await fetch(ORDERS + "/api/orders")).json();
    document.getElementById("orders").innerHTML = items.slice(0, 10).map(o => `
      <tr><td>${o.id}</td><td>${esc(o.customer_name)}</td><td>${esc(o.product_name)}</td>
      <td>${o.quantity}</td><td class="money">${vnd(o.total)}</td></tr>`).join("")
      || '<tr><td colspan="5">Chưa có đơn hàng nào</td></tr>';
  } catch (e) {
    document.getElementById("orders-version").textContent = "không kết nối";
    document.getElementById("orders").innerHTML = '<tr><td colspan="5">Không kết nối được service orders</td></tr>';
  }
}

async function buy(productId) {
  const msg = document.getElementById("msg");
  try {
    const res = await fetch(ORDERS + "/api/orders", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({product_id: productId, quantity: 1,
                            customer_name: document.getElementById("customer").value})
    });
    const data = await res.json();
    msg.className = res.ok ? "ok" : "err";
    msg.textContent = res.ok
      ? `Đặt hàng thành công: đơn #${data.id}, tổng ${vnd(data.total)}`
      : `Lỗi: ${typeof data.detail === "string" ? data.detail : "dữ liệu không hợp lệ"}`;
  } catch (e) {
    msg.className = "err";
    msg.textContent = "Không kết nối được service orders";
  }
  loadProducts(); loadOrders();
}

renderCats(); loadProducts(); loadOrders();
</script>
</body>
</html>"""
