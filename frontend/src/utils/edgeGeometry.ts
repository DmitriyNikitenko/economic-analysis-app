import type {
    Domain,
    EdgeTuple,
    SubjectsData,
} from "../layers";

export type Coordinates = readonly [lon: number, lat: number];

export type RenderEdge = {
    id: string;
    domain: Domain;
    from_id: string;
    to_id: string;
    weight: number;
    distance_km: number;
    positions: [number, number][];
};

// Собираем индекс координат по ID объектов
export function buildCoordinatesById(
    subjects: SubjectsData
): Map<string, Coordinates> {
    const coordinates = new Map<string, Coordinates>();

    for (const feature of subjects.features) {
        if (feature.geometry.type !== "Point") continue;

        const [lon, lat] = feature.geometry.coordinates;

        if (!Number.isFinite(lon) || !Number.isFinite(lat)) continue;

        coordinates.set(feature.properties.id, [lon, lat]);
    }

    return coordinates;
}

// Создаём данные для отображения одного ребра
export function makeRenderableEdge(
    domain: Domain,
    fromId: string,
    tuple: EdgeTuple,
    coordinates: ReadonlyMap<string, Coordinates>
): RenderEdge | null {
    const [toId, weight, distanceKm] = tuple;

    const from = coordinates.get(fromId);
    const to = coordinates.get(toId);

    // Если координаты хотя бы одного объекта не найдены,
    // линию не рисуем
    if (!from || !to) return null;

    return {
        id: `${domain}:${fromId}:${toId}`,
        domain,
        from_id: fromId,
        to_id: toId,
        weight,
        distance_km: distanceKm,

        // GeoJSON: [lon, lat]
        // Leaflet:  [lat, lon]
        positions: [
            [from[1], from[0]],
            [to[1], to[0]],
        ],
    };
  }