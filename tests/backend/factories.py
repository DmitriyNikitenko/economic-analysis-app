"""Общие фабрики моделей вместо копий make_subject/make_edge в каждом тесте."""
from backend.economy.models import Capacity, Edge, Subject


def make_capacity(domain="money", role="supply", capacity=10.0):
    return Capacity(domain, role, capacity)


def make_subject(
    subject_id,
    *capacities,
    district_id="d1",
    name=None,
    kind="bank",
    group="finance",
    lon=39.9,
    lat=57.6,
    address=None,
):
    return Subject(
        id=subject_id,
        name=name,
        kind=kind,
        group=group,
        lon=lon,
        lat=lat,
        address=address,
        district_id=district_id,
        capacities=list(capacities),
    )


def make_edge(
    edge_id,
    domain="money",
    from_id="s1",
    to_id="s2",
    distance_km=1.0,
    weight=0.5,
):
    return Edge(
        edge_id,
        domain,
        from_id,
        to_id,
        distance_km=distance_km,
        weight=weight,
    )
