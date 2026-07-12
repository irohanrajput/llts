from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "llts"
    env: str = "local"
    port: int = 8000
    database_url: str
    jwt_secret: str
    jwt_ttl_min: int = 60 * 24

    gemini_api_key: str = ""  # unset: the LLM pass is skipped, nothing else changes
    gemini_model: str = "gemini-2.5-flash"


settings = Settings()
