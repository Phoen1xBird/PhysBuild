from pathlib import Path
from typing import Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_DIRECTORY = Path(__file__).resolve().parents[1] / "env"
COMMON_ENV_FILE = ENV_DIRECTORY / "common.env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file_encoding="utf-8", extra="ignore")

    physbuild_api_host: str = "127.0.0.1"
    physbuild_api_port: int = 8000
    max_upload_bytes: int = Field(default=32 * 1024 * 1024, gt=0)


class GatewaySettings(Settings):
    model_config = SettingsConfigDict(
        env_file=(COMMON_ENV_FILE, ENV_DIRECTORY / "local/gateway.env")
    )

    store_url: str = "http://127.0.0.1:8001"
    analyze_url: str = "http://127.0.0.1:8002"
    store_timeout_seconds: float = Field(default=90, gt=0)
    analyze_http_timeout_seconds: float = Field(default=45, gt=0)


class StoreSettings(Settings):
    model_config = SettingsConfigDict(
        env_file=(COMMON_ENV_FILE, ENV_DIRECTORY / "local/store.env")
    )

    physbuild_api_port: int = 8001
    store_db_path: Path = Path(".data/store.db")
    s3_endpoint_url: str = "http://127.0.0.1:9000"
    s3_bucket: str = "physbuild-artifacts"
    s3_region: str = "us-east-1"
    s3_access_key_id: str | None = None
    s3_secret_access_key: SecretStr | None = None
    s3_create_bucket: bool = False
    s3_read_timeout_seconds: float = Field(default=25, gt=0)
    store_lease_seconds: float = Field(default=120, gt=0)

    @model_validator(mode="after")
    def validate_credentials(self) -> Self:
        if bool(self.s3_access_key_id) != bool(self.s3_secret_access_key):
            raise ValueError("Укажите S3_ACCESS_KEY_ID и S3_SECRET_ACCESS_KEY вместе")
        return self


class AnalyzeSettings(Settings):
    model_config = SettingsConfigDict(
        env_file=(COMMON_ENV_FILE, ENV_DIRECTORY / "local/analyze.env")
    )

    physbuild_api_port: int = 8002
    analyze_db_path: Path = Path(".data/analyze.db")
    store_url: str = "http://127.0.0.1:8001"
    analysis_timeout_seconds: float = Field(default=35, gt=0)

