# Загрузчик PBF: фильтрация тегов, обработчики osmium и сохранение GeoJSON
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from shapely.geometry import box

from backend.loader import pbf_loader
from backend.loader.pbf_loader import Collector, load_pbf, wanted, write_json

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "yaroslavl_oblast-latest.osm.pbf"
TEST_BBOX = [39.86, 57.61, 39.92, 57.64]


def polygon_geojson(minx=0.0, miny=0.0, maxx=1.0, maxy=1.0):
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [minx, miny],
                [maxx, miny],
                [maxx, maxy],
                [minx, maxy],
                [minx, miny],
            ]
        ],
    }


def loader_config(**overrides):
    defaults = dict(
        region_id="test-region",
        region_name="Тестовый регион",
        test_bbox=None,
        place="Тестовое место",
        paths=SimpleNamespace(
            raw=Path("data/raw.json"),
            districts=Path("data/districts.json"),
        ),
    )
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


class FakeTag:
    def __init__(self, key, value):
        self.k = key
        self.v = value


class FakeFactory:
    def __init__(self, geometry=None, error=None):
        self.geometry = geometry or polygon_geojson()
        self.error = error

    def create_point(self, node):
        return json.dumps(
            {
                "type": "Point",
                "coordinates": [node.location.lon, node.location.lat],
            }
        )

    def create_multipolygon(self, area):
        if self.error is not None:
            raise self.error
        return json.dumps(self.geometry)


class FakeNode:
    def __init__(self, osm_id=1, tags=None, lon=0.5, lat=0.5):
        self.id = osm_id
        self.tags = [FakeTag(key, value) for key, value in (tags or {}).items()]
        self.location = SimpleNamespace(lon=lon, lat=lat)


class FakeArea:
    def __init__(self, tags=None, from_way=False, osm_id=10):
        self.tags = [FakeTag(key, value) for key, value in (tags or {}).items()]
        self._from_way = from_way
        self._osm_id = osm_id

    def from_way(self):
        return self._from_way

    def orig_id(self):
        return self._osm_id


def make_collector(**kwargs):
    collector = Collector("region", **kwargs)
    collector.factory = FakeFactory()
    return collector


def patch_apply(monkeypatch, objects=(), districts=(), regions=(), errors=0):
    def fake_apply(self, path, **kwargs):
        self.objects.extend(objects)
        self.districts.extend(districts)
        self.region_geoms.extend(regions)
        self.errors = errors

    monkeypatch.setattr(Collector, "apply_file", fake_apply)


def pbf_file(tmp_path, name="region.pbf"):
    path = tmp_path / name
    path.write_bytes(b"")
    return path


# wanted

@pytest.mark.parametrize(
    "tags",
    [
        {"amenity": "bank"},
        {"amenity": "atm"},
        {"shop": "money_lender"},
        {"shop": "pawnbroker"},
        {"office": "financial"},
        {"place": "city"},
        {"place": "village"},
        {"building": "apartments"},
        {"building": "house"},
        {"man_made": "works"},
        {"landuse": "industrial"},
        {"industrial": "factory"},
        {"office": "lawyer"},
        {"shop": "convenience"},
        {"amenity": "restaurant"},
    ],
)
def test_wanted_accepts_supported_objects(tags):
    assert wanted(tags) is True


@pytest.mark.parametrize(
    "tags",
    [
        {},
        {"amenity": "bench"},
        {"place": "locality"},
        {"building": "garage"},
        {"shop": None},
    ],
)
def test_wanted_rejects_other_objects(tags):
    assert wanted(tags) is False


def test_wanted_ignores_residential_buildings_when_disabled():
    assert wanted({"building": "house"}, buildings=False) is False


def test_wanted_still_accepts_shops_when_buildings_disabled():
    assert wanted({"building": "house", "shop": "yes"}, buildings=False) is True


# Collector

def test_collector_builds_bbox_from_tuple():
    collector = Collector("region", bbox=[0, 0, 1, 2])

    assert collector.bbox.bounds == (0.0, 0.0, 1.0, 2.0)


def test_collector_has_no_bbox_by_default():
    assert Collector("region").bbox is None


def test_feature_filters_tags_and_builds_properties():
    collector = Collector("test-region")

    feature = collector._feature(
        "node",
        "42",
        {
            "amenity": "bank",
            "name": "Bank",
            "name:ru": "Банк",
            "name:de": "Bank DE",
            "empty": None,
            "blank": "   ",
        },
        {"type": "Point", "coordinates": [1.0, 2.0]},
    )

    assert feature["id"] == "node/42"
    assert feature["type"] == "Feature"
    assert feature["properties"] == {
        "osm_type": "node",
        "osm_id": 42,
        "region": "test-region",
        "tags": {"amenity": "bank", "name": "Bank", "name:ru": "Банк"},
    }
    assert feature["geometry"] == {"type": "Point", "coordinates": [1.0, 2.0]}


def test_feature_merges_extra_properties():
    collector = Collector("region")

    feature = collector._feature(
        "relation",
        7,
        {},
        None,
        extra={"id": "relation/7", "name": "Район"},
    )

    assert feature["properties"]["id"] == "relation/7"
    assert feature["properties"]["name"] == "Район"
    assert feature["properties"]["osm_id"] == 7


# Collector.node

def test_node_skips_objects_without_tags():
    collector = make_collector()
    collector.node(FakeNode(tags={}))

    assert collector.objects == []


def test_node_skips_unwanted_objects():
    collector = make_collector()
    collector.node(FakeNode(tags={"amenity": "bench"}))

    assert collector.objects == []


def test_node_adds_wanted_point():
    collector = make_collector()
    collector.node(FakeNode(osm_id=5, tags={"amenity": "bank"}, lon=0.25, lat=0.75))

    assert len(collector.objects) == 1
    feature = collector.objects[0]
    assert feature["id"] == "node/5"
    assert feature["geometry"] == {"type": "Point", "coordinates": [0.25, 0.75]}
    assert feature["properties"]["tags"] == {"amenity": "bank"}


def test_node_respects_bbox():
    collector = make_collector(bbox=[0, 0, 1, 1])

    collector.node(FakeNode(osm_id=1, tags={"amenity": "bank"}, lon=5, lat=5))
    collector.node(FakeNode(osm_id=2, tags={"amenity": "bank"}, lon=0.5, lat=0.5))

    assert [f["id"] for f in collector.objects] == ["node/2"]


def test_node_is_skipped_when_objects_disabled():
    collector = make_collector(want_objects=False)
    collector.node(FakeNode(tags={"amenity": "bank"}))

    assert collector.objects == []


def test_node_filters_language_tags():
    collector = make_collector()
    collector.node(
        FakeNode(tags={"shop": "bakery", "name": "Bakery", "name:de": "Bäckerei"})
    )

    assert collector.objects[0]["properties"]["tags"] == {
        "shop": "bakery",
        "name": "Bakery",
    }


# Collector.area: границы

def test_region_boundary_is_stored_as_region_geometry():
    collector = make_collector()
    area = FakeArea(
        tags={"boundary": "administrative", "admin_level": "4", "name": "Регион"},
        from_way=False,
        osm_id=100,
    )

    collector.area(area)

    assert len(collector.region_geoms) == 1
    name, geometry = collector.region_geoms[0]
    assert name == "Регион"
    assert geometry.bounds == (0.0, 0.0, 1.0, 1.0)
    assert collector.districts == []


def test_district_boundary_is_stored_with_tags():
    collector = make_collector()
    area = FakeArea(
        tags={
            "boundary": "administrative",
            "admin_level": "6",
            "name": "Район",
        },
        from_way=False,
        osm_id=200,
    )

    collector.area(area)

    assert collector.region_geoms == []
    assert len(collector.districts) == 1
    osm_id, tags, geometry = collector.districts[0]
    assert osm_id == 200
    assert tags["name"] == "Район"
    assert geometry["type"] == "Polygon"


def test_boundary_with_other_admin_level_is_ignored():
    collector = make_collector()
    area = FakeArea(
        tags={"boundary": "administrative", "admin_level": "8"},
        from_way=False,
    )

    collector.area(area)

    assert collector.region_geoms == []
    assert collector.districts == []
    assert collector.objects == []


def test_boundary_from_way_is_not_treated_as_district():
    collector = make_collector()
    area = FakeArea(
        tags={"boundary": "administrative", "admin_level": "6"},
        from_way=True,
    )

    collector.area(area)

    assert collector.districts == []
    assert collector.objects == []


def test_boundary_outside_bbox_is_skipped():
    collector = make_collector(bbox=[10, 10, 11, 11])
    area = FakeArea(
        tags={"boundary": "administrative", "admin_level": "6"},
        from_way=False,
    )

    collector.area(area)

    assert collector.districts == []


def test_boundary_geometry_error_is_counted():
    collector = make_collector()
    collector.factory = FakeFactory(error=ValueError("bad geometry"))
    area = FakeArea(
        tags={"boundary": "administrative", "admin_level": "6"},
        from_way=False,
    )

    collector.area(area)

    assert collector.errors == 1
    assert collector.districts == []


# Collector.area: объекты

def test_area_adds_wanted_way():
    collector = make_collector()
    area = FakeArea(tags={"shop": "supermarket"}, from_way=True, osm_id=11)
    collector.factory = FakeFactory(geometry=polygon_geojson(0, 0, 2, 2))

    collector.area(area)

    assert len(collector.objects) == 1
    feature = collector.objects[0]
    assert feature["id"] == "way/11"
    assert feature["geometry"]["type"] == "Polygon"


def test_area_adds_wanted_relation():
    collector = make_collector()
    area = FakeArea(tags={"amenity": "bank"}, from_way=False, osm_id=12)
    collector.factory = FakeFactory(geometry=polygon_geojson(0, 0, 2, 2))

    collector.area(area)

    assert collector.objects[0]["id"] == "relation/12"


def test_area_skips_unwanted_object():
    collector = make_collector()
    collector.area(FakeArea(tags={"amenity": "bench"}, from_way=True))

    assert collector.objects == []


def test_area_skips_object_outside_bbox():
    collector = make_collector(bbox=[10, 10, 11, 11])
    collector.factory = FakeFactory(geometry=polygon_geojson(0, 0, 1, 1))

    collector.area(FakeArea(tags={"shop": "bakery"}, from_way=True))

    assert collector.objects == []


def test_area_skips_objects_when_disabled():
    collector = make_collector(want_objects=False)
    collector.area(FakeArea(tags={"shop": "bakery"}, from_way=True))

    assert collector.objects == []


def test_area_geometry_error_is_counted():
    collector = make_collector()
    collector.factory = FakeFactory(error=ValueError("bad geometry"))

    collector.area(FakeArea(tags={"shop": "bakery"}, from_way=True))

    assert collector.errors == 1
    assert collector.objects == []


def test_area_geometry_error_after_limit_does_not_print(capsys):
    collector = make_collector()
    collector.errors = 5
    collector.factory = FakeFactory(error=ValueError("bad geometry"))

    collector.area(FakeArea(tags={"shop": "bakery"}, from_way=True))

    assert collector.errors == 6
    assert collector.objects == []
    assert capsys.readouterr().out == ""


# load_pbf

def test_load_pbf_requires_existing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="не найден"):
        load_pbf(tmp_path / "missing.pbf")


def test_load_pbf_requires_pbf_extension(tmp_path):
    path = pbf_file(tmp_path, "region.osm")

    with pytest.raises(ValueError, match=".pbf"):
        load_pbf(path)


def test_load_pbf_accepts_uppercase_extension(tmp_path, monkeypatch):
    path = pbf_file(tmp_path, "region.PBF")
    patch_apply(monkeypatch, objects=[{"type": "Feature", "properties": {}, "geometry": None}])
    monkeypatch.setattr(pbf_loader, "get_config", lambda: loader_config())

    raw, _, stats = load_pbf(path)

    assert stats["objects"] == 1
    assert len(raw["features"]) == 1


def test_load_pbf_returns_empty_collections(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    patch_apply(monkeypatch)
    monkeypatch.setattr(pbf_loader, "get_config", lambda: loader_config())

    raw, districts, stats = load_pbf(path, region="custom")

    assert raw == {"type": "FeatureCollection", "features": []}
    assert districts == {"type": "FeatureCollection", "features": []}
    assert stats == {
        "objects": 0,
        "districts": 0,
        "districts_outside": 0,
        "geometry_errors": 0,
    }


def test_load_pbf_passes_objects_and_stats(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    objects = [{"type": "Feature", "properties": {"osm_id": 1}, "geometry": None}]
    patch_apply(monkeypatch, objects=objects, errors=3)
    monkeypatch.setattr(pbf_loader, "get_config", lambda: loader_config(region_id="cfg-region"))

    raw, districts, stats = load_pbf(path)

    assert raw["features"] == objects
    assert districts["features"] == []
    assert stats["objects"] == 1
    assert stats["geometry_errors"] == 3


def fake_collector(captured):
    class FakeCollector:
        def __init__(self, region_id, want_objects=True, buildings=True, bbox=None):
            captured.update(
                region_id=region_id,
                want_objects=want_objects,
                buildings=buildings,
                bbox=bbox,
            )
            self.objects = []
            self.districts = []
            self.region_geoms = []
            self.errors = 0
            self.bbox = None

        def apply_file(self, path, **kwargs):
            pass

    return FakeCollector


def test_load_pbf_region_argument_overrides_config(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    captured = {}
    monkeypatch.setattr(pbf_loader, "Collector", fake_collector(captured))
    monkeypatch.setattr(pbf_loader, "get_config", lambda: loader_config(region_id="cfg-region"))

    load_pbf(path, region="cli-region")

    assert captured["region_id"] == "cli-region"


def test_load_pbf_uses_config_region_by_default(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    captured = {}
    monkeypatch.setattr(pbf_loader, "Collector", fake_collector(captured))
    monkeypatch.setattr(pbf_loader, "get_config", lambda: loader_config(region_id="cfg-region"))

    load_pbf(path)

    assert captured["region_id"] == "cfg-region"


def test_load_pbf_passes_options_and_bbox_to_collector(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    captured = {}
    monkeypatch.setattr(pbf_loader, "Collector", fake_collector(captured))
    monkeypatch.setattr(
        pbf_loader,
        "get_config",
        lambda: loader_config(test_bbox=(1, 2, 3, 4)),
    )

    load_pbf(path, bbox=(5, 6, 7, 8), districts_only=True, buildings=False)

    assert captured == {
        "region_id": "test-region",
        "want_objects": False,
        "buildings": False,
        "bbox": (5, 6, 7, 8),
    }


def test_load_pbf_uses_config_bbox_for_collector(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    captured = {}
    monkeypatch.setattr(pbf_loader, "Collector", fake_collector(captured))
    monkeypatch.setattr(
        pbf_loader,
        "get_config",
        lambda: loader_config(test_bbox=(1, 2, 3, 4)),
    )

    load_pbf(path)

    assert captured["bbox"] == (1, 2, 3, 4)


def test_load_pbf_uses_config_bbox_when_not_given(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    districts = [
        (1, {"name": "Внутри"}, polygon_geojson(0, 0, 1, 1)),
        (2, {"name": "Снаружи"}, polygon_geojson(10, 10, 11, 11)),
    ]
    patch_apply(monkeypatch, districts=districts)
    monkeypatch.setattr(
        pbf_loader,
        "get_config",
        lambda: loader_config(test_bbox=[0, 0, 2, 2]),
    )

    _, data, stats = load_pbf(path)

    assert [f["properties"]["id"] for f in data["features"]] == ["relation/1"]
    assert stats["districts"] == 1


def test_load_pbf_bbox_argument_overrides_config(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    districts = [
        (1, {"name": "Внутри"}, polygon_geojson(0, 0, 1, 1)),
    ]
    patch_apply(monkeypatch, districts=districts)
    monkeypatch.setattr(
        pbf_loader,
        "get_config",
        lambda: loader_config(test_bbox=[10, 10, 11, 11]),
    )

    _, data, stats = load_pbf(path, bbox=[0, 0, 2, 2])

    assert stats["districts"] == 1
    assert data["features"][0]["properties"]["name"] == "Внутри"


def test_load_pbf_filters_districts_outside_region(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    districts = [
        (1, {"name": "Свой"}, polygon_geojson(0, 0, 1, 1)),
        (2, {"name": "Чужой"}, polygon_geojson(5, 5, 6, 6)),
    ]
    regions = [("Тестовый регион", box(-1, -1, 2, 2))]
    patch_apply(monkeypatch, districts=districts, regions=regions)
    monkeypatch.setattr(pbf_loader, "get_config", lambda: loader_config())

    _, data, stats = load_pbf(path, region_name="тестовый регион")

    assert [f["properties"]["name"] for f in data["features"]] == ["Свой"]
    assert stats["districts_outside"] == 1


def test_load_pbf_does_not_filter_without_region_polygon(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    districts = [
        (1, {"name": "Первый"}, polygon_geojson(0, 0, 1, 1)),
        (2, {"name": "Второй"}, polygon_geojson(5, 5, 6, 6)),
    ]
    patch_apply(monkeypatch, districts=districts)
    monkeypatch.setattr(pbf_loader, "get_config", lambda: loader_config())

    _, data, stats = load_pbf(path)

    assert len(data["features"]) == 2
    assert stats["districts_outside"] == 0


def test_load_pbf_does_not_filter_when_region_name_does_not_match(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    districts = [
        (1, {"name": "Свой"}, polygon_geojson(0, 0, 1, 1)),
        (2, {"name": "Чужой"}, polygon_geojson(5, 5, 6, 6)),
    ]
    regions = [("Другой регион", box(-1, -1, 2, 2))]
    patch_apply(monkeypatch, districts=districts, regions=regions)
    monkeypatch.setattr(pbf_loader, "get_config", lambda: loader_config())

    _, data, stats = load_pbf(path, region_name="тестовый регион")

    assert len(data["features"]) == 2
    assert stats["districts_outside"] == 0


def test_load_pbf_builds_district_features(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    districts = [
        (
            7,
            {
                "name": "  ",
                "name:ru": "  Центральный  ",
                "name:de": "Zentral",
                "admin_level": "6",
                "empty": None,
            },
            polygon_geojson(),
        )
    ]
    patch_apply(monkeypatch, districts=districts)
    monkeypatch.setattr(pbf_loader, "get_config", lambda: loader_config())

    _, data, _ = load_pbf(path, region="my-region")

    feature = data["features"][0]
    assert feature["id"] == "relation/7"
    assert feature["properties"]["id"] == "relation/7"
    assert feature["properties"]["name"] == "Центральный"
    assert feature["properties"]["osm_type"] == "relation"
    assert feature["properties"]["osm_id"] == 7
    assert feature["properties"]["region"] == "my-region"
    assert feature["properties"]["tags"] == {
        "name:ru": "  Центральный  ",
        "admin_level": "6",
    }
    assert feature["geometry"]["type"] == "Polygon"


def test_load_pbf_districts_only_returns_no_objects(tmp_path, monkeypatch):
    path = pbf_file(tmp_path)
    objects = [{"type": "Feature", "properties": {"osm_id": 1}, "geometry": None}]
    districts = [(1, {"name": "Район"}, polygon_geojson())]
    patch_apply(monkeypatch, objects=objects, districts=districts)
    monkeypatch.setattr(pbf_loader, "get_config", lambda: loader_config())

    raw, data, stats = load_pbf(path, districts_only=True)

    assert raw["features"] == []
    assert stats["objects"] == 0
    assert len(data["features"]) == 1


# write_json

def test_write_json_creates_parent_directories(tmp_path):
    path = tmp_path / "nested" / "data.json"

    result = write_json({"type": "FeatureCollection"}, path)

    assert result == path
    assert json.loads(path.read_text(encoding="utf-8")) == {"type": "FeatureCollection"}


def test_write_json_resolves_relative_path_from_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    result = write_json({"value": 1}, "data/out.json")

    assert result == tmp_path / "data/out.json"
    assert (tmp_path / "data/out.json").exists()


def test_write_json_serializes_paths_as_strings(tmp_path):
    path = tmp_path / "data.json"

    write_json({"path": Path("a/b")}, path)

    assert json.loads(path.read_text(encoding="utf-8")) == {"path": "a/b"}


def test_write_json_does_not_pretty_print(tmp_path):
    path = tmp_path / "data.json"

    write_json({"a": [1, 2, 3]}, path)

    assert path.read_text(encoding="utf-8") == '{"a": [1, 2, 3]}'


# main

def test_main_writes_districts_and_objects(tmp_path, monkeypatch, capsys):
    cfg = loader_config()
    raw = {"type": "FeatureCollection", "features": [{"type": "Feature"}]}
    districts = {"type": "FeatureCollection", "features": []}
    calls = {}
    written = []

    def fake_load(**kwargs):
        calls.update(kwargs)
        return raw, districts, {"objects": 1, "districts": 0}

    def fake_write(data, path):
        written.append((data, Path(path)))
        return Path(path)

    monkeypatch.setattr("sys.argv", ["pbf_loader", "--pbf", "region.pbf"])
    monkeypatch.setattr(pbf_loader, "get_config", lambda: cfg)
    monkeypatch.setattr(pbf_loader, "load_pbf", fake_load)
    monkeypatch.setattr(pbf_loader, "write_json", fake_write)

    pbf_loader.main()

    assert calls == {
        "pbf_path": Path("region.pbf"),
        "region": None,
        "region_name": "Ярославская область",
        "districts_only": False,
        "buildings": True,
    }
    assert written == [(districts, cfg.paths.districts), (raw, cfg.paths.raw)]
    output = capsys.readouterr().out
    assert "Районы сохранены" in output
    assert "Объекты сохранены" in output


def test_main_passes_cli_options(tmp_path, monkeypatch, capsys):
    cfg = loader_config()
    data = {"type": "FeatureCollection", "features": []}
    calls = {}
    written = []

    def fake_load(**kwargs):
        calls.update(kwargs)
        return data, data, {}

    def fake_write(value, path):
        written.append((value, Path(path)))
        return Path(path)

    monkeypatch.setattr(
        "sys.argv",
        [
            "pbf_loader",
            "--pbf",
            "region.pbf",
            "--region",
            "my-region",
            "--region-name",
            "Мой регион",
            "--no-buildings",
            "--districts-only",
            "--output",
            "custom.json",
        ],
    )
    monkeypatch.setattr(pbf_loader, "get_config", lambda: cfg)
    monkeypatch.setattr(pbf_loader, "load_pbf", fake_load)
    monkeypatch.setattr(pbf_loader, "write_json", fake_write)

    pbf_loader.main()

    assert calls["region"] == "my-region"
    assert calls["region_name"] == "Мой регион"
    assert calls["buildings"] is False
    assert calls["districts_only"] is True
    assert written == [(data, cfg.paths.districts)]
    assert "Объекты сохранены" not in capsys.readouterr().out


def test_main_uses_output_override(tmp_path, monkeypatch):
    cfg = loader_config()
    data = {"type": "FeatureCollection", "features": []}
    written = []

    def fake_write(value, path):
        written.append((value, Path(path)))
        return Path(path)

    monkeypatch.setattr(
        "sys.argv",
        ["pbf_loader", "--pbf", "region.pbf", "--output", "custom.json"],
    )
    monkeypatch.setattr(pbf_loader, "get_config", lambda: cfg)
    monkeypatch.setattr(
        pbf_loader,
        "load_pbf",
        lambda **kwargs: (data, data, {}),
    )
    monkeypatch.setattr(pbf_loader, "write_json", fake_write)

    pbf_loader.main()

    assert written[1] == (data, Path("custom.json"))


# реальный PBF-фикстур (opt-in)

@pytest.mark.e2e
def test_real_pbf_fixture_loads_objects_and_districts():
    raw, districts, stats = load_pbf(
        FIXTURE,
        region="fixture",
        bbox=TEST_BBOX,
    )

    assert FIXTURE.exists()
    assert stats["objects"] > 100
    assert stats["districts"] >= 1
    assert stats["geometry_errors"] == 0

    for feature in raw["features"]:
        properties = feature["properties"]
        assert properties["region"] == "fixture"
        assert properties["osm_type"] in {"node", "way", "relation"}
        assert isinstance(properties["tags"], dict)
        assert feature["geometry"]["type"] in {
            "Point",
            "Polygon",
            "MultiPolygon",
        }
        assert wanted(properties["tags"], buildings=True)

    min_lon, min_lat, max_lon, max_lat = TEST_BBOX
    for feature in raw["features"]:
        if feature["properties"]["osm_type"] != "node":
            continue
        lon, lat = feature["geometry"]["coordinates"]
        assert min_lon <= lon <= max_lon
        assert min_lat <= lat <= max_lat

    district = districts["features"][0]
    assert district["id"].startswith("relation/")
    assert district["properties"]["region"] == "fixture"
    assert district["properties"]["name"]
    assert district["geometry"]["type"] in {"Polygon", "MultiPolygon"}
