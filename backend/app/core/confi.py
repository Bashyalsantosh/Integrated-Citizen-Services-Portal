from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Integrated Citizen Services Portal"
    environment: str = "development"
    database_url: str = "postgresql://portal:portal@db:5432/portal"
    redis_url: str = "redis://redis:6379/0"
    data_encryption_key: str = ""
    blind_index_key: str = ""

    model_config = SettingsConfigDict(extra="ignore")


settings = Settings()
