# Тепловая карта баланса спроса и предложения
import math
import numpy as np
from scipy.ndimage import gaussian_filter
from backend.economy.models import Subject

METERS_PER_DEGREE = 111_320.0
EPS = 1e-12
KERNEL_TRUNCATE = 4.0  # ядро Гаусса обрезается на 4 сигмах
INTENSITY_PERCENTILE = 95
DEFAULT_RADIUS_KM = 5.0  # радиус домена, если он не передан


def compute_heatmap(
    subjects: list[Subject],
    domains: list[str],
    domain_radii_km: dict[str, float] | None = None,
    *,
    cell_size_m: float = 100.0,
    max_grid_dim: int = 150,
    sigma_ratio: float = 0.03,
    min_sigma_cells: float = 0.75,
    max_sigma_cells: float | None = 3.0,
    min_intensity: float = 0.04,
    intensity_gamma: float = 0.7,
) -> dict:
    # Возвращает сетку и по каждому домену разреженный список ячеек [row, col, balance, intensity]
    if cell_size_m <= 0:
        raise ValueError(f"cell_size_m должен быть > 0, сейчас {cell_size_m}")
    if max_grid_dim < 1:
        raise ValueError(f"max_grid_dim должен быть >= 1, сейчас {max_grid_dim}")
    if sigma_ratio <= 0:
        raise ValueError(f"sigma_ratio должен быть > 0, сейчас {sigma_ratio}")
    if min_sigma_cells <= 0:
        raise ValueError(f"min_sigma_cells должен быть > 0, сейчас {min_sigma_cells}")
    if max_sigma_cells is not None and max_sigma_cells < min_sigma_cells:
        raise ValueError(
            f"max_sigma_cells должен быть >= min_sigma_cells ({min_sigma_cells}), сейчас {max_sigma_cells}"
        )
    if not 0 <= min_intensity < 1:
        raise ValueError(f"min_intensity должен быть в [0, 1), сейчас {min_intensity}")
    if intensity_gamma <= 0:
        raise ValueError(f"intensity_gamma должен быть > 0, сейчас {intensity_gamma}")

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

    # Привязка точек строго к bbox, чтобы сетка бэкенда и наложение на фронтенде совпадали без краевого сдвига
    col_idx = (
        np.minimum(((lons - lon_min) / (lon_max - lon_min) * cols).astype(int), cols - 1)
        if lon_max > lon_min
        else np.zeros(len(points), dtype=int)
    )
    row_idx = (
        np.minimum(((lat_max - lats) / (lat_max - lat_min) * rows).astype(int), rows - 1)
        if lat_max > lat_min
        else np.zeros(len(points), dtype=int)
    )
    flat_idx = (row_idx * cols + col_idx).tolist()

    result = {
        "bbox": [lon_min, lat_min, lon_max, lat_max],
        "cell_size_m": round(step, 3),
        "rows": rows,
        "cols": cols,
        "domains": {},
    }
    for domain in domains:
        sigma_cells = max(min_sigma_cells, radii.get(domain, DEFAULT_RADIUS_KM) * sigma_ratio * 1000 / step)
        if max_sigma_cells is not None:
            sigma_cells = min(sigma_cells, max_sigma_cells)
        result["domains"][domain] = _domain_cells(
            points, domain, flat_idx, rows, cols, sigma_cells, min_intensity, intensity_gamma
        )
    return result


def _empty(domains: list[str], cell_size_m: float) -> dict:
    return {"bbox": [], "cell_size_m": cell_size_m, "rows": 0, "cols": 0, "domains": {d: [] for d in domains}}


def _domain_cells(
    points: list[Subject],
    domain: str,
    flat_idx: list[int],
    rows: int,
    cols: int,
    sigma_cells: float,
    min_intensity: float,
    intensity_gamma: float,
) -> list[list]:
    # 1. Суммы ёмкостей спроса и предложения по ячейкам
    demand = np.zeros(rows * cols)
    supply = np.zeros(rows * cols)
    for s, idx in zip(points, flat_idx):
        for c in s.capacities:
            if c.domain != domain or c.capacity <= 0:
                continue
            if c.role == "demand":
                demand[idx] += c.capacity
            elif c.role == "supply":
                supply[idx] += c.capacity

    # 2. Нормировка до сглаживания (исключает перекос из-за обрезки массы на границах bbox)
    d_sum = demand.sum()
    s_sum = supply.sum()
    if d_sum == 0.0 and s_sum == 0.0:
        return []
    if d_sum > 0.0:
        demand /= d_sum
    if s_sum > 0.0:
        supply /= s_sum

    # 3. Гауссово сглаживание
    demand = gaussian_filter(demand.reshape(rows, cols), sigma_cells, mode="constant", truncate=KERNEL_TRUNCATE)
    supply = gaussian_filter(supply.reshape(rows, cols), sigma_cells, mode="constant", truncate=KERNEL_TRUNCATE)

    # 4. Баланс
    raw = supply + demand
    nonzero = raw[raw > 0]
    if nonzero.size == 0:
        return []
    balance = (supply - demand) / (raw + EPS)

    # 5. Интенсивность (с мягким гамма-сжатием для читаемости периферийных кластеров)
    linear_intensity = np.minimum(1.0, raw / np.percentile(nonzero, INTENSITY_PERCENTILE))
    intensity = np.power(linear_intensity, intensity_gamma) if intensity_gamma != 1.0 else linear_intensity

    # 6. Разреженный вывод (отсечка по линейной интенсивности гарантирует intensity >= min_intensity при gamma <= 1)
    keep = (linear_intensity > 0) & (linear_intensity >= min_intensity)
    rows_idx, cols_idx = np.nonzero(keep)
    cells = []
    for r, c, b, i in zip(rows_idx.tolist(), cols_idx.tolist(), balance[keep].tolist(), intensity[keep].tolist()):
        i = round(i, 3)
        if i > 0:
            cells.append([r, c, round(b, 3) + 0.0, i])
    return cells
