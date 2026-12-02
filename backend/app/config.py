from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    database_url: str = "postgresql://gis:gis@localhost:5432/tehran_gis"
    routing_base_url: str = ""
    routing_api_key: str | None = None
    max_geojson_bytes: int = 10_000_000
    max_geojson_features: int = 20_000


settings = Settings()
