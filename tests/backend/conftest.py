# общие фикстуры: чистая бд в памяти и репозиторий поверх неё
import os

import duckdb
import pytest

from backend.economy.db import connect, init_schema
from backend.economy.repository import Repository


def pytest_addoption(parser):
    parser.addoption(
        "--run-e2e",
        action="store_true",
        default=False,
        help="Запустить медленные e2e-тесты на PBF-фикстуре.",
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("--run-e2e"):
        return
    skip = pytest.mark.skip(reason="e2e-тест пропущен: запустите с --run-e2e")
    for item in items:
        if "e2e" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def con():
    try:
        con = connect(":memory:")
    except duckdb.Error as e:
        # Молчаливый skip скрывал десятки интеграционных тестов. По умолчанию
        # падаем с понятным сообщением, а skip доступен только явным флагом.
        if os.getenv("PYTEST_ALLOW_DUCKDB_SKIP") == "1":
            pytest.skip(f"расширение spatial недоступно: {e}")
        pytest.fail(
            "Для интеграционных тестов нужно расширение DuckDB spatial. "
            "Установите его: python -c \"import duckdb; "
            "duckdb.connect(':memory:').execute('INSTALL spatial')\". "
            "Пропустить тесты можно с PYTEST_ALLOW_DUCKDB_SKIP=1. "
            f"Исходная ошибка: {e}"
        )
    init_schema(con)
    yield con
    con.close()

@pytest.fixture
def repo(con):
    return Repository(con)