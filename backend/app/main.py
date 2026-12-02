from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from psycopg_pool import AsyncConnectionPool

from app.config import settings
from app.gis import router as gis_router
from app.routing import router as routing_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = AsyncConnectionPool(
        conninfo=settings.database_url,
        min_size=1,
        max_size=10,
        open=False,
    )
    await pool.open(wait=True)
    app.state.db_pool = pool
    try:
        yield
    finally:
        await pool.close()


app = FastAPI(
    title="Tehran Smart GIS Navigation API",
    description=(
        "MVP foundation for versioned GIS data, restriction rules, "
        "and routing-provider integration."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(gis_router, prefix="/api/v1")
app.include_router(routing_router, prefix="/api/v1")


@app.get("/health/live", tags=["health"])
async def live_health():
    return {"status": "alive"}


@app.get("/health/ready", tags=["health"])
async def ready_health():
    pool = getattr(app.state, "db_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="database pool is not initialized")

    try:
        async with pool.connection() as connection:
            cursor = await connection.execute(
                "SELECT PostGIS_Full_Version()"
            )
            row = await cursor.fetchone()
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="database or PostGIS is unavailable",
        ) from exc

    return {"status": "ready", "postgis": row[0]}
