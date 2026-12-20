import csv
import json
from pathlib import Path
from typing import Any

from openpyxl import Workbook


def _flatten_value(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def _load_edges(edges_path: Path) -> list[dict[str, Any]]:
    raw = json.loads(edges_path.read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []

    if isinstance(raw, dict):
        for domain, adjacency in raw.items():
            if not isinstance(adjacency, dict):
                continue
            for from_id, targets in adjacency.items():
                if not isinstance(targets, list):
                    continue
                for item in targets:
                    if isinstance(item, list) and len(item) >= 3:
                        rows.append({
                            "domain": domain,
                            "from_id": from_id,
                            "to_id": item[0],
                            "weight": item[1],
                            "distance_km": item[2],
                        })
                    elif isinstance(item, dict):
                        row = {"domain": domain, "from_id": from_id}
                        row.update({k: _flatten_value(v) for k, v in item.items()})
                        rows.append(row)
    elif isinstance(raw, list):
        rows = [{k: _flatten_value(v) for k, v in row.items()} for row in raw]

    return rows


def _load_subjects(subjects_path: Path) -> list[dict[str, Any]]:
    geojson = json.loads(subjects_path.read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []

    for feat in geojson.get("features", []):
        props = feat.get("properties") or {}
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        row: dict[str, Any] = {}
        if "id" in feat and "id" not in props:
            row["id"] = feat["id"]
        if len(coords) >= 2 and isinstance(coords[0], (int, float)):
            row["lon"] = coords[0]
            row["lat"] = coords[1]
        for k, v in props.items():
            row[k] = _flatten_value(v)
        rows.append(row)

    return rows


def _collect_headers(rows: list[dict[str, Any]]) -> list[str]:
    headers: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                headers.append(key)
    return headers


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    headers = _collect_headers(rows)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def _write_xlsx(path: Path, sheets: dict[str, list[dict[str, Any]]]) -> None:
    wb = Workbook(write_only=True)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title=title)
        headers = _collect_headers(rows)
        if headers:
            ws.append(headers)
            for row in rows:
                ws.append([row.get(h, "") for h in headers])
    wb.save(path)


def export_tabular(data_dir: Path, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    edges = _load_edges(data_dir / "edges.json")
    subjects = _load_subjects(data_dir / "subjects.geojson")

    _write_csv(output_dir / "edges.csv", edges)
    _write_csv(output_dir / "subjects.csv", subjects)
    _write_xlsx(output_dir / "graph.xlsx", {"edges": edges, "subjects": subjects})

    print(f"Exported {len(edges)} edges and {len(subjects)} subjects to {output_dir}")


if __name__ == "__main__":
    from backend.config import get_config

    cfg = get_config()
    export_tabular(
        data_dir=cfg.paths.frontend_data,
        output_dir=cfg.paths.db.parent / "exports",
    )
