from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    discord_token: str
    forum_channel_id: int
    discord_webhook_url: str = None

    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str

    mistral_api_key: str
    redis_url: str = "redis://localhost:6379/0"

    # DSPy / LM configuration
    dspy_max_tokens: int = 4096
    dspy_temperature: float = 0.7
    dspy_cache_enabled: bool = False
    dspy_environment: str = "production"  # or "training"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()