# IAOMP 后端生产镜像：Python 3.13 + uv 锁定依赖
# 构建：docker build -t iao-api:1.0.0 backend
FROM ghcr.io/astral-sh/uv:0.8 AS uv

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# uv 从官方镜像复制，避免构建期再从包索引安装构建工具
COPY --from=uv /uv /uvx /bin/

WORKDIR /app

# 先安装依赖层，代码变更不重复下载依赖
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./

ENV PATH="/app/.venv/bin:${PATH}"

EXPOSE 8000

# 容器内自检存活探针，失败由编排层重启
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
