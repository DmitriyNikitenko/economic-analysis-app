#!/bin/sh
set -e

echo "== tests and coverage =="
python -m pytest -q --cov=backend --cov-branch --cov-report=term-missing tests/backend

echo "== road graph from PBF fixture (offline) =="
# bbox = config/region.yaml test_bbox [39.86, 57.61, 39.92, 57.64]
#        + PAD 0.03 from backend/graph/road_graph.py
osmium extract -s complete_ways -b 39.83,57.58,39.95,57.67 /app/fixture.pbf -o /tmp/roads.osm -O
python -c "import osmnx as ox; ox.save_graphml(ox.graph_from_xml('/tmp/roads.osm'), '/app/data/processed/road_drive.graphml')"

echo "== pipeline smoke test =="
python -m backend.pipeline --source pbf --pbf /app/fixture.pbf

for file in metrics.json subjects.geojson edges.json districts.geojson; do
    test -s "/app/frontend/public/data/$file"
done

echo "== backend checks OK =="
