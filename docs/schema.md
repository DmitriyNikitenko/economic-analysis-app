# Контракт данных

Документ фиксирует структуру таблиц DuckDB и формат файлов в `frontend/public/data/`, через которые бэкенд взаимодействует с фронтендом.

## 1. Общие правила

- Система координат: `WGS84` (`EPSG:4326`), порядок координат `[долгота, широта]`.
- Кодировка файлов: `UTF-8`, десятичный разделитель — точка.
- Домены: `money`, `labor`, `goods`. Роли: `demand`, `supply`.
- Населённые пункты (`settlement`) отображаются на карте для ориентации, но не участвуют в графе связей.



## 2. Таблицы DuckDB

Определения таблиц хранятся в `backend/economy/schema.sql`.

### `osm_objects`

Исходные объекты OpenStreetMap, загруженные на этапе `loader`/`ingest`.

| Поле | Тип | Описание |
|---|---|---|
| `osm_type` | `VARCHAR` | тип объекта OSM (`node`, `way` или `relation`) |
| `osm_id` | `BIGINT` | идентификатор объекта в OSM |
| `tags` | `JSON` | исходные теги OSM |
| `geom` | `GEOMETRY` | геометрия объекта |
| `region` | `VARCHAR` | идентификатор региона |
| `loaded_at` | `TIMESTAMP` | время загрузки (по умолчанию `current_timestamp`) |

Первичный ключ: `(osm_type, osm_id)`.

### `osm_classification`

Результат классификации по `rules.yaml`.

| Поле | Тип | Описание                                                     |
|---|---|--------------------------------------------------------------|
| `osm_type` | `VARCHAR` | тип исходного объекта OSM (`osm_objects.osm_type`)           |
| `osm_id` | `BIGINT` | идентификатор исходного объекта OSM (`osm_objects.osm_id`)   |
| `domain` | `VARCHAR` | домен (`money`, `labor` или `goods`)                         |
| `role` | `VARCHAR` | роль (`supply` или `demand`)                                 |
| `kind` | `VARCHAR` | тип объекта (подробнее в `backend/classification/rules.yaml` ) |
| `group_key` | `VARCHAR` | группа объекта                                    |
| `rule` | `VARCHAR`, NULL | имя сработавшего правила из `rules.yaml`                     |
| `classified_at` | `TIMESTAMP` | время классификации (по умолчанию `current_timestamp`)       |

Первичный ключ: `(osm_type, osm_id, domain)`.


### `subjects`
Узлы графа. Если узел участвует в нескольких доменах, запись в `subjects` одна, а роли и ёмкости хранятся в `capacities`.

| Поле | Тип | Описание                                                                 |
|---|---|--------------------------------------------------------------------------|
| `id` | `VARCHAR`, PK | идентификатор узла                                   |
| `name` | `VARCHAR`, NULL | название                                                                 |
| `kind` | `VARCHAR` | тип объекта <br/>(`residence`, `bank`, `employer`, `shop`, `settlement` и др.) |
| `group_key` | `VARCHAR` | укрупнённая группа (в `subjects.geojson` экспортируется как `group`)     |
| `lon` | `DOUBLE` | долгота                                                                  |
| `lat` | `DOUBLE` | широта                                                                   |
| `address` | `VARCHAR`, NULL | адрес (если есть в OSM)                                                  |
| `district_id` | `VARCHAR`, NULL | идентификатор района (`districts.id`)                                    |
| `osm_type` | `VARCHAR`, NULL | тип исходного объекта в OSM (`node`/`way`/`relation`)                    |
| `osm_id` | `BIGINT`, NULL | идентификатор исходного объекта в OSM                                    |

### `capacities`

| Поле | Тип | Описание |
|---|---|---|
| `subject_id` | `VARCHAR` | идентификатор субъекта (`subjects.id`) |
| `domain` | `VARCHAR` | `money`, `labor` или `goods` |
| `role` | `VARCHAR` | `demand` или `supply` |
| `capacity` | `DOUBLE` | ёмкость субъекта в домене (`> 0`) |

Первичный ключ: `(subject_id, domain)`.

### `edges`

Ребро всегда направлено от стороны спроса (`from_id`) к стороне предложения (`to_id`) внутри одного домена.

| Поле | Тип | Описание                                                                  |
|---|---|---------------------------------------------------------------------------|
| `id` | `VARCHAR`, PK | идентификатор ребра                                                       |
| `domain` | `VARCHAR` | `money`, `labor` или `goods`                                              |
| `from_id` | `VARCHAR` | узел со стороны спроса (`subjects.id`)                                    |
| `to_id` | `VARCHAR` | узел со стороны предложения (`subjects.id`)                               |
| `distance_km` | `DOUBLE` | дорожное расстояние между субъектами, км                                  |
| `weight` | `DOUBLE` | доля спроса узла `from_id`, приходящаяся на `to_id`, в диапазоне `(0, 1]` |

### `districts`

| Поле | Тип | Описание |
|---|---|---|
| `id` | `VARCHAR`, PK | идентификатор района |
| `name` | `VARCHAR` | название района |
| `geom` | `GEOMETRY`, NULL | полигон границы района |

### `metrics`

Одна строка на каждую пару `(район, домен)` плюс сводные строки по региону.

| Поле | Тип | Описание |
|---|---|---|
| `scope` | `VARCHAR` | `district` или `region` |
| `district_id` | `VARCHAR`, NULL | идентификатор района (`NULL` для `region`) |
| `domain` | `VARCHAR` | код домена или `all` |
| `node_count` | `INTEGER` | число узлов |
| `edge_count` | `INTEGER` | число рёбер |
| `avg_degree` | `DOUBLE` | средняя степень вершины |
| `low_data` | `BOOLEAN` | `true`, если `node_count < low_data_threshold` |





## 3. Экспортируемые файлы (`frontend/public/data/`)

### `subjects.geojson`

`FeatureCollection` из точек. Поле `domains` содержит только активные домены, в которых участвует субъект.

```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "geometry": { "type": "Point", "coordinates": [30.3141, 59.9386] },
      "properties": {
        "id": "s_w102387148",
        "name": "Работодатель 7",
        "kind": "employer",
        "group": "work",
        "district_id": "d_02",
        "address": null,
        "domains": {
          "labor": { "role": "demand", "capacity": 84.0 }
        }
      }
    }
  ]
}
```

### `edges.json`

Компактный индекс исходящих связей без дублирования координат (линии строятся на клиенте по `id` из `subjects.geojson`). Формат элемента массива: `[to_id, weight, distance_km]` (`weight` округлён до 6 знаков, `distance_km` — до 3).

```json
{
  "labor": {
    "s_w102387148": [
      ["s_n2432502756", 0.65, 1.42]
    ]
  }
}
```

### `districts.geojson`

`FeatureCollection` из полигонов с `properties: { "id", "name" }`.

```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "geometry": {
        "type": "Polygon",
        "coordinates": [
          [
            [30.25, 59.90],
            [30.35, 59.90],
            [30.35, 59.96],
            [30.25, 59.96],
            [30.25, 59.90]
          ]
        ]
      },
      "properties": {
        "id": "d_01",
        "name": "Западный"
      }
    }
  ]
}
```



### `metrics.json`

```json
{
  "generated_at": "2026-10-22T16:00:00+03:00",
  "region": {
    "all": {
      "node_count": 120,
      "edge_count": 310,
      "avg_degree": 5.2,
      "low_data": false,
      "top_places": [
        {
          "id": "s_n5123456",
          "name": "Сбербанк",
          "kind": "bank_branch",
          "group": "finance",
          "address": "ул. Кирова, 10",
          "edge_count": 48,
          "score": 48.0
        }
      ]
    },
    "money": {
      "node_count": 70,
      "edge_count": 140,
      "avg_degree": 4.0,
      "low_data": false,
      "top_places": []
    }
  },
  "districts": [
    {
      "id": "d_01",
      "name": "Западный",
      "all":   { "node_count": 14, "edge_count": 30, "avg_degree": 4.3, "low_data": false, "top_places": [] },
      "money": { "node_count": 8,  "edge_count": 12, "avg_degree": 3.0, "low_data": false, "top_places": [] }
    }
  ]
}
```

### `layers.config.json`

Настройки слоёв карты, доменов и опции одновременного показа всех доменов для интерфейса (генерируется из `config/region.yaml`).

```json
{
  "show_all_domains_option": true,
  "domains": [
    {
      "id": "money",
      "label": "Рынок денег",
      "enabled": true,
      "radius_km": 12
    },
    {
      "id": "labor",
      "label": "Рынок труда",
      "enabled": true,
      "radius_km": 15
    },
    {
      "id": "goods",
      "label": "Рынок товаров и услуг",
      "enabled": true,
      "radius_km": 5
    }
  ],
  "layers": [
    {
      "id": "objects",
      "label": "Объекты",
      "enabled": true
    },
    {
      "id": "roles",
      "label": "Спрос и предложение",
      "enabled": true
    },
    {
      "id": "edges",
      "label": "Связи",
      "enabled": false
    },
    {
      "id": "heatmap",
      "label": "Тепловая карта",
      "enabled": false
    }
  ]
}
```

### `heatmap.json`

Разреженная регулярная сетка баланса спроса и предложения, рассчитанная с помощью гауссова сглаживания.

- `bbox` — рамка сетки `[min_lon, min_lat, max_lon, max_lat]` (`[]` для пустой сетки).
- `cell_size_m` — фактический шаг ячейки в метрах (`> 0`, с учётом ограничения `max_grid_dim`).
- `rows`, `cols` — размерность сетки (`row = 0` соответствует северной границе `max_lat`, `col = 0` — западной `min_lon`).
- `domains` — словарь массивов непустых ячеек по активным доменам. Формат элемента: `[row, col, balance, intensity]`:
  - `balance` в диапазоне `[-1, 1]` задаёт цвет (`-1` — дефицит предложения / преобладание спроса, `0` — равновесие, `+1` — избыток предложения);
  - `intensity` в диапазоне `(0, 1]` задаёт непрозрачность (нормированная суммарная активность; ячейки ниже `min_intensity` в файл не попадают).

```json
{
  "bbox": [39.86, 57.61, 39.92, 57.64],
  "cell_size_m": 100.0,
  "rows": 34,
  "cols": 36,
  "domains": {
    "money": [
      [0, 12, -0.425, 0.318],
      [1, 13, 0.781, 0.904]
    ],
    "labor": [],
    "goods": []
  }
}
```

Если субъектов нет, экспортируется пустая сетка:

```json
{
  "bbox": [],
  "cell_size_m": 100.0,
  "rows": 0,
  "cols": 0,
  "domains": {
    "money": [],
    "labor": [],
    "goods": []
  }
}
```


## 4. Проверки целостности

Модуль `backend/export_gjs/validator.py` прерывает экспорт при нарушении любого из условий:

1. Все `id` (`districts`, `subjects`, `edges`) уникальны; `district_id` субъекта (если задан) и `from_id` / `to_id` ребра ссылаются на существующие записи.
2. `capacity > 0` и `0 < weight <= 1`.
3. Для каждого узла-спроса и домена сумма `weight` исходящих рёбер равна `1` (с точностью `1e-9`), либо рёбер нет.
4. Ребро соединяет узлы одного домена: `from_id` имеет роль `demand`, `to_id` — `supply`.
5. Отключённые домены (`enabled: false`) отсутствуют среди ёмкостей субъектов и рёбер.
6. Каждый субъект с указанным `district_id` лежит внутри полигона своего района.
7. В `heatmap.json` валидны структура сетки (`bbox`, `cell_size_m > 0`, `rows`, `cols`) и активные домены; ячейки уникальны в пределах `rows × cols`, `-1 <= balance <= 1`, `0 < intensity <= 1`, все числа конечны.