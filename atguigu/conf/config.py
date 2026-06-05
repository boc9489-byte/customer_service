from pathlib import Path
from typing import Literal

from anyio.functools import lru_cache
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE_DIR = Path(__file__).resolve().parents[2]

ENV_FILE_PATH = ENV_FILE_DIR/".env"

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE_PATH,
        env_file_encoding="utf-8",
        extra='ignore'
    )
    llm_model: str
    llm_base_url: str
    llm_api_key: SecretStr
    commerce_api_base_url: str
    database_url: str
    app_host: str
    app_port: str
    app_env: Literal["local", "dev", "test", "prod"] = "local"


@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()

if __name__ == "__main__":
    print(get_settings().llm_model)
