# Диагностический вывод по сырому GeoJSON
import json

from backend.loader import inspect_data


def write_data(tmp_path, data):
    path = tmp_path / "osm_sample.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_main_prints_counts_by_type_and_tag(tmp_path, monkeypatch, capsys):
    data = {
        "features": [
            {
                "properties": {"osm_type": "node", "osm_id": 1, "amenity": "bank"},
                "geometry": {"type": "Point"},
            },
            {
                "properties": {"osm_type": "way", "osm_id": 2, "shop": "bakery"},
                "geometry": {"type": "Polygon"},
            },
            {"properties": {}, "geometry": {}},
        ]
    }
    monkeypatch.setattr(inspect_data, "PATH", write_data(tmp_path, data))

    inspect_data.main()

    output = capsys.readouterr().out
    assert "Всего объектов: 3" in output
    assert "'node': 1" in output
    assert "'way': 1" in output
    assert "'unknown': 1" in output
    assert "'Point': 1" in output
    assert "'Polygon': 1" in output
    assert "amenity=bank: 1" in output
    assert "shop=bakery: 1" in output


def test_main_handles_missing_features(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(inspect_data, "PATH", write_data(tmp_path, {}))

    inspect_data.main()

    assert "Всего объектов: 0" in capsys.readouterr().out
