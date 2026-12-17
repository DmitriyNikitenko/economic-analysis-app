/* Отображает интерактивную карту области,
   экономические объекты,
   спрос и предложение,
   связи между объектами 
   и границы районов
*/

/* Импорты инструментов React:
    Fragment - позволяет сгруппировать несколько элементов без дополнительного HTML-контейнера
    useCallback - сохраняет функцию между рендерами, пока не меняются её зависимости
    useMemo - для мемоизации вычисленных значений
    useEffect - позволяет выполнять побочные эффекты в функциональных компонентах
    useState - хранит состояние компонента
*/
import { Fragment, useCallback, useEffect, useMemo, useState } from "react";

/* Импорт компонентов React Leaflet 
    MapContainer - Создаёт контейнер интерактивной карты
    TileLayer - Загружает фоновые картографические тайлы OpenStreetMap
    GeoJSON - слой для отображения GeoJSON-данных (например, границ районов)
    Polyline - слой для отображения линий (например, связей между объектами)
    CircleMarker - слой для отображения кругов (например, объектов и ролей)
    Tooltip - всплывающая подсказка при наведении на элементы карты
    useMap - хук для доступа к экземпляру карты Leaflet
*/  
import {
  CircleMarker,
  GeoJSON,
  MapContainer,
  Polyline,
  TileLayer,
  Tooltip,
  useMap,
  Pane
} from "react-leaflet";

/*
  geoJSON - позволяет получить границы географических объектов
  latLngBounds - создаёт прямоугольную географическую область по координатам
  Feature - тип GeoJSON-объекта
  Layer, PathOptions - типы слоёв и стилей Leaflet
*/
import { geoJSON, latLngBounds } from "leaflet";
import type { Feature } from "geojson";
import type { Layer, PathOptions } from "leaflet";
import "leaflet/dist/leaflet.css";

import { SubjectShape } from "./SVGShapes";
import { FitMapToRegion } from "./FitMapToRegion";
import MapLegend from "./MapLegend";

import HeatmapLayer from "./HeatmapLayer";

import {
  DOMAIN_COLORS,
  matchesDomain,
  type Domain,
  type EdgeTuple,
  type DomainSelection,
  type DistrictsData,
  type EdgesData,
  type LayerConfig,
  type LayerId,
  type HeatmapData,
  type SubjectsData,
  type MetricsData,
  type MetricStats,
} from "../../layers";

import {
  roleColor,
  DOMAIN_LABELS,
  NO_DATA_COLOR,
  SELECTED_EDGE_COLOR,
  KIND_LABELS,
  getCapacityUnit,
  getDistrictDegreeColor,
} from "../../utils/mapStyles";

import {
  buildCoordinatesById,
  makeRenderableEdge,
  type RenderEdge,
  type Coordinates,
} from "../../utils/edgeGeometry";
import TopPlacesPanel from "./TopPlacesPanel";

// Типизация входных параметров Props
type Props = {
  data: SubjectsData;
  edges: EdgesData;
  districts: DistrictsData;
  metrics: MetricsData;
  heatmap: HeatmapData | null;
  config: LayerConfig;
  visibleLayers: Record<LayerId, boolean>;
  selection: DomainSelection;
  availableDomains: Domain[];
};

// Центрирует карту по координатам выбранного объекта
// Компонент должен находиться внутри MapContainer
function FocusMapOnSubject({
  subjectId,
  requestKey,
  coordinatesById,
}: {
  subjectId: string | null;
  requestKey: number;
  coordinatesById: ReadonlyMap<string, Coordinates>;
}) {
  const map = useMap();

  useEffect(() => {
    if (!subjectId) return;

    const coordinates = coordinatesById.get(subjectId);

    if (!coordinates) return;

    const [longitude, latitude] = coordinates;

    // Приближаем карту и перемещаем центр к объекту
    map.flyTo(
      [latitude, longitude],
      Math.max(map.getZoom(), 16),
      {
        animate: true,
        duration: 0.8,
      }
    );

  }, [subjectId, requestKey, coordinatesById, map]);

  return null;
}

// Основной компонент MapView
// Здесь компонент получает все параметры, объявленные в Props, 
// и использует их для подготовки данных и отображения
export default function MapView({
  data,
  edges,
  districts,
  metrics,
  heatmap,
  config,
  visibleLayers,
  selection,
  availableDomains,
}: Props) {

  // ID выбранных вершин.
  // Пользователь может выбрать максимум две вершины.
  const [selectedSubjectIds, setSelectedSubjectIds] =
    useState<string[]>([]);

  // Район, для которого сейчас показываем топ объектов.
  const [selectedDistrictId, setSelectedDistrictId] =
    useState<string | null>(null);

  // Объект, выбранный именно из панели топа.
  const [focusSubjectId, setFocusSubjectId] =
    useState<string | null>(null);

  // Счётчик нужен, чтобы повторный клик по тому же объекту
  // тоже мог повторно центрировать карту.
  const [focusRequestKey, setFocusRequestKey] = useState(0);

  // Обработка выбора вершины.
  const handleSubjectSelect = useCallback((subjectId: string) => {
    setSelectedSubjectIds((current) => {
      // Повторный клик снимает выбор вершины.
      if (current.includes(subjectId)) {
        return current.filter((id) => id !== subjectId);
      }

      // Если выбрано меньше двух вершин, добавляем новую.
      if (current.length < 2) {
        return [...current, subjectId];
      }

      // Если уже выбраны две вершины,
      // оставляем вторую и добавляем новую.
      return [current[1], subjectId];
    });
  }, []);


  // Код определяет область, в пределах которой будет отображаться карта
  // используя геометрию районов из GeoJSON. 
  // Если данные о районах недоступны, используются резервные координаты.
  const regionBounds = useMemo(() => {
    const bounds = geoJSON(districts).getBounds();
    // Резервные координаты нужны только если файл районов пуст или повреждён.
    return bounds.isValid() ? bounds.pad(0.06) : latLngBounds([56.8, 38.0], [59.0, 40.8]);
  }, [districts]);

  // Создаём Map (справочник) для быстрого получения названия района по его ID
  // useMemo() — React-хук, который запоминает результат вычислений между рендерами компонента
  // Функция внутри useMemo будет выполняться заново только тогда, когда изменится зависимость districts
  const districtNameById = useMemo(() => {
    // Создаем пустую коллекцию Map, 
    // где ключ — ID района, а значение — его название
    const result = new Map<string, string>();

    // Проходим по каждому району в данных districts
    // и извлекаем его ID и название
    //
    // districts — загруженные данные о районах
    // features — массив географических объектов GeoJSON
    // feature — текущий район, который мы обрабатываем
    districts.features.forEach((feature) => {
      const id = feature.properties?.id;
      const name = feature.properties?.name;

      // Проверяем, что ID и название существуют и являются строками
      if (
        typeof id === "string" &&
        typeof name === "string" &&
        name.trim()
      ) {
        result.set(id, name);
      }
    });

    return result;
  }, [districts]);

  // Определяем, откуда получать top_places:
  // если выбран район — берём статистику района;
  // если район не выбран — берём статистику региона.
  const topPlacesStats = useMemo(() => {
    const districtMetrics = selectedDistrictId
      ? metrics.districts.find(
        (district) => district.id === selectedDistrictId
      )
      : undefined;

    const source = selectedDistrictId
      ? districtMetrics
      : metrics.region;

    if (!source) return undefined;

    // При выборе "Все" используем all.
    // При выборе конкретного домена: money, labor или goods.
    return selection === "all"
      ? source.all
      : source[selection];

  }, [metrics, selectedDistrictId, selection]);

  // Получаем массив объектов рейтинга.
  const topPlaces = topPlacesStats?.top_places ?? [];

  // Подпись выбранной территории.
  const topPlacesScopeLabel = selectedDistrictId
    ? `Район: ${districtNameById.get(selectedDistrictId) ?? selectedDistrictId
    }`
    : metrics.region.name
      ? `Регион: ${metrics.region.name}`
      : "Весь регион";

  // Подпись текущего домена.
  const topPlacesDomainLabel = selection === "all"
    ? "Все домены"
    : DOMAIN_LABELS[selection];


  // Фильтрация экономических объектов
  // Населённые пункты показываются всегда,
  // остальные объекты — только при наличии активного домена
  const subjects = useMemo(
    () =>
      data.features.filter((feature) => {
        const props = feature.properties;

        // Населённый пункт отображается независимо от выбора домена
        if (props.kind === "settlement") {
          return true;
        }

        // Объект, выбранный из топа, тоже должен отображаться,
        // даже если не попадает под текущий фильтр домена.
        if (selectedSubjectIds.includes(props.id)) {
          return true;
        }

        // Остальные объекты должны участвовать
        // хотя бы в одном выбранном экономическом домене
        return availableDomains.some(
          (domain) =>
            (selection === "all" || domain === selection) &&
            Boolean(props.domains?.[domain]),
        );
      }),
    [data, availableDomains, selection, selectedSubjectIds],
  );

  // Индекс координат объектов по ID
  //
  // Один раз собираем Map:
  // ключ - ID объекта;
  // значение - [longitude, latitude]
  //
  // Используем все объекты из data, а не только subjects,
  // потому что фильтрация subjects может изменяться
  // при переключении экономического домена
  const coordinatesById = useMemo(
    () => buildCoordinatesById(data),
    [data]
  );


  // Множество ID объектов, для которых есть координаты.
  // Это позволит отключить в панели элементы,
  // которые нельзя отобразить на карте.
  const availablePlaceIds = useMemo(
    () => new Set(coordinatesById.keys()),
    [coordinatesById]
  );

  // Обработка клика по объекту в панели топа.
  const handleTopPlaceSelect = useCallback((subjectId: string) => {

    // Проверяем, что у объекта есть координаты.
    if (!coordinatesById.has(subjectId)) return;

    // Устанавливаем выбранный объект.
    // Сбрасываем возможный выбор второй вершины.
    setSelectedSubjectIds([subjectId]);

    // Запрашиваем центрирование карты.
    setFocusSubjectId(subjectId);

    // Позволяем повторно центрировать карту при повторном клике.
    setFocusRequestKey((current) => current + 1);

  }, [coordinatesById]);


  // Множество экономических объектов, которые сейчас
  // доступны для отображения связей
  //
  // Населённые пункты (settlement) не участвуют
  // в экономическом графе
  const economicSubjectIds = useMemo(
    () =>
      new Set(
        subjects
          .filter((feature) => feature.properties.kind !== "settlement")
          .map((feature) => feature.properties.id)
      ),
    [subjects]
  );

  // Обратный индекс рёбер (быстрый поиск входящих связей)
  //
  // В edges.json связи хранятся по from_id:
  // edges.labor["d1"] = [
  //   ["s1", 0.62, 1.45],
  //   ["s2", 0.38, 3.12]
  // ]
  //
  // Это позволяет быстро получать исходящие связи.
  // Но для поиска входящих связей нужно знать,
  // какие объекты указывают на выбранный to_id.
  //
  // Поэтому создаём обратный индекс:
  //
  // domain -> to_id -> [{ fromId, tuple }]
  //
  // Индекс строится один раз и переиспользуется
  const incomingByDomain = useMemo(() => {
    const index = new Map<
      Domain,
      Map<string, { fromId: string; tuple: EdgeTuple }[]>
    >();

    for (const domain of availableDomains) {
      const byToId = new Map<
        string,
        { fromId: string; tuple: EdgeTuple }[]
      >();

      // Перебираем все начальные объекты домена
      for (const [fromId, rows] of Object.entries(
        edges[domain] ?? {}
      )) {

        // Перебираем исходящие связи каждого объекта
        for (const tuple of rows) {
          const [toId] = tuple;

          // Получаем список входящих связей объекта
          const incoming = byToId.get(toId) ?? [];

          // Добавляем связь в обратный индекс
          incoming.push({ fromId, tuple });

          byToId.set(toId, incoming);
        }
      }

      index.set(domain, byToId);
    }

    return index;
  }, [edges, availableDomains]);

  // Получаем статистику каждого района для выбранного домена
  const districtStatsById = useMemo(() => {
    // Создаем Map, где ключ — ID района, а значение — статистика по выбранному домену
    const result = new Map<string, MetricStats | undefined>();

    // Проходим по каждому району и извлекаем статистику для выбранного домена
    metrics.districts.forEach((district) => {
      // Здесь выбирается статистика в зависимости от домена, 
      // который пользователь выбрал в интерфейсе
      const stats =
        selection === "all"
          ? district.all
          : district[selection];

      // Сохраняем статистику в Map с ключом ID района
      result.set(district.id, stats);
    });

    return result;  // Возвращаем Map с ID районов и их статистикой
  }, [metrics, selection]);  // Пересчитываем только при изменении метрик или выбранного домена

  // Определяем минимальную и максимальную среднюю степень
  // среди районов, у которых достаточно данных
  const districtDegreeRange = useMemo(() => {
    // Создаём массив средних степеней узлов для всех районов, у которых есть достоверные данные
    const values = Array.from(districtStatsById.values())
      // Фильтруем только те статистические данные, которые существуют, не имеют признака low_data
      // и имеют конечное значение средней степени узлов
      .filter(
        (stats): stats is MetricStats =>  // (stats): stats is MetricStats => (предикат типа) 
          stats !== undefined &&
          !stats.low_data &&
          Number.isFinite(stats.avg_degree),
      )
      .map((stats) => stats.avg_degree);  // извлекаем среднюю степень узлов для каждого района

    if (values.length === 0) return null;  // Если нет достоверных данных, возвращаем null

    // Возвращаем объект с минимальной и максимальной средней степенью узлов среди всех районов
    return {
      min: Math.min(...values),
      max: Math.max(...values),
    };
  }, [districtStatsById]);  // Пересчитываем только при изменении статистики районов

  // Получаем диапазон ёмкостей объектов отдельно для каждого домена
  const capacityRanges = useMemo(() => {
    const ranges = new Map<Domain, { min: number; max: number }>();

    availableDomains.forEach((domain) => {
      const capacities = subjects
        .map((feature) => feature.properties.domains?.[domain]?.capacity)
        .filter(
          (capacity): capacity is number =>
            typeof capacity === "number" &&
            Number.isFinite(capacity) &&
            capacity > 0,
        );

      if (capacities.length === 0) return;

      ranges.set(domain, {
        min: Math.min(...capacities),
        max: Math.max(...capacities),
      });
    });

    return ranges;
  }, [subjects, availableDomains]);

  // Масштабируем размер маркера (спрос/предложение) в зависимости от ёмкости объекта
  const MIN_MARKER_RADIUS = 15;
  const MAX_MARKER_RADIUS = 35;

  function getMarkerRadius(capacity: number, domain: Domain) {
    const range = capacityRanges.get(domain);

    if (!range || range.min === range.max) {
      return (MIN_MARKER_RADIUS + MAX_MARKER_RADIUS) / 2;
    }

    const normalized = (capacity - range.min) / (range.max - range.min);

    return (
      MIN_MARKER_RADIUS +
      Math.max(0, Math.min(1, normalized)) *
      (MAX_MARKER_RADIUS - MIN_MARKER_RADIUS)
    );
  }

  // Фильтрация связей между объектами (формирование всех видимых рёбер)
  const visibleEdges = useMemo((): RenderEdge[] => {

    // Если слой всех связей выключен,
    // не создаём линии для всего графа
    if (!visibleLayers.edges) {
      return [];
    }

    const result: RenderEdge[] = [];

    // Перебираем только доступные домены
    for (const domain of availableDomains) {

      // Учитываем выбранный пользователем домен
      if (!matchesDomain(domain, selection, availableDomains)) {
        continue;
      }

      // Получаем максимальное расстояние для домена.
      // radius_km здесь остаётся текущим выбранным пользователем радиусом, а не максимальным
      const radius = config.domains.find((item) => item.id === domain)?.radius_km ?? 0;

      // Перебираем начальные объекты домена
      for (const [fromId, rows] of Object.entries(
        edges[domain] ?? {}
      )) {

        // Начальный объект должен существовать
        // среди доступных экономических объектов
        if (!economicSubjectIds.has(fromId)) {
          continue;
        }

        // Перебираем его связи
        for (const tuple of rows) {
          // Получаем ID конечного объекта.
          const [toId] = tuple;

          // Конечный объект тоже должен существовать
          if (!economicSubjectIds.has(toId)) {
            continue;
          }

          // Создаём геометрию линии по координатам объектов 
          // и получаем фактическое расстояние между ними
          const edge = makeRenderableEdge(
            domain,
            fromId,
            tuple,
            coordinatesById
          );

          // Проверяем корректность геометрии
          if (!edge) {
            continue;
          }

          // Проверяем фактическое расстояние в километрах
          if (edge.distance_km > radius) {
            continue;
          }

          // Добавляем только подходящие связи
          result.push(edge);
        }
      }
    }

    return result;

  }, [
    visibleLayers.edges,
    edges,
    config,
    selection,
    availableDomains,
    economicSubjectIds,
    coordinatesById,
  ]);

  // ID первой выбранной вершины.
  const selectedSubjectId = selectedSubjectIds[0] ?? null;

  // ID второй выбранной вершины.
  const secondSelectedSubjectId = selectedSubjectIds[1] ?? null;

  // Получаем полные данные первой выбранной вершины:
  // 1. Если пользователь ещё ничего не выбрал, возвращаем null
  // 2. Если ID есть, ищем объект в data.features
  // 3. Если объект найден, сохраняем всю GeoJSON Feature
  // 4. Если объект не найден, возвращаем null
  const selectedSubject = useMemo(
    () =>
      selectedSubjectId === null
        ? null
        : data.features.find(
          (feature) => feature.properties.id === selectedSubjectId,
        ) ?? null,
    [data, selectedSubjectId],
  );

  // Получаем данные второй выбранной вершины.
  const secondSelectedSubject = useMemo(
    () =>
      secondSelectedSubjectId === null
        ? null
        : data.features.find(
          (feature) => feature.properties.id === secondSelectedSubjectId,
        ) ?? null,
    [data, secondSelectedSubjectId],
  );

  // Находим район, к которому относится выбранный объект
  const selectedDistrictName = useMemo(() => {
    const districtId = selectedSubject?.properties.district_id;

    if (!districtId) return null;

    // Если район найден — возвращаем его название
    // Если название не найдено, показываем его ID.
    return districtNameById.get(districtId) ?? districtId;
  }, [districts, selectedSubject]);

  // Получаем все связи выбранного объекта среди текущих отфильтрованных связей
  const selectedConnections = useMemo((): RenderEdge[] => {

    // Если объект не выбран — возвращаем пустой массив.
    if (!selectedSubject) {
      return [];
    }

    // Получаем ID выбранного объекта
    const subjectId = selectedSubject.properties.id;

    const result: RenderEdge[] = [];

    // Защита от возможного повторного добавления ребра
    const addedEdgeIds = new Set<string>();

    // Перебираем доступные домены
    for (const domain of availableDomains) {

      // Учитываем выбор домена в интерфейсе
      if (!matchesDomain(domain, selection, availableDomains)) {
        continue;
      }

      // Получаем допустимый радиус связей
      const radius =
        config.domains.find((item) => item.id === domain)?.radius_km ?? 0;


      // Исходящие связи.
      // Находим связи, где выбранный объект является from_id.
      //
      // Например:
      // d1 -> s1
      // d1 -> s2
      const outgoing = edges[domain]?.[subjectId] ?? [];

      for (const tuple of outgoing) {

        const edge = makeRenderableEdge(
          domain,
          subjectId,
          tuple,
          coordinatesById
        );

        // Проверяем существование объекта,
        // корректность геометрии и радиус
        if (
          edge &&
          economicSubjectIds.has(edge.to_id) &&
          edge.distance_km <= radius &&
          !addedEdgeIds.has(edge.id)
        ) {
          result.push(edge);
          addedEdgeIds.add(edge.id);
        }
      }

      // Входящие связи.
      // Используем обратный индекс:
      // находим все связи, у которых выбранный объект — to_id.
      //
      // Например:
      // d2 -> s1
      // d3 -> s1
      const incoming =
        incomingByDomain.get(domain)?.get(subjectId) ?? [];

      for (const item of incoming) {

        const edge = makeRenderableEdge(
          domain,
          item.fromId,
          item.tuple,
          coordinatesById
        );

        // Проверяем существование начального объекта,
        // корректность геометрии и допустимый радиус
        if (
          edge &&
          economicSubjectIds.has(edge.from_id) &&
          edge.distance_km <= radius &&
          !addedEdgeIds.has(edge.id)
        ) {
          result.push(edge);
          addedEdgeIds.add(edge.id);
        }
      }
    }

    return result;

  }, [
    selectedSubject,
    edges,
    config,
    selection,
    availableDomains,
    coordinatesById,
    economicSubjectIds,
    incomingByDomain,
  ]);

  // Ищем прямые связи между двумя выбранными вершинами.
  const selectedPairConnections = useMemo(() => {

    // Проверяем, что выбраны ровно две вершины
    if (selectedSubjectIds.length !== 2) {
      return [];
    }

    const [firstId, secondId] = selectedSubjectIds;

    // selectedConnections уже содержит связи первой вершины.
    // Поэтому проверяем только наличие второй вершины
    // в качестве from_id или to_id.
    return selectedConnections.filter(
      (edge) =>
        (edge.from_id === firstId && edge.to_id === secondId) ||
        (edge.from_id === secondId && edge.to_id === firstId)
    );

  }, [selectedConnections, selectedSubjectIds]);

  // Если выбрана одна вершина — показываем её связи.
  // Если выбраны две — только связь между выбранной парой.
  const connectionsForSelection =
    selectedSubjectIds.length === 2
      ? selectedPairConnections
      : selectedConnections;

  // Проверяем наличие связей для текущего выбора.
  const hasSelectedConnections =
    connectionsForSelection.length > 0;

  // Если слой связей выключен, отображаем только выбранные связи.
  // Если включен — отображаем весь граф.
  const edgesToRender = visibleLayers.edges
    ? visibleEdges
    : connectionsForSelection;

  // Сортируем связи по весу и оставляем пять наиболее сильных
  const strongestConnections = useMemo(
    () =>
      [...connectionsForSelection]
        .sort(
          (a, b) =>
            b.weight - a.weight,
        )
        .slice(0, 5),
    [connectionsForSelection],
  );

  // Раскрашиваем районы в зависимости от средней степени узлов
  // Если слой отключён, показываем только границы районов
  //
  // Использует 2 другие константы:
  //  districtStatsById — статистика каждого района
  //  districtDegreeRange — минимальная и максимальная средняя степень узлов
  //
  // useCallback — запоминает функцию между рендерами React, пока не изменяются её зависимости
  // feature?: Feature — функция получения GeoJSON-объект района
  const districtStyle = useCallback(
    (feature?: Feature): PathOptions => {
      // Получаем ID района из GeoJSON
      const districtId = feature?.properties?.id;

      // Получаем статистику соответствующего района
      const stats =
        typeof districtId === "string"
          ? districtStatsById.get(districtId)
          : undefined;

      // Проверяем, можно ли использовать показатель для раскраски
      const hasReliableData =
        stats !== undefined &&  // 	Статистика района найдена
        !stats.low_data &&  // Недостатка данных нет
        Number.isFinite(stats.avg_degree) &&  // Средняя степень является конечным числом
        districtDegreeRange !== null;  // Диапазон значений для раскраски определён (иначе, все будет покрашено в серый цвет ниже)

      // Проверяем, включена ли раскраска
      const coloringEnabled = visibleLayers.district_degree;

      // Определяем цвет заливки
      const fillColor = hasReliableData
        ? getDistrictDegreeColor(
          stats.avg_degree,  // Средняя степень узлов района
          districtDegreeRange.min,  // Минимальная средняя степень среди всех районов
          districtDegreeRange.max,  // Максимальная средняя степень среди всех районов
        )
        : NO_DATA_COLOR;

      // Проверяем, выбран ли этот район.
      const isSelectedDistrict = districtId === selectedDistrictId;

      // Обычная прозрачность заливки района.
      const baseFillOpacity = !coloringEnabled
        ? 0.07
        : hasReliableData
          ? 0.65
            : 0.2;

      // Возвращаем объект стиля для района
      return {
        // Выбранный район обводим синим цветом.
        color: isSelectedDistrict ? "#0284c7" : "#64748b",

        // Делаем его границу толще.
        weight: isSelectedDistrict ? 3 : 1.5,

        opacity: 0.95,
        fillColor,

        // Немного усиливаем заливку выбранного района.
        fillOpacity: isSelectedDistrict
          ? Math.max(baseFillOpacity, 0.28)
          : baseFillOpacity,
      };
    },
    // Пересчитываем функцию только при изменении статистики районов,
    // диапазона средней степени узлов или видимости слоя district_degree
    [districtStatsById, districtDegreeRange, visibleLayers.district_degree, selectedDistrictId],
  );

  // Подписи районов на карте
  const bindDistrictLabel = useCallback((feature: Feature, layer: Layer) => {
    const name = feature.properties?.name;
    const districtId = feature.properties?.id;

    if (typeof name === "string" && name.trim()) {
      layer.bindTooltip(name, {
        permanent: true,
        direction: "center",
        className: "district-label",
        opacity: 0.95,
        interactive: false,
      });
    }

    // Теперь при клике на полигон района
    // панель будет брать top_places именно из этого района.
    if (typeof districtId === "string") {
      layer.on("click", () => {
        setSelectedDistrictId(districtId);
      });
    }
  }, []);

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200">
      
      {/* Создание карты */}
      <MapContainer
        center={regionBounds.isValid() ? regionBounds.getCenter() : [57.8, 39.0]}
        zoom={7}
        minZoom={7}
        maxZoom={24}
        maxBounds={regionBounds}
        maxBoundsViscosity={1}
        style={{ height: "560px", width: "100%" }}
      >
        {/* Автоматическое масштабирование карты под границы региона */}
        <FitMapToRegion bounds={regionBounds} />

        {/* Центрирование карты на выбранном объекте */}
        <FocusMapOnSubject
          subjectId={focusSubjectId}
          requestKey={focusRequestKey}
          coordinatesById={coordinatesById}
        />
        
        {/* Фоновая карта */}
        {/* TileLayer загружает фон OpenStreetMap, на котором отображаются районы и экономические данные */}
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        {/* Границы районов */}
        <GeoJSON data={districts} style={districtStyle} onEachFeature={bindDistrictLabel} />

        {/* Отображение тепловой карты поверх других слоев (pane)*/}
        <Pane
          name="heatmapPane"
          style={{ zIndex: 650 }}
        >
          <HeatmapLayer
            heatmap={heatmap}
            domain={selection}
            visible={visibleLayers.heatmap}
          />
        </Pane>

        {/* Отображение экономических связей */}
        {/* Толщина линий зависит от веса ребра */}
        {/* Цвет линии зависит от домена связи */}
        {/* Если выбран объект, то его связи становятся более заметными, 
            а остальные связи, не относящиеся к нему, становятся прозрачными */}
        {edgesToRender.map((edge) => {

          // Проверяем, относится ли связь к выбранному объекту.
          const isSelectedConnection = connectionsForSelection.some(
            (connection) => connection.id === edge.id
          );

          // Вычисляем толщину линии в зависимости от веса связи
          const edgeWeight = 1 + edge.weight * 5;

          return (
            <Polyline

              // Уникальный ключ для каждой линии связи
              key={edge.id}

              // Координаты уже преобразованы в формат Leaflet: [latitude, longitude].
              positions={edge.positions}

              // Настройки стиля линии связи
              pathOptions={{

                // Цвет связи
                // Если связь относится к выбранному объекту, используем специальный цвет SELECTED_EDGE_COLOR
                // Если связь не относится к выбранному объекту, используем цвет, соответствующий домену связи из DOMAIN_COLORS
                color: isSelectedConnection
                  ? SELECTED_EDGE_COLOR
                  : DOMAIN_COLORS[edge.domain],

                // Увеличиваем толщину выделенных связей
                // Если связь относится к выбранному объекту, увеличиваем толщину линии до 5 пикселей
                weight: isSelectedConnection
                  ? Math.max(edgeWeight, 5)
                  : edgeWeight,

                // При выборе объекта остальные связи становятся прозрачнее
                // 0.8 — стандартная прозрачность для всех связей, когда объект не выбран
                // 0.18 — прозрачность для связей, не относящихся к выбранному объекту
                opacity: hasSelectedConnections  // Если есть выбранный объект с связями (исключает settlement)
                  ? isSelectedConnection
                    ? 1
                    : 0.18
                  : 0.8,
              }}
            >
              {/* Всплывающая подсказка для линии связи (Tooltip) */}
              <Tooltip>
                {/* Отображаем название домена связи и расстояние между объектами */}
                {config.domains.find(
                  (item) => item.id === edge.domain
                )?.label ?? edge.domain}:{" "}
                {edge.distance_km.toFixed(1)} км
              </Tooltip>
            </Polyline>
          );
        })}

        {/* Отображение экономических объектов, их ролей, и выбранных объектов */}
        {(visibleLayers.objects || visibleLayers.roles || selectedSubjectIds.length > 0) &&
          subjects.map((feature) => {
          const props = feature.properties;
          const [longitude, latitude] = feature.geometry.coordinates;
          
          {/* Определение релевантных доменов (выбор пользователя + доступные домены) для текущего объекта */}
          const relevantDomains = availableDomains.filter(
            (domain) =>
              (selection === "all" || selection === domain) &&
              Boolean(props.domains?.[domain]),
          );

          {/* Кольцо роли (спрос/предложение) рисуется вокруг основного круга объекта */}
          {/* При выборе домена "Все" отдельные кольца позволяют показать роли в разных доменах */}
          const roleRings = relevantDomains
            .map((domain) => ({ domain, role: props.domains[domain]?.role }))
            .filter((item) => item.role !== undefined)
            .reverse();

          return (
            <Fragment key={props.id}>

              {/* Отрисовка колец ролей (спрос/предложение) вокруг объекта, если слой ролей включен */}
              {/* Масштабирование колец в зависимости от емкости */}
              {visibleLayers.roles && roleRings.map(({ domain, role }) => {
                const color = roleColor(role);
                const capacity = props.domains[domain]?.capacity ?? 1;

                return (
                  <CircleMarker
                    key={`${props.id}-role-${domain}`}
                    center={[latitude, longitude]}
                    radius={getMarkerRadius(capacity, domain)}
                    interactive={false}
                    pathOptions={{
                      color,
                      weight: 2,
                      fillColor: color,
                      fillOpacity: 0.12,
                      opacity: 0.95,
                    }}
                  />
                );
              })}

              {/* Отрисовка основного круга объекта, если слой объектов включен или объект выбран */}
              {(visibleLayers.objects || selectedSubjectIds.includes(props.id)) && (
                <SubjectShape
                  latitude={latitude}
                  longitude={longitude}
                  kind={props.kind}
                  selected={selectedSubjectIds.includes(props.id)}
                  onSelect={() => handleSubjectSelect(props.id)}
                />
              )}
              
            </Fragment>
          );
        })}
      </MapContainer>

      {/* Легенда карты */}
      <MapLegend
        visibleLayers={visibleLayers}
        selection={selection}
        availableDomains={availableDomains}
        config={config}
        hasSelectedConnections={hasSelectedConnections}
        heatmap={heatmap}
      />

      {/* Топ наиболее популярных объектов притяжения */}
      <TopPlacesPanel
        places={topPlaces}
        scopeLabel={topPlacesScopeLabel}
        domainLabel={topPlacesDomainLabel}
        hasStats={topPlacesStats !== undefined}
        selectedPlaceId={selectedSubjectId}
        availablePlaceIds={availablePlaceIds}
        isDistrictSelected={selectedDistrictId !== null}
        onClearDistrict={() => setSelectedDistrictId(null)}
        onSelectPlace={handleTopPlaceSelect}
      />

      {/* Карточка выбранного объекта */}
      <section className="border-t border-slate-200 bg-white p-4">

        {selectedSubject ? (
          <>
            {/* Заголовок карточки */}
            <div className="mb-4 flex items-center justify-between gap-3">
              <div>
                <h3 className="text-lg font-semibold text-slate-800">
                  {selectedSubject.properties.name}
                </h3>

                <p className="text-sm text-slate-500">
                  {KIND_LABELS[selectedSubject.properties.kind]}
                  {" · "}
                  ID: {selectedSubject.properties.id}
                </p>

                <p className="text-sm text-slate-500">
                  Район: {selectedDistrictName ?? "Не указан"}
                </p>
              </div>

              {/* Информация о связи между двумя выбранными вершинами */}
              {secondSelectedSubject && (
                <div className="mb-4 text-sm">

                  <p className="font-medium text-slate-700">
                    Проверка прямой связи:
                  </p>

                  <p className="mt-1 text-slate-500">
                    {selectedSubject.properties.name}
                    {" ↔ "}
                    {secondSelectedSubject.properties.name}
                  </p>

                  {selectedPairConnections.length > 0 ? (
                    <div className="mt-2 space-y-1">
                      {selectedPairConnections.map((edge) => (
                        <p
                          key={edge.id}
                          className="font-medium text-teal-700"
                        >
                          Прямая связь найдена:{" "}
                          {DOMAIN_LABELS[edge.domain]}
                          {" · "}
                          {edge.distance_km.toFixed(1)} км
                        </p>
                      ))}
                    </div>
                  ) : (
                    <p className="mt-2 text-amber-700">
                      Прямой связи между выбранными вершинами
                      в текущем наборе доменов и радиусов нет.
                    </p>
                  )}

                </div>
              )}

              <button
                type="button"
                onClick={() => setSelectedSubjectIds([])}
                className="rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-600 hover:bg-slate-50"
              >
                Сбросить выбор
              </button>
            </div>

            {/* Основная информация */}
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">

              {/* Ёмкость */}
              <div className="rounded-lg bg-slate-50 p-3">
                <h4 className="mb-3 font-medium text-slate-700">
                  Ёмкость по доменам
                </h4>

                {availableDomains.some(
                  (domain) =>
                    selectedSubject.properties.domains?.[domain]
                ) ? (
                  availableDomains.map((domain) => {
                    const info =
                      selectedSubject.properties.domains?.[domain];

                    if (!info) return null;

                    return (
                      <div
                        key={domain}
                        className="mb-2 flex items-center justify-between gap-2 text-sm"
                      >
                        <div>
                          <span className="text-slate-700">
                            {DOMAIN_LABELS[domain]}
                          </span>

                          <span className="ml-2 text-slate-400">
                            {info.role === "demand"
                              ? "Спрос"
                              : "Предложение"}
                          </span>
                        </div>

                        <span className="font-semibold text-slate-800">
                          {info.capacity.toLocaleString("ru-RU", {
                            maximumFractionDigits: 2,
                          })}{" "}
                          {getCapacityUnit(
                            selectedSubject.properties.kind,
                            domain,
                          )}
                        </span>
                      </div>
                    );
                  })
                ) : (
                  <p className="text-sm text-slate-500">
                    {selectedSubject.properties.kind === "settlement"
                      ? "Населённый пункт служит ориентиром на карте и не участвует в экономических связях."
                      : "Для объекта нет данных о ёмкости в доступных доменах."}
                  </p>
                )}
              </div>

              {/* Количество связей */}
              <div className="rounded-lg bg-slate-50 p-3">
                <h4 className="mb-2 font-medium text-slate-700">
                  Количество связей
                </h4>

                <p className="text-3xl font-bold text-slate-800">
                  {selectedConnections.length}
                </p>

              </div>
            </div>

            {/* Самые сильные связи */}
            <div className="mt-4">
              <h4 className="mb-3 font-medium text-slate-700">
                Самые сильные связи
              </h4>

              {strongestConnections.length > 0 ? (
                <div className="space-y-2">
                  {strongestConnections.map((edge) => {
                    // Определяем тип связи (по отношению к выбранному объекту):
                    // входящая (к выбранному объекту)
                    // или исходящая (от выбранного объекта)
                    const isOutgoing =
                      edge.from_id ===
                      selectedSubject.properties.id;

                    // Определяем ID связанного объекта в зависимости от типа связи
                    const relatedId = isOutgoing
                      ? edge.to_id  // Входящая связь: предложение
                      : edge.from_id;  // Исходящая связь: спрос

                    // Находим связанный объект в данных data.features по его ID
                    // Это нужно для того, чтобы получить его ID и название
                    const relatedSubject = data.features.find(
                      (feature) =>
                        feature.properties.id === relatedId,
                    );

                    // Получаем ID района связанного объекта
                    const relatedDistrictId =
                      relatedSubject?.properties.district_id;

                    // Получаем название района
                    const relatedDistrictName = relatedDistrictId
                      ? districtNameById.get(relatedDistrictId) ?? relatedDistrictId
                      : "Не указан";

                    return (
                      <div
                        key={edge.id}
                        className="flex flex-col justify-between gap-2 rounded-lg border border-slate-200 p-3 sm:flex-row sm:items-center"
                      >
                        <div>
                          <p className="font-medium text-slate-800">
                            {relatedSubject?.properties.name ??
                              relatedId}
                          </p>

                          <p className="text-xs text-slate-500">
                            Район: {relatedDistrictName}
                          </p>

                          <p className="text-xs text-slate-500">
                            {isOutgoing
                              ? "Исходящая связь"
                              : "Входящая связь"}
                            {" · "}
                            {DOMAIN_LABELS[
                              edge.domain
                            ]}
                          </p>
                        </div>

                        <div className="text-sm text-slate-600">
                          <p>
                            Вес:{" "}
                            <strong>
                              {edge.weight.toFixed(2)}
                            </strong>
                            {" "}
                            ({Math.round(
                              edge.weight * 100,
                            )}%)
                          </p>

                          <p>
                            Расстояние:{" "}
                            {edge.distance_km.toFixed(1)}
                            {" км"}
                          </p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="text-sm text-slate-500">
                  У объекта нет связей в текущем наборе данных.
                </p>
              )}
            </div>

            {/* GeoJSON выбранного объекта */}
            <details className="mt-4 rounded-lg border border-slate-200">
              <summary className="cursor-pointer px-3 py-3 text-sm font-medium text-slate-700 hover:bg-slate-50">
                Показать исходный GeoJSON
              </summary>

              <pre className="max-h-80 overflow-auto border-t border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                {JSON.stringify(selectedSubject, null, 2)}
              </pre>
            </details>
          </>
        ) : (
          /* Карточка до выбора объекта */
          <div className="py-5 text-center">
            <h3 className="font-semibold text-slate-700">
              Объект не выбран
            </h3>

            <p className="mt-2 text-sm text-slate-500">
              Нажмите на объект на карте: появятся ёмкость,
              число связей, самые сильные связи и фрагмент
              GeoJSON, из которого он нарисован.
            </p>

              <p className="mt-2 text-sm text-slate-500">
                Выберите второй объект, чтобы проверить наличие
                прямой связи между объектами.
                Повторный клик по второй вершине снимает выбор.
                Выбор еще одного объекта заменяет первый выбранный объект.
              </p>
          </div>
        )}
      </section>


    </div>
  );
}
