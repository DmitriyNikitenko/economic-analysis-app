// Импорты
import { useEffect, useState } from "react";
import { CircleMarker, Polygon, useMap } from "react-leaflet";
import type { LatLng } from "leaflet";  // тип координат Leaflet, содержащий широту и долготу
import type { SubjectProperties } from "../../layers";  // тип объекта из layers.ts, в котором описаны свойства экономических объектов (нам нужен kind)

// Создаем типы для kind и PixelOffset, чтобы использовать их в дальнейшем
// Берём тип свойства kind из SubjectProperties, 
// поэтому SubjectKind автоматически становится объединением четырёх допустимых строк
type SubjectKind = SubjectProperties["kind"];
type PixelOffset = [number, number];  // смещение по X, смещение по Y

const SHAPE_SCALE = 1.5;  // коэффициент масштабирования для фигур

const HEXAGON: PixelOffset[] = [
    [-5, 0],
    [-2.5, -4.33],
    [2.5, -4.33],
    [5, 0],
    [2.5, 4.33],
    [-2.5, 4.33],
];

const SQUARE: PixelOffset[] = [
    [-4, -4],
    [4, -4],
    [4, 4],
    [-4, 4],
];

const TRIANGLE: PixelOffset[] = [
    [0, -5],
    [5, 4],
    [-5, 4],
];

const DIAMOND: PixelOffset[] = [
    [0, -5],
    [5, 0],
    [0, 5],
    [-5, 0],
];

// Задаём геометрию каждой фигуры через координаты её вершин относительно центра объекта
// Record<SubjectKind, PixelOffset[]> означает:
//  для каждого допустимого типа объекта должна быть запись 
// в виде массива смещений вершин фигуры
const SHAPE_OFFSETS: Record<SubjectKind, PixelOffset[]> = {
    settlement: [],
    residence: HEXAGON,

    // Финансовые организации — квадрат
    atm: SQUARE,
    bank_branch: SQUARE,
    financial_office: SQUARE,
    microfinance: SQUARE,

    // Предприятия торговли и услуг — ромб
    food_service: DIAMOND,
    personal_service: DIAMOND,
    shop_food: DIAMOND,
    shop_goods: DIAMOND,
    supermarket: DIAMOND,

    // Работодатели и офисы — треугольник
    industrial_area: TRIANGLE,
    industrial_facility: TRIANGLE,
    office_company: TRIANGLE,
    office_government: TRIANGLE,
    office_nonprofit: TRIANGLE,
    office_other: TRIANGLE,
    office_professional: TRIANGLE,
};

// Интерфейс компонента SubjectShape, который принимает координаты и тип объекта
type SubjectShapeProps = {
    latitude: number;
    longitude: number;
    kind: SubjectKind;
    selected: boolean;
    onSelect: () => void;
};

// React компонент SubjectShape, который рисует фигуру на карте в зависимости от типа объекта
export function SubjectShape({
    latitude,
    longitude,
    kind,
    selected,
    onSelect,
}: SubjectShapeProps) {
    const map = useMap();  // получаем экземпляр карты Leaflet

    // Стили фигур
    // selected — выбран ли объект (true/false)
    // Если объект выбран, то цвет заливки будет ярко-голубым
    const shapeStyle = {
        color: "#ffffff",
        weight: selected ? 3 : 1.5,   // толщина контура в пикселях
        fillColor: selected ? "#00BFFF" : "#457b9d",
        fillOpacity: 1,  // непрозрчность заливки (1 - полностью непрозрачная, 0 - полностью прозрачная)
    };

    // Хранение координат вершин фигуры в состоянии компонента
    //  positions — текущие координаты вершин фигуры
    //  setPositions — функция, которая обновляет эти координаты
    //  useState<LatLng[]>([]) — изначально массив пустой
    const [positions, setPositions] = useState<LatLng[]>([]);

    // В зависимости от типа объекта выбираем нужный массив координат
    const offsets = SHAPE_OFFSETS[kind] ?? DIAMOND;  // если kind не найден, используем ромб по умолчанию

    // Расчёт координат вершин фигуры при изменении масштаба карты или перемещении карты
    useEffect(() => {
        // Функция для обновления координат вершин фигуры
        const updatePositions = () => {
            // Преобразуем широту и долготу объекта в экранные координаты (в пикселях)
            const center = map.latLngToLayerPoint([
                latitude,
                longitude,
            ]);

            // 1. offsets.map() проходит по всем вершинам фигуры
            // 2. ([dx, dy]) получает горизонтальное и вертикальное смещение
            // 3. center.x + dx и center.y + dy вычисляют экранные координаты вершины
            // 4. layerPointToLatLng() преобразует полученные пиксельные координаты обратно в географические (широта, долгота)
            // 5. Результат сохраняется в nextPositions
            const nextPositions: LatLng[] = offsets.map(([dx, dy]) =>
                map.layerPointToLatLng([
                    center.x + dx * SHAPE_SCALE,  // умножаем смещение на коэффициент масштабирования
                    center.y + dy * SHAPE_SCALE,
                ])
            );

            // Обновляем состояние React
            // Компонент SubjectShape перерисуется с новыми координатами
            setPositions(nextPositions);
        };

        // Обновляем координаты вершин фигуры при перемещении и масштабировании карты
        updatePositions();  // рассчитывает координаты вершин фигуры при первом рендере компонента
        map.on("zoomend moveend", updatePositions);  // zoomend — пользователь закончил масштабирование, moveend — пользователь закончил перемещение карты

        // Функция очистки эффекта useEffect
        // Она удаляет обработчик событий карты, когда компонент удаляется или эффект запускается заново
        // Без очистки могут оставаться лишние обработчики, которые будут вызывать обновление уже неактуальных компонентов
        return () => {
            map.off("zoomend moveend", updatePositions);
        };
    // Массив зависимостей
    // useEffect повторно выполнится, если изменится хотя бы одно из значений:
    //  map — экземпляр карты Leaflet
    //  latitude — широта объекта
    //  longitude — долгота объекта
    //  offsets — координаты вершин выбранной фигуры
    }, [map, latitude, longitude, offsets]); 

    // Если объект — населенный пункт, рисуем CircleMarker вместо многоугольника
    if (kind === "settlement") {
        return (
            <CircleMarker
                center={[latitude, longitude]}
                radius={6}
                pathOptions={shapeStyle}
                interactive={true}
                eventHandlers={{
                    click: onSelect,
                }}
            />
        );
    }

    // При первом рендеринге positions ещё пустой
    // Координаты появятся после выполнения useEffect
    // Если координаты вершин ещё не рассчитаны, React ничего не рисует
    if (positions.length === 0) {
        return null;
    }

    // Отрисовка многоугольника с рассчитанными координатами вершин
    return (
        <Polygon
            positions={positions}
            pathOptions={shapeStyle}
            interactive={true}
            eventHandlers={{
                click: onSelect,
            }}
        />
    );
}
