FROM python:3.12-slim

LABEL org.opencontainers.image.title="Lemon Agent"
LABEL org.opencontainers.image.description="Self-learning AI agent with persistent memory and skills"

# System deps for lxml / BeautifulSoup
RUN apt-get update && apt-get install -y --no-install-recommends \
    libxml2 libxslt1.1 curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml ./
COPY lemon/ ./lemon/

RUN pip install --no-cache-dir -e .

# Lemon data lives here — mount as volume for persistence
ENV LEMON_HOME=/data
VOLUME ["/data"]

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD lemon doctor || exit 1

ENTRYPOINT ["lemon"]
CMD ["daemon"]
