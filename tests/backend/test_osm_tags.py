# Теги OSM: набор для загрузки, фильтрация свойств и выбор названия
import pytest

from backend.loader.osm_tags import (
    FOOD_SERVICES,
    NAME_KEYS,
    PLACES,
    RESIDENTIAL,
    get_osm_tags,
    keep_tag,
    pick_name,
)


# get_osm_tags

def test_get_osm_tags_requests_finance_objects():
    tags = get_osm_tags()

    assert tags["amenity"][:2] == ["bank", "atm"]


def test_get_osm_tags_includes_every_food_service():
    tags = get_osm_tags()

    assert tags["amenity"][2:] == sorted(FOOD_SERVICES)


def test_get_osm_tags_uses_wildcards_for_offices_and_shops():
    tags = get_osm_tags()

    assert tags["office"] is True
    assert tags["shop"] is True
    assert tags["industrial"] is True


def test_get_osm_tags_includes_places_and_residential_buildings():
    tags = get_osm_tags()

    assert tags["place"] == sorted(PLACES)
    assert tags["building"] == sorted(RESIDENTIAL)


def test_get_osm_tags_includes_industry_keys():
    tags = get_osm_tags()

    assert tags["man_made"] == "works"
    assert tags["landuse"] == "industrial"


# keep_tag

def test_keep_tag_drops_none():
    assert keep_tag("amenity", None) is False


def test_keep_tag_drops_nan():
    assert keep_tag("amenity", float("nan")) is False


@pytest.mark.parametrize("value", ["", "   ", "\n\t"])
def test_keep_tag_drops_blank_strings(value):
    assert keep_tag("amenity", value) is False


@pytest.mark.parametrize("value", ["bank", "  bank  ", 0, 1.5, False])
def test_keep_tag_keeps_filled_values(value):
    assert keep_tag("amenity", value) is True


@pytest.mark.parametrize("value", [["bank"], {"name": "Банк"}])
def test_keep_tag_keeps_lists_and_dicts(value):
    assert keep_tag("some_key", value) is True


@pytest.mark.parametrize(
    "key",
    [
        "name",
        "name:ru",
        "name:en",
        "name:en-US",
        "alt_name",
        "alt_name:ru",
        "official_name:ru",
        "short_name:en",
        "old_name:ru",
    ],
)
def test_keep_tag_keeps_russian_and_english_names(key):
    assert keep_tag(key, "Название") is True


@pytest.mark.parametrize(
    "key",
    [
        "name:de",
        "name:fr",
        "alt_name:de",
        "official_name:fr",
        "short_name:de",
        "old_name:de",
    ],
)
def test_keep_tag_drops_other_languages(key):
    assert keep_tag(key, "Name") is False


def test_keep_tag_keeps_regular_tag_that_starts_with_name_prefix():
    # ключ не вида name:<язык> не должен считаться языковым вариантом
    assert keep_tag("name_signed", "yes") is True


# pick_name

def test_pick_name_prefers_russian_name():
    assert pick_name({"name": "Bank", "name:ru": "Банк"}, 1) == "Банк"


def test_pick_name_strips_whitespace():
    assert pick_name({"name:ru": "  Банк  "}, 1) == "Банк"


def test_pick_name_falls_back_to_plain_name():
    assert pick_name({"name": "Bank"}, 1) == "Bank"


def test_pick_name_skips_blank_russian_name():
    assert pick_name({"name:ru": "   ", "name": "Bank"}, 1) == "Bank"


def test_pick_name_falls_back_to_official_name():
    assert pick_name({"official_name:ru": "Официально"}, 1) == "Официально"
    assert pick_name({"official_name": "Officially"}, 1) == "Officially"


def test_pick_name_ignores_non_string_values():
    assert pick_name({"name:ru": 5, "name": None}, 42) == "Район OSM 42"


def test_pick_name_returns_default_when_nothing_found():
    assert pick_name({}, 7) == "Район OSM 7"


def test_name_keys_cover_all_supported_variants():
    assert NAME_KEYS == {"name", "alt_name", "official_name", "short_name", "old_name"}
