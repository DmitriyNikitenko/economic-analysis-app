/* Типы данных, настройки слоёв и логика экономических доменов */

/* Подключение типов GeoJSON */
import type { 
  FeatureCollection,  /* Коллекция географических объектов */
  MultiPolygon,  /* Район из нескольких раздельных территорий */
  Point,  /* Точка с координатами */
  Polygon  /* Район с одной территорией */
} from "geojson";

/* Основные типы экономической модели */
export type Domain = "money" | "labor" | "goods";  /* Экономические домены: деньги, труд, товары и услуги */
export type Role = "supply" | "demand";  /* Роль объекта: спрос или предложение */

/* Идентификаторы слоёв карты: объекты, роли, связи, степень окраски регионов, тепловая карта */
export type LayerId = "objects" | "roles" | "edges" | "district_degree" | "heatmap"; 

export type DomainSelection = Domain | "all";  /* Выбор домена для отображения: конкретный домен или все доступные */

/* Типы объектов на карте */
export type SubjectKind =
  | "settlement"
  | "residence"
  | "atm"
  | "bank_branch"
  | "financial_office"
  | "microfinance"
  | "food_service"
  | "personal_service"
  | "shop_food"
  | "shop_goods"
  | "supermarket"
  | "industrial_area"
  | "industrial_facility"
  | "office_company"
  | "office_government"
  | "office_nonprofit"
  | "office_other"
  | "office_professional";

/* Свойства экономического объекта */
export type SubjectProperties = {
  id: string;
  name: string;
  kind: SubjectKind;
  district_id: string;
  address?: string | null;
  domains: Partial<Record<Domain, { role: Role; capacity: number }>>;
};

/* Свойства экономической связи */
export type EdgeProperties = {
  id: string;
  domain: Domain;
  from_id: string;  /* Идентификатор исходного объекта */
  to_id: string;  /* Идентификатор конечного объекта */
  distance_km: number;
  weight: number;
};

/* Свойства района */
export type DistrictProperties = {
  id: string;
  name: string;
  synthetic_geometry?: boolean;
};

/* Типы данных для коллекций объектов, связей и районов */
export type SubjectsData = FeatureCollection<Point, SubjectProperties>;

/* Тип одного ребра связи в виде кортежа */
export type EdgeTuple = readonly [
  toId: string,  /* ID конечного объекта */
  weight: number,  /* Вес связи */
  distanceKm: number  /* Расстояние между объектами в км */
];

/* Список связей конкретного начального объекта в конкретном домене */
/* Каждый элемент массива - EdgeTuple */
/* ID начального объекта fromId - ключ в объекте Record<string, EdgeTuple[]> */
export type EdgesData = Partial<
  Record<Domain, Record<string, EdgeTuple[]>>
>;

export type DistrictsData = FeatureCollection<Polygon | MultiPolygon, DistrictProperties>;

/* Конфигурация слоёв карты и доменов */
export type LayerConfig = {
  layers: { id: LayerId; label: string; enabled: boolean }[];
  domains: { id: Domain; label: string; enabled: boolean; radius_km: number }[];
  show_all_domains_option: boolean;
};

/* Настройки по умолчанию для слоёв и доменов */
export const DEFAULT_CONFIG: LayerConfig = {
  layers: [
    { id: "objects", label: "Объекты", enabled: true },
    { id: "roles", label: "Спрос и предложение", enabled: true },
    { id: "edges", label: "Связи", enabled: false },
    {
      id: "district_degree",
      label: "Окраска районов по средней степени",
      enabled: true,
    },
    {
      id: "heatmap",
      label: "Тепловая карта",
      enabled: false,
    }
  ],
  domains: [
    { id: "money", label: "Рынок денег", enabled: true, radius_km: 12 },
    { id: "labor", label: "Рынок труда", enabled: true, radius_km: 15 },
    { id: "goods", label: "Рынок товаров и услуг", enabled: true, radius_km: 5 },
  ],
  show_all_domains_option: true,
};

// Один объект из рейтинга мест притяжения
export type TopPlace = {
  id: string;
  name: string | null;
  kind: SubjectKind;
  group?: string | null;
  address?: string | null;
  edge_count: number;
  score: number;
};

// Единый набор статистических показателей региона или района
export type MetricStats = {
  node_count: number;  // количество узлов
  edge_count: number;  // количество связей
  avg_degree: number;  // средняя степень узла
  low_data: boolean;  // флаг недостаточного количества данных

  // Список наиболее популярных объектов
  // Может отсутствовать или быть пустым
  top_places?: TopPlace[];
};

// Статистика по всем доменам и отдельно по каждому домену
//
// Т.к. не все домены могут быть представлены в данных (например, goods),
// используем Partial<Record<Domain, MetricStats>>
//
// Это означает, что у группы обязательно есть общая статистика all, 
// а статистика отдельных доменов может присутствовать или отсутствовать
export type MetricsGroup = {
  all: MetricStats;
} & Partial<Record<Domain, MetricStats>>;

// Статистика отдельного района
export type DistrictMetrics = MetricsGroup & {
  id: string;
  name: string;
};

// Полная структура metrics.json
export type MetricsData = {
  generated_at: string;

  // Начальное значение генератора случайных чисел,
  // использованное для синтетических данных
  seed?: number;  
  synthetic?: boolean;

  region: MetricsGroup & {
    name?: string;
    boundary_is_approximate?: boolean;
  };

  districts: DistrictMetrics[];
};

// Одна непустая ячейка тепловой карты:
export type HeatmapCell = [
  row: number,  // номер строки
  col: number,  // номер столбца
  balance: number,  // баланс спроса и предложения [-1, 1]
  intensity: number  // интенсивность [0, 1]
];

// Данные тепловой карты из heatmap.json
export type HeatmapData = {
  bbox: [] | [number, number, number, number];
  cell_size_m: number;
  rows: number;
  cols: number;
  // "domains": {"money": [ HeatmapCell, HeaymapCell, ... ], "labor": [...], "goods": [...]} 
  domains: Partial<Record<Domain, HeatmapCell[]>>;
};

// Функция читает настройки слоёв из конфигурации и создаёт объект, который показывает, какие слои включены
export function getInitialVisibleLayers(config: LayerConfig): Record<LayerId, boolean> {
  const configured = Object.fromEntries(
    config.layers.map((layer) => [layer.id, layer.enabled]),
  ) as Partial<Record<LayerId, boolean>>;

  return {
    objects: configured.objects ?? true,
    roles: configured.roles ?? true,
    edges: configured.edges ?? true,
    district_degree: configured.district_degree ?? true,
    heatmap: configured.heatmap ?? true,
  };
}

/* Функция для получения доступных доменов на основе данных объектов, связей и конфигурации */
export function getAvailableDomains(
  subjects: SubjectsData,  /* Коллекция экономических объектов */
  edges: EdgesData,  /* Коллекция экономических связей */
  config: LayerConfig,  /* Конфигурация слоёв и доменов */
): Domain[] {

  // Создаём множество ID всех загруженных объектов.
  // Set нужен для быстрой проверки наличия объекта
  // по его идентификатору.
  const subjectIds = new Set(
    subjects.features.map((feature) => feature.properties.id)
  );

  // Создаём множество доменов, которые действительно
  // представлены в файле edges.json
  // Вначале пустое
  const present = new Set<Domain>(); 

  // Домены
  const domains: Domain[] = ["money", "labor", "goods"];

  // Последовательно проверяем каждый домен на наличие связей между объектами
  for (const domain of domains) {
    // Проверяем, есть ли в текущем домене хотя бы одна связь,
    // у которой существуют оба объекта: from_id и to_id.
    //
    // edges[domain] — данные конкретного домена.
    // ?? {} — если домен отсутствует, используем пустой объект.
    //
    // Object.entries() преобразует объект в массив пар: [fromId, rows].
    // Например: [ ["d1", [["s1", 0.62, 1.45], ["s2", 0.38, 3.12]]] ]
    const hasEdges = Object.entries(edges[domain] ?? {}).some(
      // fromId — ID начального объекта
      // rows — массив его исходящих связей
      ([fromId, rows]) =>
        // Проверяем, что начальный объект существует
        // в subjects.geojson
        subjectIds.has(fromId) &&

        // Проверяем, что хотя бы один конечный объект
        // также существует в subjects.geojson
        //
        // rows.some() перебирает исходящие связи
        // [toId] извлекает только первое значение
        // из кортежа EdgeTuple
        rows.some(([toId]) => subjectIds.has(toId))
    );

    // Если нашли хотя бы одну корректную связь,
    // добавляем домен в множество присутствующих
    if (hasEdges) {
      present.add(domain);
    }
  }

  /* Возврат списка доступных доменов, которые включены в конфигурации и присутствуют в данных edges.json*/
  return config.domains
    .filter((domain) => domain.enabled && present.has(domain.id))
    .map((domain) => domain.id);  /* Преобразует найденные записи в массив идентификаторов доменов */
}

/* Функция для проверки, соответствует ли домен текущему выбору и доступным доменам */
export function matchesDomain(
  domain: Domain,  /* Домен проверяемого элемента */
  selection: DomainSelection,  /* Выбранный пользователем домен */
  available: Domain[],  /* Список доступных доменов */
): boolean {
  return selection === "all"
    ? available.includes(domain)
    : domain === selection && available.includes(domain);
}

// Единые цвета связей для карты и графа.
export const DOMAIN_COLORS: Record<Domain, string> = {
  money: "#ec4899",
  labor: "#8b5cf6",
  goods: "#f59e0b",
};

