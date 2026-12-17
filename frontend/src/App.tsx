// Загружает данные, хранит настройки интерфейса, обрабатывает действия пользователя и передаёт данные компоненту MapView, который отображает карту

// Импорт библиотек и компонентов 
import { useEffect, useMemo, useState } from "react";
import MapView from "./components/map_view/MapView";
import { fetchJson, fetchJsonOptional } from "./api/fetchJson";
import RadiusControl from "./components/RadiusControl";
import AnalyticsChart from "./components/AnalyticsChart";

// Импорт типов и функций из layers.ts 
/* Они нужны, чтобы использовать настройки слоёв,
   определять доступные экономические направления
   и проверять типы загружаемых данных */
import {
  DEFAULT_CONFIG,
  getAvailableDomains,
  getInitialVisibleLayers,
  type Domain,
  type DomainSelection,
  type LayerConfig,
  type LayerId,
  type SubjectsData,
  type EdgesData,
  type DistrictsData,
  type MetricsData,
  type HeatmapData,
} from "./layers";

// Типы данных приложения
type AppData = {
  subjects: SubjectsData;
  edges: EdgesData;
  districts: DistrictsData;
  metrics: MetricsData;
  heatmap: HeatmapData | null;   /* Тепловая карта может отсутствовать или сетка пустая*/
};

// Главный компонент приложения
export default function App() {
  /*
  Храним состояние приложения: 
    данные (загруженные объекты, связи и границы районов) (data),
    настройки слоёв и радиусов (config), 
    видимость слоёв (visibleLayers), 
    выбранный домен (selection), 
    состояние загрузки и ошибки (loading, error).
  */

  // useState для хранения состояния приложения
  const [data, setData] = useState<AppData | null>(null);
  const [config, setConfig] = useState<LayerConfig>(DEFAULT_CONFIG);
  const [visibleLayers, setVisibleLayers] = useState<Record<LayerId, boolean>>(
    () => getInitialVisibleLayers(DEFAULT_CONFIG),
  );
  const [selection, setSelection] = useState<DomainSelection>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Текущие радиусы, выбранные пользователем
  // Максимальные радиусы хранятся в config
  const [radiusValues, setRadiusValues] = useState<
    Partial<Record<Domain, number>>
  >({});

  // useEffect для загрузки данных при монтировании компонента
  // Загружаем геоданные и конфиг параллельно при открытии страницы
  useEffect(() => {
    let cancelled = false;

    async function loadData() {
      try {
        // Promise.all() параллельно (одновременно) загружает все файлы
        const [subjects, edges, districts, loadedConfig, metrics, loadedHeatmap] = await Promise.all([
          fetchJson<SubjectsData>("/data/subjects.geojson"),
          fetchJson<EdgesData>("/data/edges.json"),
          fetchJson<DistrictsData>("/data/districts.geojson"),
          fetchJson<LayerConfig>("/data/layers.config.json"),
          fetchJson<MetricsData>("/data/metrics.json"),
          fetchJsonOptional<HeatmapData>("/data/heatmap.json"),  /* Тепловая карта может отсутствовать: null */
        ]);

        // Проверяем, содержит ли тепловая карта корректную непустую сетку
        const heatmap =
          loadedHeatmap &&
          loadedHeatmap.rows > 0 &&
          loadedHeatmap.cols > 0 &&
          loadedHeatmap.bbox.length === 4
            ? loadedHeatmap
            : null;

        /* Когда файлы загружены, приложение:
            1) Проверяет, какие экономические направления действительно представлены в данных
            2) Сохраняет загруженные геоданные 
            3) Применяет конфигурацию из JSON 
            4) Устанавливает видимость слоёв по умолчанию из конфигурации
            5) Выбирает начальный домен
        */
        if (cancelled) return;

        const domains = getAvailableDomains(subjects, edges, loadedConfig);
        setData({ subjects, edges, districts, metrics, heatmap });
        setConfig(loadedConfig);

        // Начальные значения радиусов каждого домена равны максимумам из конфигурации
        setRadiusValues(
          Object.fromEntries(
            loadedConfig.domains.map((domain) => [
              domain.id,
              domain.radius_km,
            ])
          ) as Record<Domain, number>
        );

        setVisibleLayers(getInitialVisibleLayers(loadedConfig));
        setSelection(
          loadedConfig.show_all_domains_option || domains.length === 0
            ? "all"
            : (domains[0] ?? "all"),
        );
      
      // Если загрузка данных не удалась, сохраняем сообщение об ошибке в error
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Неизвестная ошибка загрузки данных.");
        }
      // В любом случае завершаем состояние загрузки
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void loadData();
    return () => {
      cancelled = true;
    };
  }, []);

  // Получение доступных экономических доменов из загруженных данных и конфигурации
  const availableDomains = useMemo<Domain[]>(() => {
    if (!data) return [];
    return getAvailableDomains(data.subjects, data.edges, config);
  }, [data, config]);

  // Домены, включённые в region.yaml и layers.config.json
  const enabledDomains = config.domains.filter(
    (domain) => domain.enabled,
  );

  // Создает копию конфигурации слоёв, где радиусы доменов заменены 
  // на текущие значения из состояния radiusValues
  const activeConfig = useMemo<LayerConfig>(() => ({
    ...config,
    domains: config.domains.map((domain) => ({
      ...domain,
      radius_km: radiusValues[domain.id] ?? domain.radius_km,
    })),
  }), [config, radiusValues]);

  // Функции изменения настроек
  //
  // Переключение слоев
  function toggleLayer(layerId: LayerId, enabled: boolean) {
    setVisibleLayers((current) => ({ ...current, [layerId]: enabled }));
  }

  // Изменение радиуса досягаемости для выбранного домена
  function updateRadius(domainId: Domain, radiusKm: number) {
    // Находим домен в конфигурации по его идентификатору
    const domain = config.domains.find(
      (item) => item.id === domainId
    );

    // Если домен не найден или радиус некорректен, выходим из функции
    if (!domain || !Number.isFinite(radiusKm)) return;

    // Нормализуем радиус: округляем до ближайшего 0.5 км и ограничиваем максимальным радиусом из конфигурации
    const roundedRadius = Math.round(radiusKm * 2) / 2;
    const normalizedRadius = Math.min(domain.radius_km, Math.max(0, roundedRadius));

    // Обновляем состояние радиусов досягаемости для выбранного домена
    setRadiusValues((current) => ({
      ...current,
      [domainId]: normalizedRadius,
    }));
  }


  /* Проверки перед отображением интерфейса: 
      если данные ещё загружаются, показываем сообщение о загрузке; 
      если произошла ошибка, показываем сообщение об ошибке; 
      если данных нет, показываем сообщение об отсутствии данных
  */
  if (loading) return <p className="p-4">Загрузка карты и графа…</p>;
  if (error) return <p className="p-4" role="alert">Ошибка: {error}</p>;
  if (!data) return <p className="p-4">Данные отсутствуют.</p>;

  // Проверяем, есть ли данные для выбранного домена
  const selectedDomainHasData = selection === "all" || availableDomains.includes(selection);

  // Отображение интерфейса приложения
  return (
    <main className="mx-auto flex max-w-7xl flex-col gap-6 p-4">
      <header>
        <h1 className="text-2xl font-semibold">Экономическая активность — {data.metrics.region.name ?? "Регион"}</h1>
      </header>

      {/* Настройки отображения графа: слои, домен и радиус досягаемости связей */}
      <section aria-labelledby="layer-controls-heading" className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 id="layer-controls-heading" className="mb-3 text-lg font-semibold">Настройки отображения графа</h2>

        <fieldset className="mb-5">
          <legend className="mb-2 font-medium">Домен</legend>
          <div className="flex flex-wrap gap-2" role="group" aria-label="Выбор экономического домена">
            {/* Выбор экономического домена */}
            {config.show_all_domains_option && (
              <button
                type="button"
                aria-pressed={selection === "all"}
                onClick={() => setSelection("all")}
                className={`rounded-lg border px-3 py-2 text-sm font-medium transition ${selection === "all" ? "border-sky-800 bg-sky-800 text-white" : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"}`}
              >
                Все
              </button>
            )}
  
            {/* Кнопки выбора домена */}
            {enabledDomains.map((domain) => {
              const hasData = availableDomains.includes(domain.id);
              const active = selection === domain.id;
              return (
                <button
                  key={domain.id}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setSelection(domain.id)}
                  className={`rounded-lg border px-3 py-2 text-sm font-medium transition ${active ? "border-sky-800 bg-sky-800 text-white" : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"}`}
                >
                  {domain.label}
                  {!hasData && <span className={`ml-2 text-xs ${active ? "text-sky-100" : "text-slate-400"}`}>(нет данных)</span>}
                </button>
              );
            })}
          </div>

          {/* Сообщение о том, что для выбранного домена нет данных */}
          {/* Оно появляется, когда выбранное направление отсутствует среди доступных доменов */}
          {!selectedDomainHasData && (
            <p className="mt-2 text-sm text-amber-800">
              Для домена «{enabledDomains.find((domain) => domain.id === selection)?.label ?? selection}» пока нет данных.
            </p>
          )}
        </fieldset>

        <fieldset className="mb-5">
          <legend className="mb-2 font-medium">Слои</legend>
          <div className="flex flex-wrap gap-x-5 gap-y-2">
            {/* Переключатели видимости слоёв: объекты, роли и рёбра */}
            {config.layers.map((layer) => (
              <label key={layer.id} className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={visibleLayers[layer.id]}
                  onChange={(event) => toggleLayer(layer.id, event.target.checked)}
                  className="accent-sky-700"
                />
                {layer.label}
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend className="mb-2 font-medium">Радиус досягаемости связей</legend>
          {/* Настройки радиуса */}
          <div className="grid gap-3 md:grid-cols-3">
            {enabledDomains.map((domain) => (
              <RadiusControl 
                key={domain.id} 
                domain={domain} 
                radius={radiusValues[domain.id] ?? domain.radius_km}
                onChange={updateRadius}
                />
            ))}
          </div>
        </fieldset>
        
      </section>

      {/* Отображение карты через MapView */}
      <section aria-labelledby="map-heading">
        <h2 id="map-heading" className="mb-2 text-xl font-semibold">Карта районов</h2>
        <MapView
          data={data.subjects}  /* Экономические объекты */
          edges={data.edges}  /* Связи между объектами */
          districts={data.districts}  /* Границы районов */
          metrics={data.metrics}  /* Статистика по районам */
          heatmap={data.heatmap}  /* Тепловая карта (может быть null) */
          config={activeConfig}  /*Настройки доменов и радиусов */
          visibleLayers={visibleLayers}  /* Какие слои отображать */
          selection={selection}  /* Выбранный домен */
          availableDomains={availableDomains}  /* Домены, для которых есть данные для отображения */
        />
      </section>

      {/* Аналитика по районам */}
      <AnalyticsChart
        metrics={data.metrics}  /* Статистика по районам */
        selection={selection}  /* Выбранный домен */
        config={config}  /* Настройки доменов и радиусов */
      />
      
    </main>
  );
}
