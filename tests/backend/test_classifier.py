# Классификатор OSM-объектов и контракт rules.yaml
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml

from backend.classification import classifier as classifier_module
from backend.classification.classifier import (
    classify,
    classify_data,
    first_value,
    get_summary,
    load_rules,
    matches,
)
from backend.entity_builder.__main__ import CAPACITY_SPECS, NO_CAPACITY_KINDS

RULES_PATH = Path(__file__).resolve().parents[2] / "backend" / "classification" / "rules.yaml"
VALID_DOMAINS = {"money", "labor", "goods"}
VALID_ROLES = {"supply", "demand"}


@pytest.fixture
def rules():
    return [
        {
            "id": "bank",
            "priority": 100,
            "match": {"amenity": "bank"},
            "type": "bank_branch",
            "group": "finance",
            "domains": ["money"],
            "roles": {"money": "supply"},
        },
        {
            "id": "company_office",
            "priority": 60,
            "match": {"office": ["company", "it"]},
            "type": "office_company",
            "group": "office",
            "domains": ["labor"],
            "roles": {"labor": "demand"},
        },
        {
            "id": "any_office",
            "priority": 55,
            "match": {"office": "*"},
            "type": "office_other",
            "group": "office",
            "domains": ["labor"],
            "roles": {"labor": "demand"},
        },
        {
            "id": "residence",
            "priority": 30,
            "match": {"building": ["house", "apartments"]},
            "type": "residence",
            "group": "residence",
            "domains": ["money", "labor", "goods"],
            "roles": {"money": "demand", "labor": "supply", "goods": "demand"},
        },
    ]


@pytest.fixture
def real_rules():
    return load_rules(RULES_PATH)


def real_rules_yaml():
    return yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))


# first_value

@pytest.mark.parametrize(
    "value, expected",
    [
        ("clothes", "clothes"),
        ("clothes;shoes", "clothes"),
        ("  bank  ", "bank"),
        ("convenience;supermarket", "convenience"),
        (5, "5"),
    ],
)
def test_first_value_takes_first_semicolon_item(value, expected):
    assert first_value(value) == expected


# matches

def test_matches_exact_value():
    assert matches({"amenity": "bank"}, {"amenity": "bank"}) is True


def test_matches_rejects_other_value():
    assert matches({"amenity": "atm"}, {"amenity": "bank"}) is False


def test_matches_list_membership():
    conditions = {"building": ["house", "apartments"]}

    assert matches({"building": "house"}, conditions) is True
    assert matches({"building": "garage"}, conditions) is False


def test_matches_semicolon_value_against_list():
    assert matches({"shop": "convenience;supermarket"}, {"shop": ["convenience"]}) is True


def test_matches_requires_every_condition():
    conditions = {"amenity": "bank", "name": "Bank"}

    assert matches({"amenity": "bank", "name": "Bank"}, conditions) is True
    assert matches({"amenity": "bank"}, conditions) is False


def test_missing_key_does_not_match():
    assert matches({}, {"amenity": "bank"}) is False


def test_wildcard_matches_any_non_empty_value():
    assert matches({"office": "company"}, {"office": "*"}) is True
    assert matches({"office": ""}, {"office": "*"}) is False
    assert matches({"office": "   "}, {"office": "*"}) is False


# classify

def test_classify_picks_highest_priority(rules):
    result = classify({"amenity": "bank", "office": "company"}, rules)

    assert result["type"] == "bank_branch"
    assert result["matched_rule"] == "bank"


def test_classify_list_match_wins_over_wildcard(rules):
    assert classify({"office": "company"}, rules)["type"] == "office_company"
    assert classify({"office": "lawyer"}, rules)["type"] == "office_other"


def test_classify_equal_priority_keeps_rule_order():
    first = {"id": "first", "priority": 10, "match": {"amenity": "bank"}, "type": "a"}
    second = {"id": "second", "priority": 10, "match": {"amenity": "bank"}, "type": "b"}

    assert classify({"amenity": "bank"}, [first, second])["type"] == "a"


def test_classify_no_match_returns_unclassified_shape(rules):
    assert classify({"amenity": "bench"}, rules) == {
        "group": None,
        "type": "unclassified",
        "domains": [],
        "roles": {},
        "matched_rule": None,
    }


def test_classify_reads_nested_tags(rules):
    result = classify({"tags": {"amenity": "bank"}, "something": "else"}, rules)

    assert result["type"] == "bank_branch"


def test_classify_returns_declared_group_domains_and_roles(rules):
    result = classify({"building": "apartments"}, rules)

    assert result["group"] == "residence"
    assert result["domains"] == ["money", "labor", "goods"]
    assert result["roles"] == {
        "money": "demand",
        "labor": "supply",
        "goods": "demand",
    }


# classify_data

def feature(properties):
    return {"type": "Feature", "properties": properties, "geometry": None}


def collection(*features):
    return {"type": "FeatureCollection", "features": list(features)}


def test_classify_data_adds_classification_without_mutating_input(rules):
    data = collection(feature({"amenity": "bank"}), feature({"amenity": "bench"}))

    result = classify_data(data, rules=rules)

    assert "classification" not in data["features"][0]["properties"]
    assert result["features"][0]["properties"]["classification"]["type"] == "bank_branch"
    assert result["features"][1]["properties"]["classification"]["type"] == "unclassified"


def test_classify_data_creates_missing_properties(rules):
    data = collection({"type": "Feature", "geometry": None})

    result = classify_data(data, rules=rules)

    assert result["features"][0]["properties"]["classification"]["type"] == "unclassified"


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"type": "Feature"},
        {"features": []},
    ],
)
def test_classify_data_rejects_non_feature_collection(data, rules):
    with pytest.raises(ValueError, match="FeatureCollection"):
        classify_data(data, rules=rules)


def test_classify_data_saves_result_when_requested(tmp_path, rules):
    data = collection(feature({"amenity": "bank"}))
    output = tmp_path / "nested" / "classified.json"

    result = classify_data(data, rules=rules, save=True, output_path=output)

    assert json.loads(output.read_text(encoding="utf-8")) == result


def test_classify_data_does_not_write_without_save_flag(tmp_path, rules):
    output = tmp_path / "classified.json"

    classify_data(collection(feature({})), rules=rules, save=False, output_path=output)

    assert not output.exists()


def test_classify_data_reads_input_file(tmp_path, rules):
    path = tmp_path / "raw.json"
    path.write_text(json.dumps(collection(feature({"amenity": "bank"}))), encoding="utf-8")

    result = classify_data(input_path=path, rules=rules)

    assert result["features"][0]["properties"]["classification"]["type"] == "bank_branch"


def test_classify_data_loads_rules_by_default():
    result = classify_data(collection(feature({"amenity": "bank"})))

    assert result["features"][0]["properties"]["classification"]["type"] == "bank_branch"


def test_classify_data_saves_to_relative_output_path(tmp_path, monkeypatch, rules):
    monkeypatch.chdir(tmp_path)

    classify_data(collection(feature({})), rules=rules, save=True, output_path="out.json")

    assert (tmp_path / "out.json").exists()


def test_load_rules_resolves_relative_path_from_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "rules.yaml").write_text(
        yaml.safe_dump({"rules": [{"id": "bank", "type": "bank_branch"}]}),
        encoding="utf-8",
    )

    assert load_rules("rules.yaml") == [{"id": "bank", "type": "bank_branch"}]


# get_summary

def test_summary_counts_classification_types(rules):
    data = classify_data(
        collection(
            feature({"amenity": "bank"}),
            feature({"office": "company"}),
            feature({"office": "lawyer"}),
        ),
        rules=rules,
    )

    assert get_summary(data) == {
        "total": 3,
        "by_type": {"office_other": 1, "bank_branch": 1, "office_company": 1},
    }


def test_summary_treats_missing_classification_as_unclassified():
    data = collection(feature({}), feature({}))

    assert get_summary(data) == {"total": 2, "by_type": {"unclassified": 2}}


# load_rules

def test_load_rules_reads_rule_list(tmp_path):
    path = tmp_path / "rules.yaml"
    path.write_text(
        yaml.safe_dump({"rules": [{"id": "bank", "type": "bank_branch"}]}),
        encoding="utf-8",
    )

    assert load_rules(path) == [{"id": "bank", "type": "bank_branch"}]


@pytest.mark.parametrize(
    "payload",
    [
        "- not a mapping\n",
        yaml.safe_dump({"rules": "not a list"}),
        yaml.safe_dump({"groups": {}}),
    ],
)
def test_load_rules_rejects_bad_structure(tmp_path, payload):
    path = tmp_path / "rules.yaml"
    path.write_text(payload, encoding="utf-8")

    with pytest.raises(ValueError, match="Некорректный файл правил"):
        load_rules(path)


# контракт реального rules.yaml

def test_real_rules_are_not_empty():
    assert real_rules_yaml()["rules"]


def test_real_rule_ids_are_unique():
    ids = [rule["id"] for rule in real_rules_yaml()["rules"]]

    assert len(ids) == len(set(ids))


def test_real_rules_have_required_fields():
    for rule in real_rules_yaml()["rules"]:
        assert {"id", "priority", "match", "type", "group", "domains", "roles"} <= set(rule)


def test_real_rule_priorities_are_numeric():
    for rule in real_rules_yaml()["rules"]:
        assert isinstance(rule["priority"], (int, float))
        assert not isinstance(rule["priority"], bool)


def test_real_rule_domains_are_valid():
    for rule in real_rules_yaml()["rules"]:
        assert isinstance(rule["domains"], list)
        assert set(rule["domains"]) <= VALID_DOMAINS


def test_real_rule_roles_match_domains():
    for rule in real_rules_yaml()["rules"]:
        assert isinstance(rule["roles"], dict)
        assert set(rule["roles"]) == set(rule["domains"])
        assert set(rule["roles"].values()) <= VALID_ROLES


def test_real_rule_groups_are_declared():
    data = real_rules_yaml()
    groups = set(data["groups"])

    for rule in data["rules"]:
        assert rule["group"] in groups


@pytest.mark.parametrize("value_kind", ["string", "list"])
def test_real_rule_match_values_have_supported_types(value_kind):
    for rule in real_rules_yaml()["rules"]:
        assert isinstance(rule["match"], dict) and rule["match"]
        for value in rule["match"].values():
            if value_kind == "string":
                if not isinstance(value, list):
                    assert isinstance(value, str)
            else:
                if isinstance(value, list):
                    assert value and all(isinstance(item, str) for item in value)


def test_real_rule_types_are_known_to_entity_builder():
    known = set(CAPACITY_SPECS) | NO_CAPACITY_KINDS
    types = {rule["type"] for rule in real_rules_yaml()["rules"]}

    assert types <= known


@pytest.mark.parametrize(
    "tags, expected_type",
    [
        ({"amenity": "bank"}, "bank_branch"),
        ({"amenity": "atm"}, "atm"),
        ({"shop": "supermarket"}, "supermarket"),
        ({"shop": "convenience"}, "shop_food"),
        ({"building": "apartments"}, "residence"),
        ({"place": "town"}, "settlement"),
        ({"office": "government"}, "office_government"),
        ({"landuse": "industrial"}, "industrial_area"),
        ({"amenity": "bench"}, "unclassified"),
    ],
)
def test_real_rules_classify_representative_objects(real_rules, tags, expected_type):
    assert classify(tags, real_rules)["type"] == expected_type


# CLI

def main_config():
    paths = SimpleNamespace(
        raw=Path("data/raw.json"),
        classified=Path("data/classified.json"),
    )
    return SimpleNamespace(paths=paths)


def test_main_classifies_and_prints_summary(monkeypatch, capsys):
    data = collection(feature({"classification": {"type": "bank_branch"}}))
    monkeypatch.setattr("sys.argv", ["classifier"])

    with (
        patch.object(classifier_module, "get_config", return_value=main_config()),
        patch.object(classifier_module, "classify_data", return_value=data) as mock_classify,
    ):
        classifier_module.main()

    mock_classify.assert_called_once_with(
        input_path=Path("data/raw.json"),
        save=False,
        output_path=Path("data/classified.json"),
    )
    output = capsys.readouterr().out
    assert "Обработано объектов: 1" in output
    assert "Файл не сохранён" in output


def test_main_verbose_and_save(monkeypatch, capsys):
    data = collection(
        feature({"classification": {"type": "bank_branch"}}),
        feature({"classification": {"type": "unclassified"}}),
    )
    monkeypatch.setattr("sys.argv", ["classifier", "--verbose", "--save"])

    with (
        patch.object(classifier_module, "get_config", return_value=main_config()),
        patch.object(classifier_module, "classify_data", return_value=data),
    ):
        classifier_module.main()

    output = capsys.readouterr().out
    assert "bank_branch: 1" in output
    assert "unclassified: 1" in output
    assert "Сохранено в:" in output
