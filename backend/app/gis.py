import hashlib
import json
import re
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field, field_validator
from psycopg.errors import UniqueViolation
from psycopg_pool import AsyncConnectionPool

from app.config import settings
from app.database import get_pool
from app.geojson_validation import (
    GeoJSONValidationError,
    parse_feature_collection,
    validate_geometry,
)


router = APIRouter(prefix="/gis", tags=["gis"])
SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{1,62}[a-z0-9]$")
RULE_TYPES = {"deny", "warn", "prefer", "speed_limit", "direction"}


class GISRuleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    rule_type: Literal["deny", "warn", "prefer", "speed_limit", "direction"]
    mode_scope: Literal["all", "car", "bicycle", "foot"] = "all"
    priority: int = Field(default=100, ge=0, le=10000)
    geometry: dict
    source_layer_id: str | None = None
    source_layer_version: str | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None

    @field_validator("geometry")
    @classmethod
    def check_geometry(cls, value):
        return validate_geometry(value)


@router.get("/layers")
async def list_layers(pool: AsyncConnectionPool = Depends(get_pool)):
    async with pool.connection() as connection:
        cursor = await connection.execute(
            """
            SELECT id, slug, name, source, source_version, geometry_type,
                   feature_count, checksum_sha256, created_at
            FROM gis_layers
            ORDER BY created_at DESC
            LIMIT 500
            """
        )
        rows = await cursor.fetchall()

    return [
        {
            "id": str(row[0]),
            "slug": row[1],
            "name": row[2],
            "source": row[3],
            "source_version": row[4],
            "geometry_type": row[5],
            "feature_count": row[6],
            "checksum_sha256": row[7],
            "created_at": row[8],
        }
        for row in rows
    ]


@router.post("/layers/import", status_code=status.HTTP_201_CREATED)
async def import_geojson_layer(
    file: UploadFile = File(...),
    slug: str = Form(...),
    name: str = Form(...),
    source: str = Form("user_upload"),
    source_version: str = Form("1"),
    pool: AsyncConnectionPool = Depends(get_pool),
):
    slug = slug.strip().lower()
    name = name.strip()
    if not SLUG_PATTERN.fullmatch(slug):
        raise HTTPException(
            status_code=422,
            detail="slug must be 3-64 lowercase letters, digits, underscores or hyphens",
        )
    if not 2 <= len(name) <= 160:
        raise HTTPException(status_code=422, detail="name length must be 2-160 characters")

    raw = await file.read(settings.max_geojson_bytes + 1)
    if len(raw) > settings.max_geojson_bytes:
        raise HTTPException(status_code=413, detail="GeoJSON upload exceeds the size limit")

    try:
        features = parse_feature_collection(raw, settings.max_geojson_features)
    except GeoJSONValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    digest = hashlib.sha256(raw).hexdigest()
    geometry_types = sorted({item["geometry"]["type"] for item in features})
    geometry_type = geometry_types[0] if len(geometry_types) == 1 else "Mixed"

    try:
        async with pool.connection() as connection:
            async with connection.transaction():
                existing = await connection.execute(
                    "SELECT id FROM gis_layers WHERE slug = %s",
                    (slug,),
                )
                if await existing.fetchone():
                    raise HTTPException(status_code=409, detail="layer slug already exists")

                layer_cursor = await connection.execute(
                    """
                    INSERT INTO gis_layers
                        (slug, name, source, source_version, geometry_type,
                         feature_count, checksum_sha256)
                    VALUES (%s, %s, %s, %s, %s, 0, %s)
                    RETURNING id
                    """,
                    (slug, name, source[:120], source_version[:120], geometry_type, digest),
                )
                layer_id = (await layer_cursor.fetchone())[0]

                rows = [
                    (
                        layer_id,
                        item["external_id"],
                        json.dumps(item["geometry"], separators=(",", ":")),
                        json.dumps(item["properties"], ensure_ascii=False),
                    )
                    for item in features
                ]
                await connection.executemany(
                    """
                    INSERT INTO gis_features
                        (layer_id, external_id, geom, properties)
                    VALUES (%s, %s, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), %s::jsonb)
                    """,
                    rows,
                )

                invalid_cursor = await connection.execute(
                    """
                    SELECT external_id, ST_IsValidReason(geom)
                    FROM gis_features
                    WHERE layer_id = %s AND NOT ST_IsValid(geom)
                    LIMIT 20
                    """,
                    (layer_id,),
                )
                invalid_geometries = await invalid_cursor.fetchall()
                if invalid_geometries:
                    details = [
                        {"external_id": item[0], "reason": item[1]}
                        for item in invalid_geometries
                    ]
                    raise HTTPException(
                        status_code=422,
                        detail={"code": "INVALID_GEOMETRY", "features": details},
                    )

                await connection.execute(
                    "UPDATE gis_layers SET feature_count = %s WHERE id = %s",
                    (len(features), layer_id),
                )
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="layer slug already exists") from exc
    finally:
        await file.close()

    return {
        "id": str(layer_id),
        "slug": slug,
        "feature_count": len(features),
        "geometry_type": geometry_type,
        "checksum_sha256": digest,
        "status": "imported",
    }


@router.post("/rules", status_code=status.HTTP_201_CREATED)
async def create_gis_rule(
    payload: GISRuleCreate,
    pool: AsyncConnectionPool = Depends(get_pool),
):
    geometry_type = payload.geometry["type"]
    if payload.rule_type in {"deny", "warn"} and geometry_type not in {
        "Polygon",
        "MultiPolygon",
    }:
        raise HTTPException(
            status_code=422,
            detail="deny and warn rules must use Polygon or MultiPolygon geometry",
        )
    if payload.valid_from and payload.valid_to and payload.valid_from >= payload.valid_to:
        raise HTTPException(status_code=422, detail="valid_to must be later than valid_from")

    async with pool.connection() as connection:
        async with connection.transaction():
            cursor = await connection.execute(
                """
                INSERT INTO gis_rules
                    (name, rule_type, mode_scope, priority, geom,
                     source_layer_id, source_layer_version, valid_from, valid_to)
                VALUES
                    (%s, %s, %s, %s,
                     ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326),
                     %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    payload.name,
                    payload.rule_type,
                    payload.mode_scope,
                    payload.priority,
                    json.dumps(payload.geometry, separators=(",", ":")),
                    payload.source_layer_id,
                    payload.source_layer_version,
                    payload.valid_from,
                    payload.valid_to,
                ),
            )
            rule_id = (await cursor.fetchone())[0]
            validity_cursor = await connection.execute(
                "SELECT ST_IsValid(geom), ST_IsValidReason(geom) FROM gis_rules WHERE id = %s",
                (rule_id,),
            )
            is_valid, reason = await validity_cursor.fetchone()
            if not is_valid:
                raise HTTPException(
                    status_code=422,
                    detail={"code": "INVALID_RULE_GEOMETRY", "reason": reason},
                )

    return {
        "id": str(rule_id),
        "name": payload.name,
        "rule_type": payload.rule_type,
        "mode_scope": payload.mode_scope,
        "status": "created",
    }
