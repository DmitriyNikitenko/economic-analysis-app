FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# osmium-tool is used only to cut the PBF fixture down to the config bbox
# before OSMnx builds the road graph locally (no Overpass API in CI).
RUN apt-get update \
    && apt-get install -y --no-install-recommends osmium-tool \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt \
    && python -c "import duckdb; duckdb.connect(':memory:').execute('INSTALL spatial')"

COPY pytest.ini ./
COPY .coveragerc ./
COPY backend ./backend
COPY tests ./tests
COPY config ./config
COPY tests/backend/fixtures/yaroslavl_oblast-latest.osm.pbf ./fixture.pbf

RUN mkdir -p data/processed data/raw frontend/public/data

CMD ["python", "-m", "pytest", "-q", "tests/backend"]
