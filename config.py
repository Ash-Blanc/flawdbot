from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    discord_token: str
    forum_channel_id: int

    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str

    mistral_api_key: str
    redis_url: str = "redis://localhost:6379/0"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()