# Image nhỏ gọn chạy Python 3.12
FROM python:3.12-slim

# Không tạo file .pyc, log in ra ngay
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Cập nhật bản vá bảo mật của hệ điều hành trong image gốc
# (giúp image qua được bước quét Trivy ở Lab 5)
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Cài thư viện trước để tận dụng cache của Docker
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy mã nguồn
COPY app ./app

# Chạy bằng user thường, không dùng root
RUN useradd --create-home --uid 10001 appuser
USER 10001

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
