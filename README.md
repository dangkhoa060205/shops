# shops

Service quản lý sản phẩm, tồn kho và trang web bán hàng của Online Shop (FastAPI, PostgreSQL).

- Image: `ghcr.io/<GITHUB_USER>/shops`
- Cấu hình deploy: repo `online-shop-gitops`, thư mục `environments/dev/shops/`

```bash
docker compose up --build        # http://localhost:8000
pytest -v                        # sau khi pip install -r requirements-dev.txt
```
