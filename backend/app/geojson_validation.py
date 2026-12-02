import json
import math
from typing import Any


ALLOWED_GEOMETRIES = {
    "Point",
    "MultiPoint",
    "LineString",
    "MultiLineString",
    "Polygon",
    "MultiPolygon",
}


class GeoJSONValidationError(ValueError):
    pass


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _iter_positions(node: Any):
    if not isinstance(node, list):
        return
    if len(node) >= 2 and _is_number(node[0]) and _is_number(node[1]):
        yield node
        return
    for child in node:
        yield from _iter_positions(child)


def validate_geometry(geometry: Any) -> dict[str, Any]:
    if not isinstance(geometry, dict):
        raise GeoJSONValidationError("geometry must be a GeoJSON object")

    geometry_type = geometry.get("type")
    if geometry_type not in ALLOWED_GEOMETRIES:
        raise GeoJSONValidationError(
            f"Unsupported geometry type: {geometry_type!r}"
        )

    coordinates = geometry.get("coordinates")
    positions = list(_iter_positions(coordinates))
    if not positions:
        raise GeoJSONValidationError("geometry has no coordinate positions")

    for position in positions:
        longitude, latitude = position[0], position[1]
        if not math.isfinite(float(longitude)) or not math.isfinite(float(latitude)):
            raise GeoJSONValidationError("coordinates must be finite numbers")
        if not -180 <= float(longitude) <= 180:
            raise GeoJSONValidationError("longitude must be between -180 and 180")
        if not -90 <= float(latitude) <= 90:
            raise GeoJSONValidationError("latitude must be between -90 and 90")

    return geometry


def parse_feature_collection(raw: bytes, max_features: int):
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GeoJSONValidationError("file must contain valid UTF-8 GeoJSON") from exc

    if not isinstance(document, dict) or document.get("type") != "FeatureCollection":
        raise GeoJSONValidationError("top-level GeoJSON type must be FeatureCollection")

    features = document.get("features")
    if not isinstance(features, list) or not features:
        raise GeoJSONValidationError("FeatureCollection must contain at least one feature")
    if len(features) > max_features:
        raise GeoJSONValidationError(
            f"feature count exceeds the configured limit of {max_features}"
        )

    parsed = []
    seen_ids = set()

    for index, feature in enumerate(features, start=1):
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise GeoJSONValidationError(f"item {index} is not a GeoJSON Feature")

        geometry = validate_geometry(feature.get("geometry"))
        properties = feature.get("properties") or {}
        if not isinstance(properties, dict):
            raise GeoJSONValidationError(f"properties of feature {index} must be an object")

        external_id = feature.get("id")
        if external_id is None:
            external_id = properties.get("source_id", index)
        if isinstance(external_id, (dict, list, bool)):
            raise GeoJSONValidationError(f"feature {index} has an unsupported id value")

        external_id = str(external_id)
        if not external_id or external_id in seen_ids:
            raise GeoJSONValidationError(
                f"feature ids must be non-empty and unique; duplicate at item {index}"
            )
        seen_ids.add(external_id)
        parsed.append(
            {
                "external_id": external_id,
                "geometry": geometry,
                "properties": properties,
            }
        )

    return parsed
