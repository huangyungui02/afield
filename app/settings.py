"""应用配置：环境变量优先于项目根目录的 .env。"""

from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, StringConstraints, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.models.auth import Password, Username

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    initial_username: Username
    initial_password: Password
    jwt_secret_key: SecretStr = Field(min_length=32)
    database_url: SecretStr = Field(min_length=1)
    dbos_database_url: SecretStr | None = None
    dbos_retention_days: int = Field(default=7, ge=1)
    max_concurrent_runs: int = Field(default=4, ge=1)
    cors_origins: list[str] = Field(default_factory=list)
    travel_model: str = "qwen3.8-flash"
    compact_max_tokens: int = Field(default=500_000, ge=1)
    dashscope_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    dashscope_api_key: SecretStr = Field(
        validation_alias="DASHSCOPE_API_KEY", min_length=1
    )
    amap_maps_api_key: SecretStr = Field(
        validation_alias="AMAP_MAPS_API_KEY", min_length=1
    )
    amap_max_concurrent_calls: int = Field(default=3, ge=1)
    amap_jsapi_key: SecretStr = Field(validation_alias="AMAP_JSAPI_KEY", min_length=1)
    amap_jsapi_security_code: SecretStr = Field(
        validation_alias="AMAP_JSAPI_SECURITY_CODE", min_length=1
    )
    qweather_api_host: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1)
    ] = Field(validation_alias="QWEATHER_API_HOST")
    qweather_api_key: SecretStr = Field(
        validation_alias="QWEATHER_API_KEY", min_length=1
    )
    flyai_api_key: SecretStr = SecretStr("")
    logfire_token: SecretStr = SecretStr("")
    logfire_environment: str = "development"
    logfire_include_content: bool = False

    @field_validator("amap_jsapi_key", "amap_jsapi_security_code", mode="before")
    @classmethod
    def strip_jsapi_credentials(cls, value):
        return value.strip() if isinstance(value, str) else value
