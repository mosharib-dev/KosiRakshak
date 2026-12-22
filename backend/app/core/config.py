from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg2://kosi:kosi_dev_password@127.0.0.1:5433/kosirakshak"
    jwt_secret: str = "dev-only-change-me"
    jwt_expire_minutes: int = 60
    cors_origins: str = "http://localhost:5173"
    # LIVE | HISTORICAL | DEMO | UNAVAILABLE. Real-data label used when no demo rows are present.
    data_mode: str = "DEMO"
    upload_dir: str = "./data/uploads"
    max_upload_mb: int = 50
    photo_max_mb: int = 5  # per incident photo
    geotiff_max_mb: int = 100
    flood_model_weights: str = "ml/models/flood_unet.pt"  # relative to repository root; absent = no model
    rate_limit_enabled: bool = True


settings = Settings()
