# Сервис анализа экономической активности региона

Приложение для пространственного анализа экономической активности региона на основе данных OpenStreetMap: классификация объектов по ролям спроса и предложения, моделирование экономических связей по дорожному графу, расчёт метрик по районам и интерактивная визуализация на карте.

Доступны два способа работы с приложением:
- **Онлайн:** [dmitriynikitenko.github.io/economic-analysis-app](https://dmitriynikitenko.github.io/economic-analysis-app/) — готовая интерактивная карта на предрассчитанных данных, работает сразу в браузере без установки. Карта обновляется при каждом изменении в ветке `main`. 
- **Локальный запуск:** скачайте репозиторий, чтобы проанализировать другой регион, задать свой `test_bbox`, сменить модель расчёта (`huff` / `equilibrium`) или настроить параметры доменов — см. [Установка](#установка), [Конфигурация](#конфигурация) и [Запуск пайплайна](#запуск-пайплайна).


## Возможности

- Загрузка данных OpenStreetMap из локального `.pbf`-файла или через Overpass API.
- Классификация объектов по экономическим доменам (**Рынок денег**, **Рынок труда**, **Рынок товаров и услуг**) и ролям (`demand` / `supply`).
- Регион, домены, модель графа и её параметры задаются в `config/region.yaml` — переключение на другой регион не требует правки кода.
- Расчёт дорожных расстояний на реальном графе дорог.
- Две модели построения графа взаимодействий:
  - **Гравитационная модель (`huff`)** — веса пропорциональны ёмкости поставщика и обратно пропорциональны расстоянию в степени $\beta$.
  - **Оптимизационная модель (`equilibrium`)** (подробнее в [docs/models.md](docs/models.md)).
- Расчёт метрик по районам с маркировкой ненадёжных значений при малом числе объектов.
- Интерактивная карта с фильтрацией по доменам и слоям, просмотром связей объекта по клику и проверкой связи между парой объектов.
- Тепловая карта баланса спроса и предложения по каждому домену: красные зоны показывают преобладание предложения, фиолетовые — преобладание спроса, светлые — баланс, а насыщенность цвета — интенсивность активности (подробнее в [docs/models.md](docs/models.md)).
- Экспорт графа (узлов и рёбер) в табличные форматы CSV и Excel (`.xlsx`) для внешнего анализа.

## Интерфейс

**Панель управления графом** — переключение доменов, выбор слоёв:

![Настройки отображения графа](docs/images/top_UI.jpg)

**Интерактивная карта районов** — экономические субъекты по типам и ролям, легенда и цветовая шкала среднего числа связей на один узел:

![Карта районов](docs/images/mid_UI.jpg)

**Связи выбранного субъекта на карте** — отображение всех связей узла по клику с подсветкой в легенде:

![Связи выбранного субъекта на карте](docs/images/mid2_UI.jpg)

**Карточка выбранного субъекта** — ёмкости по доменам, общее количество связей, список самых сильных связей с весами и расстояниями, а также просмотр исходного GeoJSON:

![Карточка субъекта и его связи](docs/images/bottom_UI.jpg)

**Топ мест притяжения** — рейтинг наиболее популярных объектов для выбранного региона или района:

![Топ мест притяжения](docs/images/top_places.jpg)

**Тепловая карта** (доступна при выборе конкретного домена):
![Тепловая карта](docs/images/heatmap.jpg)

## Структура проекта

```text
economic-analysis-app/
├── backend/
│   ├── classification/   # Классификатор OSM-объектов и rules.yaml
│   ├── economy/          # Модели данных, схема SQL, подключение к DuckDB и работа с ней
│   ├── entity_builder/   # Построение субъектов и расчёт ёмкостей
│   ├── export_gjs/       # Валидация и экспорт данных для frontend
│   ├── export_tabular/   # Экспорт графа (узлов и рёбер) в CSV и XLSX
│   ├── graph/            # Дорожный граф (road_graph, distances) и модели связей (engine, equilibrium)
│   ├── ingest/           # Загрузка классифицированных данных и районов в DuckDB
│   ├── loader/           # Загрузчики OSM (PBF и Overpass API)
│   ├── metrics/          # Расчёт экономических метрик по районам
│   ├── config.py         # Загрузка конфигурации
│   └── pipeline.py       # Единая точка запуска 8-этапного пайплайна
├── config/
│   └── region.yaml       # Параметры региона, путей, доменов, графа и слоёв карты
├── docs/                 # Документация
├── frontend/             # Веб-приложение
│   └── public/data/      # Экспортируемые данные для карты
├── tests/
│   └── backend/          # Юнит-тесты бэкенда
├── requirements.txt
└── requirements-dev.txt
```
## Установка

Требования: **Git**, **Python** (проверено на `3.14`), **Node.js** (проверено на `26`).

### 1. Клонирование репозитория

```bash
git clone https://github.com/DmitriyNikitenko/economic-analysis-app
cd economic-analysis-app
```

### 2. Backend (Python)

Создайте виртуальное окружение, активируйте его и установите зависимости (если в Windows команда `python` не найдена, замените её на `py`):

```bat
:: Windows (cmd)
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements-dev.txt
```

```powershell
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

> Если PowerShell блокирует запуск скриптов (`PSSecurityException`), выполните один раз `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` или используйте `cmd`.

```bash
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

### 3. Frontend (Node.js)

```bash
cd frontend
npm install
cd ..
```

## Конфигурация

Все основные настройки задаются в `config/region.yaml`:

- `region` — идентификатор (`id`), название (`name`), строка поиска области в OSM (`place`), система координат (`crs`, по умолчанию `EPSG:4326`) и опциональный `test_bbox` (`[min_lon, min_lat, max_lon, max_lat]`).
- `paths` — пути к базе DuckDB (`data/region.duckdb`), промежуточным файлам, правилам классификации (`backend/classification/rules.yaml`) и директории экспорта (`frontend/public/data`).
- `low_data_threshold` — минимальное число узлов в районе, ниже которого метрика помечается ненадёжной (`low_data`, по умолчанию `5`).
- `graph` — модель расчёта связей (`equilibrium` или `huff`) и параметры оптимизационной модели (`max_price`, `transport_price`).
- `domains` — параметры доменов `money`, `labor`, `goods`: название (`label`), флаг активности (`enabled`), максимальный радиус связи (`radius_km`) и показатель затухания расстояния для модели Хаффа (`beta`).
- `show_all_domains_option` — включает режим одновременного отображения всех доменов на карте (по умолчанию `true`).
- `top_places_limit` — максимальное количество объектов в топе популярных мест для региона и каждого района (по умолчанию `15`).
- `heatmap` — параметры тепловой карты: шаг сетки (`cell_size_m`), максимальный размер сетки (`max_grid_dim`), коэффициент радиуса сглаживания (`sigma_ratio`) и порог отсечения слабых ячеек (`min_intensity`).
- `layers` — описание слоёв карты (`objects`, `roles`, `edges`, `heatmap`).

## Запуск пайплайна

Полный расчёт выполняется из корня репозитория (с активированным `.venv`) через `backend.pipeline` и состоит из 8 последовательных этапов:
1. Загрузка исходных OSM-объектов и границ районов.
2. Классификация объектов по правилам `rules.yaml`.
3. Запись объектов, классификаций и районов в DuckDB.
4. Формирование субъектов и их ёмкостей.
5. Загрузка и сохранение дорожного графа (`data/processed/road_drive.graphml`).
6. Построение экономического графа (`huff` или `equilibrium`).
7. Расчёт метрик по районам и доменам.
8. Экспорт данных в `frontend/public/data/`.

### Вариант 1: из локального PBF-файла (по умолчанию)

Более быстрый способ загрузки данных. Необходимо самостоятельно скачать выгрузки данных по требуемой области, можно брать отсюда:
- https://download.openstreetmap.fr/extracts/russia/central_federal_district/
- https://www.osmlab.ru/

Создайте папку `data/pbf/` (если её нет), поместите туда `.pbf`-файл региона и запустите:

```bash
python -m backend.pipeline
```

Также можно сохранять промежуточные данные (json загруженных и классифицированных объектов):

```bash
python -m backend.pipeline --save
```

### Вариант 2: через Overpass API

```bash
python -m backend.pipeline --source overpass
```

### Экспорт графа в CSV и Excel

Конвертация уже выгруженных `frontend/public/data/edges.json` и `subjects.geojson` в `edges.csv`, `subjects.csv` и `graph.xlsx` (папка `data/exports/`):

```bash
python -m backend.export_tabular.tabular
```

## Запуск фронтенда

```bash
cd frontend
npm run dev      # запуск dev-сервера
```
## Тестирование

Запуск всех тестов бэкенда из корня репозитория:

```bash
python -m pytest
```

Тесты с реальной базой DuckDB помечены `integration`. Для них нужно расширение
DuckDB `spatial`; если его нельзя установить, задайте
`PYTEST_ALLOW_DUCKDB_SKIP=1`, чтобы явно пропустить такие тесты.

```bash
python -m pytest -m "not integration"   # только быстрые юнит-тесты
python -m pytest -m integration         # только тесты с DuckDB
```

Медленный e2e-тест загрузчика на реальном PBF-фикстуре по умолчанию
пропускается. Его запуск требует явного флага `--run-e2e`:

```bash
python -m pytest --run-e2e -m e2e
```

Запуск тестов конкретного модуля (например, графа):

```bash
python -m pytest tests/backend/test_graph.py
```

Покрытие считается через `pytest-cov` (зависимость в `requirements-dev.txt`):

```bash
python -m pytest --cov=backend --cov-branch \
  --cov-report=term-missing \
  --cov-report=html:htmlcov
```

HTML-отчёт открывается из `htmlcov/index.html`.
## Деплой на GitHub Pages

GitHub Pages хостит только статические файлы, поэтому бэкенд не работает на Pages как сервер. Workflow `.github/workflows/deploy-pages.yml` при push в `main`:

1. собирает backend-образ и запускает пайплайн во временном контейнере;
2. генерирует свежие данные в `frontend/public/data/`;
3. собирает frontend с правильным `base` для project Pages (`/<repo>/`);
4. публикует `frontend/dist` на GitHub Pages.

Перед первым запуском включите Pages: **Settings → Pages → Build and deployment → Source: GitHub Actions**.

Проверить сборку под project Pages локально:

```bash
cd frontend
VITE_BASE=/economic-analysis-app/ npm run build
```

Для пользовательского/организационного сайта (`<user>.github.io`) `base` равен `/`.

## Документация

- [docs/models.md](docs/models.md) — математические модели графа связей (`huff`, `equilibrium`) и расчёта тепловой карты.
- [docs/schema.md](docs/schema.md) — схема таблиц DuckDB и структура экспортируемых файлов (`subjects.geojson`, `districts.geojson`, `edges.json`, `metrics.json`, `heatmap.json`, `layers.config.json`).