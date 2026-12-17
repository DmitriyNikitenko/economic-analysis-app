/**
 * Легенда карты:
 * - типы экономических объектов;
 * - спрос и предложение;
 * - экономические связи;
 * - раскраска районов по средней степени узлов.
 */

import type {
    Domain,
    DomainSelection,
    HeatmapData,
    LayerConfig,
    LayerId,
} from "../../layers";

import { DOMAIN_COLORS } from "../../layers";

import {
    DISTRICT_DEGREE_COLORS,
    NO_DATA_COLOR,
    SELECTED_EDGE_COLOR,
} from "../../utils/mapStyles";

// Параметры компонента
type Props = {
    visibleLayers: Record<LayerId, boolean>;
    selection: DomainSelection;
    availableDomains: Domain[];
    config: LayerConfig;
    hasSelectedConnections: boolean;
    heatmap: HeatmapData | null;
};


// Проверяем корректность общей сетки тепловой карты
function isValidHeatmapGrid(heatmap: HeatmapData | null): boolean {
    if (
        !heatmap ||
        heatmap.rows <= 0 ||
        heatmap.cols <= 0 ||
        heatmap.bbox.length !== 4
    ) {
        return false;
    }

    const [minLon, minLat, maxLon, maxLat] = heatmap.bbox;

    return (
        [minLon, minLat, maxLon, maxLat].every(Number.isFinite) &&
        maxLon > minLon &&
        maxLat > minLat
    );
}

// Проверяем, есть ли хотя бы одна корректная ячейка
// для выбранного экономического домена
function hasRenderableCells(
    heatmap: HeatmapData | null,
    selection: DomainSelection,
): boolean {
    if (
        !isValidHeatmapGrid(heatmap) ||
        selection === "all" ||
        !heatmap
    ) {
        return false;
    }

    const cells = heatmap.domains[selection] ?? [];

    return cells.some(([row, col, balance, intensity]) =>
        Number.isInteger(row) &&
        Number.isInteger(col) &&
        row >= 0 &&
        row < heatmap.rows &&
        col >= 0 &&
        col < heatmap.cols &&
        Number.isFinite(balance) &&
        Number.isFinite(intensity) &&
        intensity > 0 &&
        intensity <= 1
    );
}


// Компонент легенды карты
export default function MapLegend({
    visibleLayers,
    selection,
    availableDomains,
    config,
    hasSelectedConnections,
    heatmap
}: Props) {
    
    // Получаем название выбранного домена
    const selectedDomainLabel =
        selection === "all"
            ? "Все домены"
            : config.domains.find(
                (domain) => domain.id === selection,
            )?.label ?? selection;

    // Нужно ли показывать цветовую шкалу тепловой карты?
    const showHeatmapLegend =
        visibleLayers.heatmap &&
        hasRenderableCells(heatmap, selection);

    // Нужно ли показывать подсказку о выборе домена?
    const showHeatmapHint =
        visibleLayers.heatmap &&
        selection === "all" &&
                isValidHeatmapGrid(heatmap);

    return (
        <>
            {/* Легенда карты */}
            <div className="flex flex-wrap gap-x-4 gap-y-1 border-t border-slate-200 bg-white p-3 text-sm text-slate-600">
                {/* Типы экономических объектов */}
                {visibleLayers.objects && (
                    <>
                        <span>
                            <span style={{ color: "#457b9d" }}>●</span>{" "}
                            Населенный пункт
                        </span>

                        <span>
                            <span style={{ color: "#457b9d" }}>⬣</span>{" "}
                            Жилое здание
                        </span>

                        <span>
                            <span style={{ color: "#457b9d" }}>■</span>{" "}
                            Финансовая организация
                        </span>

                        <span>
                            <span style={{ color: "#457b9d" }}>▲</span>{" "}
                            Работодатель / офис
                        </span>

                        <span>
                            <span style={{ color: "#457b9d" }}>◆</span>{" "}
                            Магазин / торговля / услуги
                        </span>
                    </>
                )}

                {/* Спрос и предложение */}
                {visibleLayers.roles && (
                    <>
                        <span>
                            <span style={{ color: "#e45756" }}>⭘</span>{" "}
                            Спрос
                        </span>

                        <span>
                            <span style={{ color: "#2a9d8f" }}>⭘</span>{" "}
                            Предложение
                        </span>
                    </>
                )}

                {/* Экономические связи */}
                {visibleLayers.edges && (
                    <>
                        {availableDomains.map((domain) => {
                            const label =
                                config.domains.find(
                                    (item) => item.id === domain,
                                )?.label ?? domain;

                            return (
                                <span
                                    key={domain}
                                    className="inline-flex items-center gap-2"
                                >
                                    <span
                                        className="inline-block w-7"
                                        style={{
                                            borderTop: `3px solid ${DOMAIN_COLORS[domain]}`,
                                        }}
                                    />
                                    {label}
                                </span>
                            );
                        })}

                        <span className="inline-flex items-center gap-2">
                            Размер круга: ёмкость
                        </span>

                        <span className="inline-flex items-center gap-2">
                            Толщина линии: вес связи
                        </span>
                    </>
                )}

                {/* Если выбран объект, показываем легенду для связей выбранного объекта */}
                {hasSelectedConnections && (
                    <span className="inline-flex items-center gap-2">
                        <span
                            className="inline-block w-7"
                            style={{
                                borderTop: `3px solid ${SELECTED_EDGE_COLOR}`,
                            }}
                        />
                        Связи выбранного объекта
                    </span>
                )}

            </div>

            {/* Подсказка, если выбран режим всех доменов */}
            {showHeatmapHint && (
                <div className="border-t border-slate-200 bg-white px-3 py-2 text-sm text-slate-500">
                    Выберите конкретный домен, чтобы отобразить тепловую карту.
                </div>
            )}

            {/* Легенда тепловой карты */}
            {showHeatmapLegend && (
                <div className="flex w-full flex-wrap items-center gap-x-4 gap-y-2 border-t border-slate-200 bg-white px-3 py-3">

                    {/* Название легенды */}
                    <div className="w-full">
                        <p className="font-medium text-slate-700">
                            Тепловая карта
                        </p>

                        <p className="text-xs text-slate-500">
                            Домен: {selectedDomainLabel}
                        </p>
                    </div>

                    {/* Цветовая шкала тепловой карты */}
                    <div className="flex w-full max-w-md flex-col gap-1">

                        {/* Подписи над градиентом */}
                        <div className="flex justify-between text-xs text-slate-500">
                            <span>Дефицит предложения</span>
                            <span>Баланс</span>
                            <span>Избыток предложения</span>
                        </div>

                        {/* Градиент */}
                        <div
                            className="h-4 w-full rounded border border-slate-300"
                            style={{
                                background:
                                    "linear-gradient(to right, rgb(126, 34, 206), rgb(248, 250, 252), rgb(220, 38, 38))",
                            }}
                        />
                    </div>

                </div>
            )}

            {/* Легенда раскраски районов по средней степени */}
            {visibleLayers.district_degree && (
                <div className="flex w-full flex-wrap items-center gap-x-3 gap-y-2 border-t border-slate-200 bg-white px-3 py-3">
                    <div className="w-full">
                        <p className="font-medium text-slate-700">
                            Среднее число связей на один узел
                        </p>

                        <p className="text-xs text-slate-500">
                            Домен: {selectedDomainLabel}
                        </p>
                    </div>

                    <span className="text-xs text-slate-500">
                        Меньше
                    </span>

                    {DISTRICT_DEGREE_COLORS.map((color) => (
                        <span
                            key={color}
                            className="inline-block h-5 w-5 rounded-sm border border-slate-300"
                            style={{ backgroundColor: color }}
                        />
                    ))}

                    <span className="text-xs text-slate-500">
                        Больше
                    </span>

                    <span className="ml-2 inline-flex items-center gap-1 text-xs text-slate-500">
                        <span
                            className="inline-block h-4 w-4 rounded-sm border border-slate-300"
                            style={{ backgroundColor: NO_DATA_COLOR }}
                        />
                        Мало данных / нет данных
                    </span>
                </div>
            )}
        </>
    );
}