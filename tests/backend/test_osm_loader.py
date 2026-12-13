# Загрузчик Overpass/osmnx: объекты, районы и сохранение GeoJSON
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from shapely.geometry import LineString, Point, Polygon, mapping

from backend.loader import osm_loader


def square(minx=0.0, miny=0.0, maxx=1.0, maxy=1.0):
    return Polygon(
        [(minx, miny), (maxx, miny), (maxx, maxy), (minx, maxy), (minx, miny)]
    )


def loader_config(**overrides):
    defaults = dict(
        region_id="test-region",
        region_name="Тестовый регион",
        test_bbox=(1.0, 2.0, 3.0, 4.0),
        place="Тестовое место",
        paths=SimpleNamespace(
            raw=Path("data/raw.json"),
            districts=Path("data/districts.json"),
        ),
    )
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def frame(rows):
    index = pd.MultiIndex.from_tuples(
        [(osm_type, osm_id) for osm_type, osm_id, _ in rows],
        names=["osm_type", "osm_id"],
    )
    return pd.DataFrame([data for _, _, data in rows], index=index)


def patch_osm(monkeypatch, *, bbox_frame=None, place_frame=None):
    calls = {"bbox": [], "place": []}

    def features_from_bbox(bbox, tags):
        calls["bbox"].append((bbox, tags))
        return bbox_frame if bbox_frame is not None else frame([])

    def features_from_place(place, tags):
        calls["place"].append((place, tags))
        return place_frame if place_frame is not None else frame([])

    monkeypatch.setattr(osm_loader.ox.features, "features_from_bbox", features_from_bbox)
    monkeypatch.setattr(osm_loader.ox.features, "features_from_place", features_from_place)
    return calls


# get_data: выбор источника

def test_get_data_uses_test_bbox_by_default(monkeypatch):
    calls = patch_osm(monkeypatch)
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    osm_loader.get_data()

    assert calls["bbox"][0][0] == (1.0, 2.0, 3.0, 4.0)
    assert calls["place"] == []


def test_get_data_uses_place_when_bbox_is_missing(monkeypatch):
    calls = patch_osm(monkeypatch)
    monkeypatch.setattr(
        osm_loader,
        "get_config",
        lambda: loader_config(test_bbox=None),
    )

    osm_loader.get_data()

    assert calls["place"][0][0] == "Тестовое место"
    assert calls["bbox"] == []


def test_get_data_full_region_overrides_bbox(monkeypatch):
    calls = patch_osm(monkeypatch)
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    osm_loader.get_data(full_region=True)

    assert calls["place"][0][0] == "Тестовое место"
    assert calls["bbox"] == []


def test_get_data_requires_place_for_full_region(monkeypatch):
    patch_osm(monkeypatch)
    monkeypatch.setattr(
        osm_loader,
        "get_config",
        lambda: loader_config(test_bbox=None, place=None),
    )

    with pytest.raises(ValueError, match="region.place"):
        osm_loader.get_data()


def test_get_data_requires_place_when_full_region_requested(monkeypatch):
    patch_osm(monkeypatch)
    monkeypatch.setattr(
        osm_loader,
        "get_config",
        lambda: loader_config(place=""),
    )

    with pytest.raises(ValueError, match="region.place"):
        osm_loader.get_data(full_region=True)


def test_get_data_passes_osm_tags(monkeypatch):
    calls = patch_osm(monkeypatch)
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    osm_loader.get_data()

    tags = calls["bbox"][0][1]
    assert tags["amenity"][:2] == ["bank", "atm"]
    assert tags["office"] is True


# get_data: преобразование строк

def test_get_data_builds_features_from_rows(monkeypatch):
    rows = [
        (
            "node",
            1,
            {
                "geometry": Point(1.5, 2.5),
                "amenity": "bank",
                "name": "Bank",
                "name:ru": "Банк",
                "name:de": "Bank DE",
            },
        ),
        (
            "way",
            2,
            {
                "geometry": square(),
                "shop": "bakery",
            },
        ),
    ]
    patch_osm(monkeypatch, bbox_frame=frame(rows))
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    data = osm_loader.get_data()

    assert data["type"] == "FeatureCollection"
    assert len(data["features"]) == 2
    first, second = data["features"]

    assert first["type"] == "Feature"
    assert first["id"] == "node/1"
    assert first["properties"] == {
        "osm_type": "node",
        "osm_id": 1,
        "region": "test-region",
        "tags": {"amenity": "bank", "name": "Bank", "name:ru": "Банк"},
    }
    assert first["geometry"] == mapping(Point(1.5, 2.5))

    assert second["id"] == "way/2"
    assert second["properties"]["osm_type"] == "way"
    assert second["properties"]["tags"] == {"shop": "bakery"}
    assert second["geometry"]["type"] == "Polygon"


def test_get_data_keeps_none_geometry(monkeypatch):
    rows = [("node", 3, {"geometry": None, "amenity": "atm"})]
    patch_osm(monkeypatch, bbox_frame=frame(rows))
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    data = osm_loader.get_data()

    assert data["features"][0]["geometry"] is None


def test_get_data_region_argument_overrides_config(monkeypatch):
    rows = [("node", 1, {"geometry": Point(1, 2), "amenity": "bank"})]
    patch_osm(monkeypatch, bbox_frame=frame(rows))
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    data = osm_loader.get_data(region="custom")

    assert data["features"][0]["properties"]["region"] == "custom"


def test_get_data_returns_empty_collection(monkeypatch):
    patch_osm(monkeypatch)
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    assert osm_loader.get_data() == {"type": "FeatureCollection", "features": []}


# get_data: сохранение

def test_get_data_saves_to_requested_path(tmp_path, monkeypatch):
    rows = [("node", 1, {"geometry": Point(1, 2), "amenity": "bank"})]
    patch_osm(monkeypatch, bbox_frame=frame(rows))
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())
    output = tmp_path / "nested" / "raw.json"

    data = osm_loader.get_data(save=True, output_path=output)

    # после записи кортежи shapely становятся списками
    assert json.loads(output.read_text(encoding="utf-8")) == json.loads(json.dumps(data))


def test_get_data_saves_to_default_path(tmp_path, monkeypatch):
    patch_osm(monkeypatch)
    config = loader_config(paths=SimpleNamespace(
        raw=tmp_path / "raw.json",
        districts=tmp_path / "districts.json",
    ))
    monkeypatch.setattr(osm_loader, "get_config", lambda: config)

    osm_loader.get_data(save=True)

    assert (tmp_path / "raw.json").exists()


def test_get_data_saves_relative_path_from_cwd(tmp_path, monkeypatch):
    patch_osm(monkeypatch)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    osm_loader.get_data(save=True, output_path="out.json")

    assert (tmp_path / "out.json").exists()


def test_get_data_does_not_save_by_default(tmp_path, monkeypatch):
    patch_osm(monkeypatch)
    output = tmp_path / "raw.json"
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    osm_loader.get_data(output_path=output)

    assert not output.exists()


# get_districts: фильтрация

def test_get_districts_builds_polygon_features(monkeypatch):
    rows = [
        (
            "relation",
            10,
            {
                "boundary": "administrative",
                "admin_level": "6",
                "name": "Central",
                "name:ru": "  Центральный  ",
                "name:de": "Zentral",
                "geometry": square(),
            },
        ),
        (
            "way",
            11,
            {
                "boundary": "administrative",
                "admin_level": "6",
                "geometry": square(2, 2, 3, 3),
            },
        ),
    ]
    patch_osm(monkeypatch, bbox_frame=frame(rows))
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    data = osm_loader.get_districts()

    assert len(data["features"]) == 2
    first = data["features"][0]
    assert first["id"] == "relation/10"
    assert first["properties"]["id"] == "relation/10"
    assert first["properties"]["name"] == "Центральный"
    assert first["properties"]["osm_type"] == "relation"
    assert first["properties"]["osm_id"] == 10
    assert first["properties"]["region"] == "test-region"
    assert first["properties"]["tags"] == {
        "boundary": "administrative",
        "admin_level": "6",
        "name": "Central",
        "name:ru": "  Центральный  ",
    }
    assert first["geometry"]["type"] == "Polygon"

    second = data["features"][1]
    assert second["properties"]["name"] == "Район OSM 11"


def test_get_districts_accepts_multipolygon(monkeypatch):
    from shapely.geometry import MultiPolygon

    rows = [
        (
            "relation",
            1,
            {
                "boundary": "administrative",
                "admin_level": "6",
                "name": "Два куска",
                "geometry": MultiPolygon([square(), square(2, 2, 3, 3)]),
            },
        )
    ]
    patch_osm(monkeypatch, bbox_frame=frame(rows))
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    data = osm_loader.get_districts()

    assert data["features"][0]["geometry"]["type"] == "MultiPolygon"


@pytest.mark.parametrize(
    "row",
    [
        {"boundary": "landuse", "admin_level": "6", "name": "Не район", "geometry": square()},
        {"admin_level": "6", "name": "Без boundary", "geometry": square()},
        {"boundary": "administrative", "admin_level": "6", "name": "Без геометрии", "geometry": None},
        {"boundary": "administrative", "admin_level": "6", "name": "Точка", "geometry": Point(1, 2)},
        {
            "boundary": "administrative",
            "admin_level": "6",
            "name": "Линия",
            "geometry": LineString([(0, 0), (1, 1)]),
        },
        {
            "boundary": "administrative",
            "admin_level": "6",
            "name": "Пустой",
            "geometry": Polygon(),
        },
    ],
)
def test_get_districts_skips_invalid_rows(monkeypatch, row):
    patch_osm(monkeypatch, bbox_frame=frame([("relation", 1, row)]))
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    assert osm_loader.get_districts()["features"] == []


def test_get_districts_uses_plain_name_when_russian_is_blank(monkeypatch):
    rows = [
        (
            "relation",
            1,
            {
                "boundary": "administrative",
                "admin_level": "6",
                "name:ru": "   ",
                "name": "Fallback",
                "geometry": square(),
            },
        )
    ]
    patch_osm(monkeypatch, bbox_frame=frame(rows))
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    data = osm_loader.get_districts()

    assert data["features"][0]["properties"]["name"] == "Fallback"


# get_districts: источник и сохранение

def test_get_districts_uses_place_when_bbox_is_missing(monkeypatch):
    calls = patch_osm(monkeypatch)
    monkeypatch.setattr(
        osm_loader,
        "get_config",
        lambda: loader_config(test_bbox=None),
    )

    osm_loader.get_districts()

    assert calls["place"][0][0] == "Тестовое место"
    assert calls["place"][0][1] == {"boundary": "administrative", "admin_level": "6"}
    assert calls["bbox"] == []


def test_get_districts_requires_place_for_full_region(monkeypatch):
    patch_osm(monkeypatch)
    monkeypatch.setattr(
        osm_loader,
        "get_config",
        lambda: loader_config(place=None),
    )

    with pytest.raises(ValueError, match="region.place"):
        osm_loader.get_districts(full_region=True)


def test_get_districts_saves_to_default_path(tmp_path, monkeypatch):
    patch_osm(monkeypatch)
    config = loader_config(paths=SimpleNamespace(
        raw=tmp_path / "raw.json",
        districts=tmp_path / "districts.json",
    ))
    monkeypatch.setattr(osm_loader, "get_config", lambda: config)

    data = osm_loader.get_districts(save=True)

    saved = json.loads((tmp_path / "districts.json").read_text(encoding="utf-8"))
    assert saved == json.loads(json.dumps(data))


def test_get_districts_saves_to_requested_path(tmp_path, monkeypatch):
    patch_osm(monkeypatch)
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())
    output = tmp_path / "custom" / "districts.json"

    osm_loader.get_districts(save=True, output_path=output)

    assert output.exists()


def test_get_districts_saves_relative_path_from_cwd(tmp_path, monkeypatch):
    patch_osm(monkeypatch)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    osm_loader.get_districts(save=True, output_path="districts.json")

    assert (tmp_path / "districts.json").exists()


def test_get_districts_does_not_save_by_default(tmp_path, monkeypatch):
    patch_osm(monkeypatch)
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())
    output = tmp_path / "districts.json"

    osm_loader.get_districts(output_path=output)

    assert not output.exists()


# main

def test_main_loads_objects_and_districts(monkeypatch, capsys):
    calls = {"data": [], "districts": []}

    def fake_get_data(**kwargs):
        calls["data"].append(kwargs)
        return {"features": [{"id": "node/1"}, {"id": "node/2"}]}

    def fake_get_districts(**kwargs):
        calls["districts"].append(kwargs)
        return {"features": [{"id": "relation/1"}]}

    monkeypatch.setattr("sys.argv", ["osm_loader"])
    monkeypatch.setattr(osm_loader, "get_data", fake_get_data)
    monkeypatch.setattr(osm_loader, "get_districts", fake_get_districts)

    osm_loader.main()

    assert calls["data"] == [{
        "region": None,
        "full_region": False,
        "save": False,
        "output_path": None,
    }]
    assert calls["districts"] == [{
        "region": None,
        "full_region": False,
        "save": False,
    }]
    output = capsys.readouterr().out
    assert "Загружено объектов: 2" in output
    assert "Файл не сохранён" in output
    assert "Загружено муниципальных районов: 1" in output


def test_main_districts_only_skips_objects(monkeypatch, capsys):
    calls = {"data": 0, "districts": 0}

    def fake_get_data(**kwargs):
        calls["data"] += 1
        return {"features": []}

    def fake_get_districts(**kwargs):
        calls["districts"] += 1
        return {"features": []}

    monkeypatch.setattr("sys.argv", ["osm_loader", "--districts-only"])
    monkeypatch.setattr(osm_loader, "get_data", fake_get_data)
    monkeypatch.setattr(osm_loader, "get_districts", fake_get_districts)

    osm_loader.main()

    assert calls == {"data": 0, "districts": 1}
    assert "Загружено объектов" not in capsys.readouterr().out


def test_main_passes_region_and_full_region(monkeypatch):
    calls = {}

    def fake_get_data(**kwargs):
        calls["data"] = kwargs
        return {"features": []}

    def fake_get_districts(**kwargs):
        calls["districts"] = kwargs
        return {"features": []}

    monkeypatch.setattr(
        "sys.argv",
        [
            "osm_loader",
            "--region",
            "my-region",
            "--full-region",
            "--save",
            "--output",
            "out.json",
        ],
    )
    monkeypatch.setattr(osm_loader, "get_data", fake_get_data)
    monkeypatch.setattr(osm_loader, "get_districts", fake_get_districts)
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    osm_loader.main()

    assert calls["data"]["region"] == "my-region"
    assert calls["data"]["full_region"] is True
    assert calls["data"]["save"] is True
    assert calls["data"]["output_path"] == Path("out.json")
    assert calls["districts"]["region"] == "my-region"
    assert calls["districts"]["full_region"] is True
    assert calls["districts"]["save"] is True


def test_main_prints_absolute_output_path(tmp_path, monkeypatch, capsys):
    def fake_get_data(**kwargs):
        return {"features": []}

    def fake_get_districts(**kwargs):
        return {"features": []}

    output = tmp_path / "absolute.json"
    monkeypatch.setattr(
        "sys.argv",
        ["osm_loader", "--save", "--output", str(output)],
    )
    monkeypatch.setattr(osm_loader, "get_data", fake_get_data)
    monkeypatch.setattr(osm_loader, "get_districts", fake_get_districts)
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())

    osm_loader.main()

    assert f"Сохранено в: {output}" in capsys.readouterr().out


def test_main_prints_saved_paths(tmp_path, monkeypatch, capsys):
    def fake_get_data(**kwargs):
        return {"features": []}

    def fake_get_districts(**kwargs):
        return {"features": []}

    monkeypatch.setattr(
        "sys.argv",
        ["osm_loader", "--save", "--output", "out.json"],
    )
    monkeypatch.setattr(osm_loader, "get_data", fake_get_data)
    monkeypatch.setattr(osm_loader, "get_districts", fake_get_districts)
    monkeypatch.setattr(osm_loader, "get_config", lambda: loader_config())
    monkeypatch.chdir(tmp_path)

    osm_loader.main()

    output = capsys.readouterr().out
    assert f"Сохранено в: {tmp_path / 'out.json'}" in output
    assert "Районы сохранены в: data/raw/districts.json" in output
