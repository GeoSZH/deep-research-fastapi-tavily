from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Deep Research"
    app_env: str = "development"

    openai_api_key: str
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4.1"

    tavily_api_key: str
    tavily_timeout_seconds: int = 120
    tavily_research_poll_seconds: int = 2
    tavily_research_max_polls: int = 30

    max_tool_call_rounds: int = 8
    tool_context_profile: str = "quality"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
