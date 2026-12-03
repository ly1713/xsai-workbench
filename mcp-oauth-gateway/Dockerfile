FROM python:3.12-slim

# 不写 .pyc、不缓冲输出（容器里要能立即看到日志）。
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 先装依赖再拷代码：改代码不会让依赖层失效。
COPY pyproject.toml README.md ./
RUN pip install --no-cache-dir \
        "fastapi>=0.115" \
        "uvicorn>=0.30" \
        "httpx>=0.27" \
        "pydantic>=2.7" \
        "pydantic-settings>=2.3" \
        "sqlalchemy>=2.0" \
        "python-multipart>=0.0.9"

COPY app ./app

# 以非 root 运行。data/ 需要可写（SQLite），所以先建好并赋权。
RUN useradd -m -u 10001 gateway \
    && mkdir -p /app/data \
    && chown -R gateway:gateway /app
USER gateway

EXPOSE 9300

# 健康检查用 /healthz：它不依赖上游可用，只证明网关自身活着。
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:9300/healthz',timeout=3).status==200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "9300"]
