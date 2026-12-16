# Тепловая карта баланса спроса и предложения
import math
import numpy as np
from scipy.ndimage import gaussian_filter1d
from backend.economy.models import Subject

METERS_PER_DEGREE = 111_320.0
EPS = 1e-12
KERNEL_TRUNCATE = 3.0  # ядро Гаусса обрезается на 3 сигмах
INTENSITY_PERCENTILE = 95
DEFAULT_RADIUS_KM = 5.0  # радиус домена, если он не передан


def compute_heatmap(
    subjects: list[Subject],
    domains: list[str],
    domain_radii_km: dict[str, float] | None = None,
    *,
    cell_size_m: float = 100.0,
    max_grid_dim: int = 150,
    sigma_ratio: float = 0.15,
    min_intensity: float = 0.02,
) -> dict:
    # Возвращает сетку и по каждому домену разреженный список ячеек [row, col, balance, intensity]
    if cell_size_m <= 0:
        raise ValueError(f"cell_size_m должен быть > 0, сейчас {cell_size_m}")
    if max_grid_dim < 1:
        raise ValueError(f"max_grid_dim должен быть >= 1, сейчас {max_grid_dim}")
    if sigma_ratio <= 0:
        raise ValueError(f"sigma_ratio должен быть > 0, сейчас {sigma_ratio}")
    if not 0 <= min_intensity < 1:
        raise ValueError(f"min_intensity должен быть в [0, 1), сейчас {min_intensity}")

    radii = domain_radii_km or {}
    points = [s for s in subjects if any(c.domain in domains and c.capacity > 0 for c in s.capacities)]
    if not points:
        return _empty(domains, cell_size_m)

    lons = np.array([s.lon for s in points])
    lats = np.array([s.lat for s in points])
    lon_min, lon_max = float(lons.min()), float(lons.max())
    lat_min, lat_max = float(lats.min()), float(lats.max())

    lon_scale = METERS_PER_DEGREE * math.cos(math.radians((lat_min + lat_max) / 2))
    width_m = (lon_max - lon_min) * lon_scale
    height_m = (lat_max - lat_min) * METERS_PER_DEGREE

    step = max(cell_size_m, max(width_m, height_m) / max_grid_dim)
    cols = max(1, math.ceil(width_m / step))
    rows = max(1, math.ceil(height_m / step))

    # Ячейка точки: строки идут с севера на юг, столбцы с запада на восток. Крайняя точка уходит в последнюю ячейку
    col_idx = np.minimum(((lons - lon_min) * lon_scale / step).astype(int), cols - 1)
    row_idx = np.minimum(((lat_max - lats) * METERS_PER_DEGREE / step).astype(int), rows - 1)
    cell_of = {s.id: row * cols + col for s, row, col in zip(points, row_idx.tolist(), col_idx.tolist())}

    result = {
        "bbox": [lon_min, lat_min, lon_max, lat_max],
        "cell_size_m": round(step, 3),
        "rows": rows,
        "cols": cols,
        "domains": {},
    }
    for domain in domains:
        sigma_cells = radii.get(domain, DEFAULT_RADIUS_KM) * sigma_ratio * 1000 / step
        result["domains"][domain] = _domain_cells(points, domain, cell_of, rows, cols, sigma_cells, min_intensity)
    return result


def _empty(domains: list[str], cell_size_m: float) -> dict:
    return {"bbox": [], "cell_size_m": cell_size_m, "rows": 0, "cols": 0, "domains": {d: [] for d in domains}}


def _domain_cells(
    points: list[Subject],
    domain: str,
    cell_of: dict[str, int],
    rows: int,
    cols: int,
    sigma_cells: float,
    min_intensity: float,
) -> list[list]:
    # 1. cуммы ёмкостей спроса и предложения по ячейкам
    demand = np.zeros(rows * cols)
    supply = np.zeros(rows * cols)
    for s in points:
        for c in s.capacities:
            if c.domain != domain or c.capacity <= 0:
                continue
            if c.role == "demand":
                demand[cell_of[s.id]] += c.capacity
            elif c.role == "supply":
                supply[cell_of[s.id]] += c.capacity

    # 2. гауссово сглаживание
    demand = _smooth(demand.reshape(rows, cols), sigma_cells)
    supply = _smooth(supply.reshape(rows, cols), sigma_cells)

	 # 3. Нормировка
    demand = demand / (demand.sum() + EPS)
    supply = supply / (supply.sum() + EPS)

    # 4. Баланс
    balance = (supply - demand) / (supply + demand + EPS)

    # 5. Интенсивность
    raw = supply + demand
    nonzero = raw[raw > 0]
    if nonzero.size == 0:
        return []
    intensity = np.minimum(1.0, raw / np.percentile(nonzero, INTENSITY_PERCENTILE))

    # 6. разреженный вывод
    keep = (intensity > 0) & (intensity >= min_intensity)
    rows_idx, cols_idx = np.nonzero(keep)
    cells = []
    for r, c, b, i in zip(rows_idx.tolist(), cols_idx.tolist(), balance[keep].tolist(), intensity[keep].tolist()):
        i = round(i, 3)
        if i > 0:
            cells.append([r, c, round(b, 3), i])
    return cells


def _smooth(grid: np.ndarray, sigma_cells: float) -> np.ndarray:
    smoothed = gaussian_filter1d(grid, sigma_cells, axis=0, mode="constant", truncate=KERNEL_TRUNCATE)
    return gaussian_filter1d(smoothed, sigma_cells, axis=1, mode="constant", truncate=KERNEL_TRUNCATE)