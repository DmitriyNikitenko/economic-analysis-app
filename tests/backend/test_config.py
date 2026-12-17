# Валидация config/region.yaml: значения по умолчанию, ошибки и разрешение путей
import copy

import pytest
import yaml

from backend.config import ROOT, ConfigError, load_config

DOMAIN_IDS = ("money", "labor", "goods")


def base_config():
    return {
        "region": {"id": "test", "name": "Test region"},
        "paths": {
            "db": "data/test.duckdb",
            "raw": "data/raw.json",
            "districts": "data/districts.json",
            "classified": "data/classified.json",
            "rules": "backend/classification/rules.yaml",
            "frontend_data": "frontend/public/data",
        },
        "low_data_threshold": 5,
        "domains": {
            "money": {"label": "Money", "enabled": True, "radius_km": 10, "beta": 2.0},
            "labor": {"label": "Labor", "enabled": True, "radius_km": 15, "beta": 2.0},
            "goods": {"label": "Goods", "enabled": True, "radius_km": 5, "beta": 2.0},
        },
        "layers": [
            {"id": "objects", "label": "Objects", "enabled": True},
            {"id": "roles", "label": "Roles", "enabled": True},
            {"id": "edges", "label": "Edges", "enabled": False},
        ],
    }


@pytest.fixture
def config_data():
    return base_config()


def write_config(tmp_path, data):
    path = tmp_path / "region.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


def load(tmp_path, data):
    return load_config(write_config(tmp_path, data))


def assert_config_error(tmp_path, data, match):
    with pytest.raises(ConfigError, match=match):
        load(tmp_path, data)


# значения по умолчанию

def test_minimal_config_gets_defaults(tmp_path, config_data):
    cfg = load(tmp_path, config_data)

    assert cfg.region_id == "test"
    assert cfg.region_name == "Test region"
    assert cfg.crs == "EPSG:4326"
    assert cfg.place is None
    assert cfg.test_bbox is None
    assert cfg.low_data_threshold == 5

    assert cfg.graph.model == "huff"
    assert cfg.graph.max_price == 2.0
    assert cfg.graph.transport_price == 1.0

    assert cfg.show_all_domains_option is True
    assert cfg.top_places_limit == 15


def test_relative_paths_are_resolved_against_repo_root(tmp_path, config_data):
    cfg = load(tmp_path, config_data)

    assert cfg.paths.db == ROOT / "data/test.duckdb"
    assert cfg.paths.rules == ROOT / "backend/classification/rules.yaml"


def test_absolute_paths_are_kept(tmp_path, config_data):
    absolute_db = tmp_path / "absolute.duckdb"
    config_data["paths"]["db"] = str(absolute_db)

    assert load(tmp_path, config_data).paths.db == absolute_db


def test_place_empty_string_becomes_none(tmp_path, config_data):
    config_data["region"]["place"] = ""

    assert load(tmp_path, config_data).place is None


def test_layer_enabled_defaults_to_true(tmp_path, config_data):
    config_data["layers"][0].pop("enabled")

    assert load(tmp_path, config_data).layers[0].enabled is True


def test_partial_graph_section_keeps_defaults(tmp_path, config_data):
    config_data["graph"] = {"model": "equilibrium"}

    cfg = load(tmp_path, config_data)

    assert cfg.graph.model == "equilibrium"
    assert cfg.graph.max_price == 2.0
    assert cfg.graph.transport_price == 1.0


# явные значения

def test_explicit_values_are_parsed(tmp_path, config_data):
    config_data["region"].update(
        crs="EPSG:3857",
        place="Test place",
        test_bbox=[1, 2, 3, 4],
    )
    config_data["graph"] = {
        "model": "equilibrium",
        "max_price": 3.0,
        "transport_price": 0.5,
    }
    config_data["top_places_limit"] = 7
    config_data["show_all_domains_option"] = False

    cfg = load(tmp_path, config_data)

    assert cfg.crs == "EPSG:3857"
    assert cfg.place == "Test place"
    assert cfg.test_bbox == (1.0, 2.0, 3.0, 4.0)
    assert cfg.graph.model == "equilibrium"
    assert cfg.graph.max_price == 3.0
    assert cfg.graph.transport_price == 0.5
    assert cfg.top_places_limit == 7
    assert cfg.show_all_domains_option is False


def test_enabled_domains_respects_flags(tmp_path, config_data):
    config_data["domains"]["labor"]["enabled"] = False

    assert load(tmp_path, config_data).enabled_domains == ["money", "goods"]


def test_enabled_domains_keeps_canonical_order(tmp_path, config_data):
    # в YAML домены перечислены в обратном порядке, но порядок в конфиге фиксирован
    config_data["domains"] = {
        "goods": config_data["domains"]["goods"],
        "labor": config_data["domains"]["labor"],
        "money": config_data["domains"]["money"],
    }

    assert load(tmp_path, config_data).enabled_domains == ["money", "labor", "goods"]


def test_all_domains_can_be_disabled(tmp_path, config_data):
    for domain in config_data["domains"].values():
        domain["enabled"] = False

    assert load(tmp_path, config_data).enabled_domains == []


# ошибки структуры

def test_yaml_root_must_be_mapping(tmp_path):
    path = tmp_path / "region.yaml"
    path.write_text("- just\n- a\n- list\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="YAML-словарь"):
        load_config(path)


@pytest.mark.parametrize("section", ["region", "paths", "domains", "low_data_threshold"])
def test_required_sections_are_checked(tmp_path, config_data, section):
    del config_data[section]

    assert_config_error(tmp_path, config_data, section)


@pytest.mark.parametrize(
    "path_key",
    ["db", "raw", "districts", "classified", "rules", "frontend_data"],
)
def test_required_paths_are_checked(tmp_path, config_data, path_key):
    del config_data["paths"][path_key]

    assert_config_error(tmp_path, config_data, path_key)


def test_unknown_domain_is_rejected(tmp_path, config_data):
    config_data["domains"]["retail"] = {
        "label": "Retail", "enabled": True, "radius_km": 5, "beta": 1.0,
    }

    assert_config_error(tmp_path, config_data, "неизвестные домены")


def test_missing_domain_is_rejected(tmp_path, config_data):
    del config_data["domains"]["goods"]

    assert_config_error(tmp_path, config_data, "не описаны домены")


def test_unknown_layer_is_rejected(tmp_path, config_data):
    config_data["layers"].append({"id": "unknown_layer", "label": "Unknown"})

    assert_config_error(tmp_path, config_data, "неизвестный слой")


@pytest.mark.parametrize("field", ["label", "enabled", "radius_km", "beta"])
def test_required_domain_fields_are_checked(tmp_path, config_data, field):
    del config_data["domains"]["money"][field]

    assert_config_error(tmp_path, config_data, field)


def test_layer_label_is_required(tmp_path, config_data):
    del config_data["layers"][0]["label"]

    assert_config_error(tmp_path, config_data, "label")


# ошибки значений

@pytest.mark.parametrize("radius", [0, -1.0])
def test_radius_must_be_positive(tmp_path, config_data, radius):
    config_data["domains"]["money"]["radius_km"] = radius

    assert_config_error(tmp_path, config_data, "radius_km")


@pytest.mark.parametrize("beta", [0, -2.0])
def test_beta_must_be_positive(tmp_path, config_data, beta):
    config_data["domains"]["money"]["beta"] = beta

    assert_config_error(tmp_path, config_data, "beta")


def test_unknown_graph_model_is_rejected(tmp_path, config_data):
    config_data["graph"] = {"model": "unknown"}

    assert_config_error(tmp_path, config_data, "неизвестная модель")


@pytest.mark.parametrize("max_price", [0, -1.0])
def test_max_price_must_be_positive(tmp_path, config_data, max_price):
    config_data["graph"] = {"model": "equilibrium", "max_price": max_price}

    assert_config_error(tmp_path, config_data, "max_price")


def test_transport_price_must_be_non_negative(tmp_path, config_data):
    config_data["graph"] = {"model": "equilibrium", "transport_price": -0.1}

    assert_config_error(tmp_path, config_data, "transport_price")


def test_bbox_must_have_four_values(tmp_path, config_data):
    config_data["region"]["test_bbox"] = [1, 2, 3]

    assert_config_error(tmp_path, config_data, "bbox")


def test_bbox_must_be_a_list(tmp_path, config_data):
    config_data["region"]["test_bbox"] = "1,2,3,4"

    assert_config_error(tmp_path, config_data, "bbox")


@pytest.mark.parametrize("limit", [0, -5])
def test_top_places_limit_must_be_positive(tmp_path, config_data, limit):
    config_data["top_places_limit"] = limit

    assert_config_error(tmp_path, config_data, "top_places_limit")


def test_config_is_not_mutated_by_loading(tmp_path, config_data):
    original = copy.deepcopy(config_data)
    load(tmp_path, config_data)

    assert config_data == original
