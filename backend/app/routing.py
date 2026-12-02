import json
import math
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from psycopg_pool import AsyncConnectionPool

from app.config import settings
from app.database import get_pool
from app.geojson_validation import GeoJSONValidationError, validate_geometry


router = APIRouter(prefix="/routing", tags=["routing"])


class RouteRequest(BaseModel):
    origin: list[float] = Field(min_length=2, max_length=2)
    destination: list[float] = Field(min_length=2, max_length=2)
    profile: Literal["driving-car", "cycling-regular", "foot-walking"] = "driving-car"

    @field_validator("origin", "destination")
    @classmethod
    def validate_coordinate(cls, value):
        try:
            validate_geometry({"type": "Point", "coordinates": value})
        except GeoJSONValidationError as exc:
            raise ValueError(str(exc)) from exc
        return value


@router.post("/route")
async def calculate_route(
    payload: RouteRequest,
    pool: AsyncConnectionPool = Depends(get_pool),
):
    base_url = settings.routing_base_url.strip().rstrip("/")
    if not base_url:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "ROUTING_PROVIDER_NOT_CONFIGURED",
                "message": "Configure ROUTING_BASE_URL to a reachable OpenRouteService instance.",
            },
        )

    endpoint = f"{base_url}/v2/directions/{payload.profile}/geojson"
    headers = {}
    if settings.routing_api_key:
        headers["Authorization"] = settings.routing_api_key

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            response = await client.post(
                endpoint,
                headers=headers,
                json={
                    "coordinates": [payload.origin, payload.destination],
                    "instructions": True,
                },
            )
            response.raise_for_status()
            provider_data = response.json()
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=504,
            detail={"code": "ROUTING_PROVIDER_TIMEOUT"},
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "code": "ROUTING_PROVIDER_ERROR",
                "provider_status": exc.response.status_code,
            },
        ) from exc
    except (httpx.RequestError, ValueError) as exc:
        raise HTTPException(
            status_code=502,
            detail={"code": "ROUTING_PROVIDER_UNAVAILABLE"},
        ) from exc

    features = provider_data.get("features") if isinstance(provider_data, dict) else None
    if not isinstance(features, list) or not features or not isinstance(features[0], dict):
        raise HTTPException(
            status_code=502,
            detail={"code": "ROUTING_PROVIDER_INVALID_RESPONSE"},
        )

    route_feature = features[0]
    geometry = route_feature.get("geometry")
    try:
        validate_geometry(geometry)
    except (GeoJSONValidationError, AttributeError) as exc:
        raise HTTPException(
            status_code=502,
            detail={"code": "ROUTING_PROVIDER_INVALID_GEOMETRY"},
        ) from exc

    properties = route_feature.get("properties")
    summary = properties.get("summary") if isinstance(properties, dict) else None
    if not isinstance(summary, dict):
        raise HTTPException(
            status_code=502,
            detail={"code": "ROUTING_PROVIDER_MISSING_SUMMARY"},
        )

    distance_m = summary.get("distance")
    duration_s = summary.get("duration")
    if (
        not isinstance(distance_m, (int, float))
        or not isinstance(duration_s, (int, float))
        or not math.isfinite(float(distance_m))
        or not math.isfinite(float(duration_s))
        or distance_m < 0
        or duration_s < 0
    ):
        raise HTTPException(
            status_code=502,
            detail={"code": "ROUTING_PROVIDER_INVALID_SUMMARY"},
        )

    profile_to_mode = {
        "driving-car": "car",
        "cycling-regular": "bicycle",
        "foot-walking": "foot",
    }
    mode_scope = profile_to_mode[payload.profile]

    async with pool.connection() as connection:
        cursor = await connection.execute(
            """
            SELECT id, name, rule_type, priority
            FROM gis_rules
            WHERE enabled = TRUE
              AND rule_type = 'deny'
              AND mode_scope IN ('all', %s)
              AND (valid_from IS NULL OR valid_from <= NOW())
              AND (valid_to IS NULL OR valid_to > NOW())
              AND ST_Intersects(
                    geom,
                    ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)
                  )
            ORDER BY priority DESC
            LIMIT 100
            """,
            (mode_scope, json.dumps(geometry, separators=(",", ":"))),
        )
        violations = await cursor.fetchall()

    if violations:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "ROUTE_BLOCKED_BY_GIS_RULES",
                "message": "Provider route intersects one or more active hard restrictions.",
                "violations": [
                    {
                        "rule_id": str(item[0]),
                        "name": item[1],
                        "rule_type": item[2],
                        "priority": item[3],
                    }
                    for item in violations
                ],
                "retryable": True,
            },
        )

    return {
        "type": "Feature",
        "geometry": geometry,
        "properties": {
            "distance_m": float(distance_m),
            "duration_s": float(duration_s),
            "provider": "openrouteservice",
            "profile": payload.profile,
            "gis_validation": "passed",
        },
    }
