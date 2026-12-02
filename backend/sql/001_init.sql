CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS gis_layers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(160) NOT NULL,
    source VARCHAR(120) NOT NULL,
    source_version VARCHAR(120) NOT NULL,
    geometry_type VARCHAR(32) NOT NULL,
    srid SMALLINT NOT NULL DEFAULT 4326 CHECK (srid = 4326),
    feature_count INTEGER NOT NULL DEFAULT 0 CHECK (feature_count >= 0),
    checksum_sha256 CHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS gis_features (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    layer_id UUID NOT NULL REFERENCES gis_layers(id) ON DELETE CASCADE,
    external_id TEXT NOT NULL,
    geom geometry(Geometry, 4326) NOT NULL,
    properties JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (layer_id, external_id)
);

CREATE INDEX IF NOT EXISTS idx_gis_features_geom
    ON gis_features USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_gis_features_layer
    ON gis_features (layer_id);
CREATE INDEX IF NOT EXISTS idx_gis_features_properties
    ON gis_features USING GIN (properties);

CREATE TABLE IF NOT EXISTS gis_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(160) NOT NULL,
    rule_type VARCHAR(24) NOT NULL
        CHECK (rule_type IN ('deny', 'warn', 'prefer', 'speed_limit', 'direction')),
    mode_scope VARCHAR(16) NOT NULL DEFAULT 'all'
        CHECK (mode_scope IN ('all', 'car', 'bicycle', 'foot')),
    priority INTEGER NOT NULL DEFAULT 100 CHECK (priority >= 0),
    geom geometry(Geometry, 4326) NOT NULL,
    source_layer_id TEXT,
    source_layer_version TEXT,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    valid_from TIMESTAMPTZ,
    valid_to TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (valid_from IS NULL OR valid_to IS NULL OR valid_from < valid_to)
);

CREATE INDEX IF NOT EXISTS idx_gis_rules_geom
    ON gis_rules USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_gis_rules_active
    ON gis_rules (enabled, rule_type, mode_scope, valid_from, valid_to);

COMMENT ON TABLE gis_layers IS
    'Imported GIS datasets. Each import is immutable and identified by slug and source version.';
COMMENT ON TABLE gis_features IS
    'Normalized GeoJSON features stored in WGS84 (EPSG:4326).';
COMMENT ON TABLE gis_rules IS
    'Version-attributed GIS restrictions and advisory rules used by route validation.';
