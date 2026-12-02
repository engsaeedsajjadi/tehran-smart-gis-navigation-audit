# MVP Backend

FastAPI + PostgreSQL/PostGIS foundation for the Tehran navigation project.

## Run locally with Docker

1. Copy the environment template:

   ```bash
   cp .env.example .env
   ```

2. Start the services:

   ```bash
   docker compose up --build
   ```

3. Open API documentation at http://localhost:8000/docs.

The initial SQL schema is loaded when the PostgreSQL data volume is first created. To rebuild a disposable local database from scratch, run:

```bash
docker compose down -v
docker compose up --build
```

This deletes the local database volume. Do not use that command against a database containing data you need.

## Main endpoints

- `GET /health/live`: process liveness.
- `GET /health/ready`: PostgreSQL/PostGIS readiness.
- `GET /api/v1/gis/layers`: imported GIS layer metadata.
- `POST /api/v1/gis/layers/import`: multipart GeoJSON FeatureCollection import.
- `POST /api/v1/gis/rules`: create a version-attributed GIS rule.
- `POST /api/v1/routing/route`: request an ORS route and validate it against active hard restrictions.

### Import a GeoJSON layer

```bash
curl -X POST http://localhost:8000/api/v1/gis/layers/import \
  -F "slug=tehran-roads-v1" \
  -F "name=Tehran roads" \
  -F "source=municipal-gis" \
  -F "source_version=2026-12" \
  -F "file=@roads.geojson;type=application/geo+json"
```

GeoJSON coordinates must be WGS84 longitude/latitude (EPSG:4326). The importer validates structure and coordinate bounds, stores original feature properties, checks geometry validity in PostGIS, calculates a SHA-256 checksum, and rejects duplicate layer slugs. Each import is a new immutable layer; do not overwrite an existing slug.

### Configure routing

Set `ROUTING_BASE_URL` to the base URL of a reachable self-hosted OpenRouteService instance and set `ROUTING_API_KEY` if that instance requires it. Example request coordinates use longitude first, then latitude:

```json
{
  "origin": [51.3890, 35.6892],
  "destination": [51.4200, 35.7200],
  "profile": "driving-car"
}
```

The API rejects a route if it intersects an active `deny` rule applicable to the selected mode. It does not yet ask ORS to calculate an alternative around that rule. A 409 response means the returned candidate was blocked and must not be shown as a valid route.

## Development tests

From the repository root:

```bash
cd backend
python -m pip install -r requirements.txt
python -m pytest -q
```

## Important deployment boundary

This is a development MVP foundation, not a production-ready navigation service. Authentication/RBAC, rate limiting, audit trails, GIS source-specific ETL, address search, traffic ingestion, turn-by-turn mobile guidance, SOS delivery, observability, backup/restore, and production secrets management are not implemented yet. Do not expose the API publicly or use it for safety-critical navigation before those controls and field validation are complete.
