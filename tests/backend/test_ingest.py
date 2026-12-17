# Загрузка классифицированных OSM-объектов и районов в DuckDB
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import duckdb
import pytest

from backend.ingest import __main__ as ingest_module
from backend.ingest.__main__ import (
    get_object_data,
    ingest,
    load_districts,
    load_districts_data,
    load_geojson,
    prepare_classification,
    validate_feature_collection,
)

POINT = {"type": "Point", "coordinates": [39.9, 57.6]}
SQUARE = {
    "type": "Polygon",
    "coordinates": [[[39.8, 57.5], [40.0, 57.5], [40.0, 57.7], [39.8, 57.7], [39.8, 57.5]]],
}
MULTIPOLYGON = {
    "type": "MultiPolygon",
    "coordinates": [SQUARE["coordinates"]],
}
RESIDENCE = {
    "group": "residence",
    "type": "residence",
    "domains": ["money", "labor", "goods"],
    "roles": {"money": "demand", "labor": "supply", "goods": "demand"},
    "matched_rule": "residence",
}


def feature(
    osm_type="node",
    osm_id=1,
    region="test",
    tags=None,
    geometry=POINT,
    classification=None,
):
    properties = {
        "osm_type": osm_type,
        "osm_id": osm_id,
        "region": region,
        "tags": tags or {},
    }
    if classification is not None:
        properties["classification"] = classification
    return {"type": "Feature", "properties": properties, "geometry": geometry}


def collection(*features):
    return {"type": "FeatureCollection", "features": list(features)}


def classification(
    type="bank_branch",
    group="finance",
    domains=("money",),
    roles=None,
    matched_rule="bank",
):
    domains = list(domains)
    return {
        "group": group,
        "type": type,
        "domains": domains,
        "roles": roles if roles is not None else {domain: "supply" for domain in domains},
        "matched_rule": matched_rule,
    }


def district_feature(district_id="d1", name="District", geometry=SQUARE):
    return {
        "type": "Feature",
        "properties": {"id": district_id, "name": name},
        "geometry": geometry,
    }


def query(db_path, sql, params=()):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(sql, params).fetchall()
    finally:
        con.close()


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def ingest_one(db_path, osm_id=1, region="test", classification_data=None, **kwargs):
    return ingest(
        data=collection(
            feature(
                osm_id=osm_id,
                region=region,
                classification=classification_data or classification(),
            )
        ),
        districts_data=collection(),
        db_path=db_path,
        **kwargs,
    )


# validate_feature_collection

def test_validate_feature_collection_returns_the_same_object():
    data = collection()

    assert validate_feature_collection(data) is data


@pytest.mark.parametrize("data", [None, [], {"type": "Feature"}, {"features": []}])
def test_validate_feature_collection_rejects_wrong_root(data):
    with pytest.raises(ValueError, match="FeatureCollection"):
        validate_feature_collection(data)


@pytest.mark.parametrize("features", [None, {}, "items"])
def test_validate_feature_collection_requires_feature_list(features):
    with pytest.raises(ValueError, match="список features"):
        validate_feature_collection({"type": "FeatureCollection", "features": features})


# загрузка GeoJSON

def test_load_geojson_reads_feature_collection(tmp_path):
    path = write_json(tmp_path / "data.json", collection(feature()))

    assert load_geojson(path)["features"][0]["properties"]["osm_id"] == 1


def test_load_geojson_raises_for_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="не найден"):
        load_geojson(tmp_path / "missing.json")


def test_load_geojson_validates_loaded_structure(tmp_path):
    path = write_json(tmp_path / "data.json", {"type": "Feature"})

    with pytest.raises(ValueError, match="FeatureCollection"):
        load_geojson(path)


# районы

def test_load_districts_data_reads_id_name_and_geometry():
    districts = load_districts_data(collection(district_feature()))

    assert len(districts) == 1
    assert districts[0].id == "d1"
    assert districts[0].name == "District"
    assert districts[0].geom["type"] == "Polygon"


def test_load_districts_data_accepts_multipolygon():
    districts = load_districts_data(
        collection(district_feature(geometry=MULTIPOLYGON))
    )

    assert districts[0].geom["type"] == "MultiPolygon"


def test_load_districts_data_accepts_empty_list():
    assert load_districts_data(collection()) == []


@pytest.mark.parametrize("district_id", [None, ""])
def test_district_id_is_required(district_id):
    data = collection(district_feature(district_id=district_id))

    with pytest.raises(ValueError, match="отсутствует id"):
        load_districts_data(data)


def test_duplicate_district_id_is_rejected():
    data = collection(district_feature("d1"), district_feature("d1"))

    with pytest.raises(ValueError, match="Повторяется ID района"):
        load_districts_data(data)


@pytest.mark.parametrize("name", [None, "", "  "])
def test_district_name_is_required(name):
    data = collection(district_feature(name=name))

    with pytest.raises(ValueError, match="отсутствует название"):
        load_districts_data(data)


def test_district_geometry_is_required():
    data = collection(district_feature())
    data["features"][0]["geometry"] = None

    with pytest.raises(ValueError, match="отсутствует геометрия"):
        load_districts_data(data)


@pytest.mark.parametrize("geometry", ["not a dict", 123, []])
def test_district_geometry_must_be_a_dict(geometry):
    data = collection(district_feature(geometry=geometry))

    with pytest.raises(ValueError, match="отсутствует геометрия"):
        load_districts_data(data)


@pytest.mark.parametrize(
    "geometry",
    [
        {"type": "Point", "coordinates": [39.9, 57.6]},
        {"type": "LineString", "coordinates": [[39.9, 57.6], [40.0, 57.7]]},
    ],
)
def test_district_geometry_must_be_polygon(geometry):
    data = collection(district_feature(geometry=geometry))

    with pytest.raises(ValueError, match="неподходящий тип геометрии"):
        load_districts_data(data)


def test_load_districts_reads_file(tmp_path):
    path = write_json(tmp_path / "districts.json", collection(district_feature()))

    assert [d.id for d in load_districts(path)] == ["d1"]


def test_load_districts_raises_for_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="не найден"):
        load_districts(tmp_path / "missing.json")


# get_object_data

def test_get_object_data_extracts_fields():
    result = get_object_data(
        feature(
            osm_type="way",
            osm_id="10",
            region="yaroslavl",
            tags={"building": "house"},
            classification=classification(),
        )
    )

    assert result == {
        "osm_type": "way",
        "osm_id": 10,
        "region": "yaroslavl",
        "tags": {"building": "house"},
        "geometry": POINT,
        "classification": classification(),
    }


def test_get_object_data_defaults_missing_tags_and_classification():
    result = get_object_data(feature(tags=None, classification=None))

    assert result["tags"] == {}
    assert result["classification"] == {}


@pytest.mark.parametrize("osm_type", [None, "", "building", "Node"])
def test_get_object_data_rejects_invalid_osm_type(osm_type):
    with pytest.raises(ValueError, match="osm_type"):
        get_object_data(feature(osm_type=osm_type))


def test_get_object_data_requires_osm_id():
    data = feature()
    del data["properties"]["osm_id"]

    with pytest.raises(ValueError, match="osm_id"):
        get_object_data(data)


@pytest.mark.parametrize("tags", ["bank", 1, ["bank"]])
def test_get_object_data_requires_tags_mapping(tags):
    data = feature()
    data["properties"]["tags"] = tags

    with pytest.raises(ValueError, match="словарём"):
        get_object_data(data)


@pytest.mark.parametrize("region", [None, "", "   ", 5])
def test_get_object_data_requires_region(region):
    data = feature()
    data["properties"]["region"] = region

    with pytest.raises(ValueError, match="регион"):
        get_object_data(data)


@pytest.mark.parametrize("geometry", [None, "not a dict", 1])
def test_get_object_data_requires_geometry(geometry):
    data = feature()
    data["geometry"] = geometry

    with pytest.raises(ValueError, match="геометрия"):
        get_object_data(data)


# prepare_classification

def test_unclassified_object_produces_no_rows():
    assert prepare_classification("node", 1, {}) == []
    assert prepare_classification("node", 1, {"type": "unclassified"}) == []


def test_classified_object_produces_one_row_per_domain():
    rows = prepare_classification(
        "node",
        1,
        classification(),
    )

    assert rows == [("node", 1, "money", "supply", "bank_branch", "finance", "bank")]


def test_residence_produces_rows_for_every_domain():
    rows = prepare_classification("way", 10, RESIDENCE)

    assert [(row[2], row[3], row[4], row[5]) for row in rows] == [
        ("money", "demand", "residence", "residence"),
        ("labor", "supply", "residence", "residence"),
        ("goods", "demand", "residence", "residence"),
    ]


def test_unknown_kind_is_rejected():
    with pytest.raises(ValueError, match="rules.yaml"):
        prepare_classification("node", 1, classification(type="mystery"))


def test_none_kind_is_rejected():
    with pytest.raises(ValueError, match="Неизвестный тип"):
        prepare_classification("node", 1, classification(type=None))


def test_domains_must_be_a_list():
    data = classification()
    data["domains"] = "money"
    with pytest.raises(ValueError, match="domains должен быть списком"):
        prepare_classification("node", 1, data)


def test_roles_must_be_a_mapping():
    data = classification()
    data["roles"] = ["money"]
    with pytest.raises(ValueError, match="roles должен быть словарём"):
        prepare_classification("node", 1, data)


def test_unknown_domain_is_rejected():
    with pytest.raises(ValueError, match="Неизвестный домен"):
        prepare_classification("node", 1, classification(domains=["retail"]))


@pytest.mark.parametrize("roles", [{}, {"money": None}, {"money": "other"}])
def test_role_must_be_supply_or_demand(roles):
    with pytest.raises(ValueError, match="Некорректная роль"):
        prepare_classification("node", 1, classification(roles=roles))


# ingest

@pytest.mark.integration
def test_ingest_writes_objects_classifications_and_districts(tmp_path):
    db_path = tmp_path / "region.duckdb"
    data = collection(
        feature(osm_id=1, classification=classification()),
        feature(
            osm_type="way",
            osm_id=10,
            tags={"building": "house"},
            geometry=SQUARE,
            classification=RESIDENCE,
        ),
        feature(osm_id=3, tags={"amenity": "bench"}),
    )

    result = ingest(
        data=data,
        districts_data=collection(district_feature()),
        db_path=db_path,
    )

    assert result == {
        "objects": 3,
        "classifications": 4,
        "districts": 1,
        "unclassified": 1,
    }
    assert query(db_path, "SELECT count(*) FROM osm_objects")[0][0] == 3
    assert query(db_path, "SELECT count(*) FROM osm_classification")[0][0] == 4
    assert query(db_path, "SELECT id, name FROM districts") == [("d1", "District")]


@pytest.mark.integration
def test_unclassified_object_is_kept_without_classification_rows(tmp_path):
    db_path = tmp_path / "region.duckdb"

    ingest(
        data=collection(feature(osm_id=3, tags={"amenity": "bench"})),
        districts_data=collection(),
        db_path=db_path,
    )

    assert query(db_path, "SELECT count(*) FROM osm_objects WHERE osm_id = 3")[0][0] == 1
    assert query(
        db_path,
        "SELECT count(*) FROM osm_classification WHERE osm_id = 3",
    )[0][0] == 0


@pytest.mark.integration
def test_repeated_ingest_replaces_only_its_region(tmp_path):
    db_path = tmp_path / "region.duckdb"

    ingest_one(db_path, osm_id=1, region="r1")
    ingest_one(db_path, osm_id=2, region="r2")
    ingest_one(db_path, osm_id=9, region="r1")

    assert query(
        db_path,
        "SELECT region, osm_id FROM osm_objects ORDER BY region, osm_id",
    ) == [("r1", 9), ("r2", 2)]
    assert query(
        db_path,
        "SELECT o.region, c.osm_id FROM osm_classification c "
        "JOIN osm_objects o USING (osm_type, osm_id) ORDER BY o.region, c.osm_id",
    ) == [("r1", 9), ("r2", 2)]


@pytest.mark.integration
def test_ingest_rejects_objects_from_multiple_regions(tmp_path):
    db_path = tmp_path / "region.duckdb"
    data = collection(
        feature(osm_id=1, region="r1"),
        feature(osm_id=2, region="r2"),
    )

    with pytest.raises(ValueError, match="одного региона"):
        ingest(data=data, districts_data=collection(), db_path=db_path)

    assert not db_path.exists()


@pytest.mark.integration
def test_ingest_rejects_empty_feature_collection(tmp_path):
    db_path = tmp_path / "region.duckdb"

    with pytest.raises(ValueError, match="нет объектов"):
        ingest(data=collection(), districts_data=collection(), db_path=db_path)

    assert not db_path.exists()


@pytest.mark.integration
def test_ingest_rolls_back_region_data_on_insert_error(tmp_path):
    db_path = tmp_path / "region.duckdb"
    ingest_one(db_path, osm_id=1, region="test")

    # дублирующийся osm_id ломает PRIMARY KEY уже после DELETE старых строк
    duplicate_data = collection(
        feature(osm_id=1, classification=classification()),
        feature(
            osm_id=1,
            tags={"amenity": "atm"},
            classification=classification("atm", matched_rule="atm"),
        ),
    )
    with pytest.raises(duckdb.Error):
        ingest(data=duplicate_data, districts_data=collection(), db_path=db_path)

    assert query(db_path, "SELECT osm_id FROM osm_objects") == [(1,)]
    assert query(db_path, "SELECT osm_id FROM osm_classification") == [(1,)]


@pytest.mark.integration
def test_ingest_respects_batch_size(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest_module, "BATCH_SIZE", 1)
    db_path = tmp_path / "region.duckdb"
    data = collection(
        *(feature(osm_id=i, classification=classification()) for i in range(1, 4))
    )

    ingest(data=data, districts_data=collection(), db_path=db_path)

    assert query(db_path, "SELECT count(*) FROM osm_objects")[0][0] == 3
    assert query(db_path, "SELECT count(*) FROM osm_classification")[0][0] == 3


@pytest.mark.integration
def test_empty_districts_do_not_clear_existing_districts(tmp_path):
    db_path = tmp_path / "region.duckdb"

    ingest(
        data=collection(feature(osm_id=1, classification=classification())),
        districts_data=collection(district_feature("d1")),
        db_path=db_path,
    )
    ingest(
        data=collection(feature(osm_id=2, classification=classification())),
        districts_data=collection(),
        db_path=db_path,
    )

    assert query(db_path, "SELECT id, name FROM districts") == [("d1", "District")]


@pytest.mark.integration
def test_missing_districts_file_leaves_districts_empty(tmp_path):
    db_path = tmp_path / "region.duckdb"

    ingest(
        data=collection(feature(osm_id=1, classification=classification())),
        districts_path=tmp_path / "missing.json",
        db_path=db_path,
    )

    assert query(db_path, "SELECT count(*) FROM districts")[0][0] == 0


@pytest.mark.integration
def test_districts_can_be_loaded_from_file(tmp_path):
    db_path = tmp_path / "region.duckdb"
    districts_path = write_json(
        tmp_path / "districts.json",
        collection(district_feature("d7", "Seventh", MULTIPOLYGON)),
    )

    ingest(
        data=collection(feature(osm_id=1, classification=classification())),
        districts_path=districts_path,
        db_path=db_path,
    )

    assert query(db_path, "SELECT id, name FROM districts") == [("d7", "Seventh")]


@pytest.mark.integration
def test_ingest_reads_classified_file(tmp_path):
    db_path = tmp_path / "region.duckdb"
    input_path = write_json(
        tmp_path / "classified.json",
        collection(feature(osm_id=1, classification=classification())),
    )

    result = ingest(
        input_path=input_path,
        districts_data=collection(),
        db_path=db_path,
    )

    assert result["objects"] == 1
    assert query(db_path, "SELECT osm_id FROM osm_objects") == [(1,)]


@pytest.mark.integration
def test_ingest_resolves_relative_districts_path_from_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write_json(
        Path("districts.json"),
        collection(district_feature("d1", "District")),
    )

    ingest(
        data=collection(feature(osm_id=1, classification=classification())),
        districts_path="districts.json",
        db_path=tmp_path / "region.duckdb",
    )

    assert query(tmp_path / "region.duckdb", "SELECT id FROM districts") == [("d1",)]


@pytest.mark.integration
def test_empty_districts_file_does_not_clear_existing_districts(tmp_path):
    db_path = tmp_path / "region.duckdb"
    empty_districts = write_json(tmp_path / "districts.json", collection())
    ingest(
        data=collection(feature(osm_id=1, classification=classification())),
        districts_data=collection(district_feature("d1")),
        db_path=db_path,
    )

    ingest(
        data=collection(feature(osm_id=2, classification=classification())),
        districts_path=empty_districts,
        db_path=db_path,
    )

    assert query(db_path, "SELECT id FROM districts") == [("d1",)]


def test_insert_rows_ignores_empty_batch():
    # пустая пачка не должна трогать соединение
    assert ingest_module.insert_rows(object(), "some_table", ["col"], []) is None


def test_main_invokes_ingest_and_prints_counts(monkeypatch, capsys):
    paths = SimpleNamespace(
        classified=Path("data/classified.json"),
        db=Path("data/region.duckdb"),
        districts=Path("data/districts.json"),
    )
    monkeypatch.setattr("sys.argv", ["ingest"])
    result = {
        "objects": 2,
        "classifications": 3,
        "unclassified": 1,
        "districts": 4,
    }

    with (
        patch.object(ingest_module, "get_config", return_value=SimpleNamespace(paths=paths)),
        patch.object(ingest_module, "ingest", return_value=result) as mock_ingest,
    ):
        ingest_module.main()

    mock_ingest.assert_called_once_with(
        input_path=paths.classified,
        db_path=paths.db,
        districts_path=paths.districts,
    )
    output = capsys.readouterr().out
    assert "Объектов записано: 2" in output
    assert "Записей классификации: 3" in output
    assert "Неклассифицированных объектов: 1" in output
    assert "Муниципальных районов записано: 4" in output
