import pytest

from app.geojson_validation import (
    GeoJSONValidationError,
    parse_feature_collection,
    validate_geometry,
)


def test_accepts_wgs84_point():
    geometry = {"type": "Point", "coordinates": [51.3890, 35.6892]}
    assert validate_geometry(geometry) == geometry


@pytest.mark.parametrize(
    "coordinates",
    [
        [181, 35],
        [51, 91],
        ["51", 35],
        [float("inf"), 35],
        [51],
        [],
    ],
)
def test_rejects_invalid_point_coordinates(coordinates):
    with pytest.raises(GeoJSONValidationError):
        validate_geometry({"type": "Point", "coordinates": coordinates})


def test_parses_feature_collection_and_generates_stable_fallback_id():
    payload = b"""{
      "type": "FeatureCollection",
      "features": [{
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": [[51.3, 35.7], [51.4, 35.8]]},
        "properties": {"road_class": "residential"}
      }]
    }"""
    features = parse_feature_collection(payload, max_features=10)
    assert len(features) == 1
    assert features[0]["external_id"] == "1"


def test_rejects_duplicate_feature_ids():
    payload = b"""{
      "type": "FeatureCollection",
      "features": [
        {"type": "Feature", "id": "same", "geometry": {"type": "Point", "coordinates": [51, 35]}, "properties": {}},
        {"type": "Feature", "id": "same", "geometry": {"type": "Point", "coordinates": [52, 36]}, "properties": {}}
      ]
    }"""
    with pytest.raises(GeoJSONValidationError):
        parse_feature_collection(payload, max_features=10)
