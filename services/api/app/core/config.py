"""Quantum Flow Technologies — Application Configuration Module.

Loads typed configuration from environment variables with safe development defaults.
"""

from typing import Annotated, Any

from pydantic import BeforeValidator, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_cors_origins(v: object) -> list[str]:
    """Parse CORS origins from a comma-separated string or list."""
    default_origins = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    if isinstance(v, str):
        v = v.strip()
        if not v:
            return default_origins
        if v.startswith("[") and v.endswith("]"):
            import json

            try:
                parsed = json.loads(v)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            except json.JSONDecodeError:
                pass
        return [origin.strip() for origin in v.split(",") if origin.strip()]
    if isinstance(v, list):
        return [str(origin).strip() for origin in v if str(origin).strip()]
    return default_origins


CorsOriginsType = Annotated[Any, BeforeValidator(_parse_cors_origins)]


def _normalize_database_url_async(v: object) -> str:
    """Ensure database_url uses asyncpg driver prefix for async SQLAlchemy."""
    url = str(v).strip()
    if url.startswith("postgres://"):
        return "postgresql+asyncpg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+asyncpg://" + url[len("postgresql://") :]
    if url.startswith("postgresql+psycopg2://"):
        return "postgresql+asyncpg://" + url[len("postgresql+psycopg2://") :]
    return url


def _normalize_database_url_sync(v: object) -> str:
    """Ensure database_url_sync uses psycopg2 driver prefix for synchronous Alembic/scripts."""
    url = str(v).strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    if url.startswith("postgresql+asyncpg://"):
        return "postgresql+psycopg2://" + url[len("postgresql+asyncpg://") :]
    return url


DatabaseUrlAsyncType = Annotated[str, BeforeValidator(_normalize_database_url_async)]
DatabaseUrlSyncType = Annotated[str, BeforeValidator(_normalize_database_url_sync)]


class Settings(BaseSettings):
    """Application settings derived from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application & Environment Metadata
    app_env: str = Field(default="local", description="Runtime environment profile")
    app_name: str = Field(
        default="quantum-flow-pqc-platform", description="Canonical application identifier"
    )
    app_version: str = Field(default="0.1.0", description="SemVer application version")
    api_v1_prefix: str = Field(default="/api/v1", description="Prefix for version 1 API endpoints")
    log_level: str = Field(default="INFO", description="Log level verbosity")

    # Host & Port Binding
    api_host: str = Field(default="127.0.0.1", description="Bind address for the API server")
    api_port: int = Field(default=8000, description="Listening TCP port for the API server")

    # Persistence & Caching
    database_url: DatabaseUrlAsyncType = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/quantum_flow_dev",
        description="Async connection URL for PostgreSQL database",
    )
    database_url_sync: DatabaseUrlSyncType = Field(
        default="postgresql+psycopg2://postgres:postgres@localhost:5432/quantum_flow_dev",
        description="Synchronous connection URL for Alembic migrations and tooling",
    )
    redis_url: str = Field(
        default="redis://127.0.0.1:6379/0",
        description="Connection URL for Redis task broker and caching",
    )
    staging_dir: str = Field(
        default="./staging_data",
        description="Path to staged archive storage volume",
    )
    scratch_dir: str = Field(
        default="./scratch",
        description="Path to isolated worker scratch directory",
    )

    # Security & Access Controls
    cors_origins: CorsOriginsType = Field(
        default=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        description="Allowed CORS origin URLs for browser clients",
    )
    scan_allow_private_networks: bool = Field(
        default=False,
        description="Allow scanning RFC 1918 private subnets (Strictly False in production)",
    )
    scan_allowed_ports: list[int] = Field(
        default=[443, 8443],
        description="Permitted TCP ports for network TLS inspection",
    )
    scan_default_timeout_seconds: int = Field(
        default=10, description="Default socket connection timeout in seconds"
    )
    scan_max_timeout_seconds: int = Field(
        default=30, description="Maximum bounded timeout for scan jobs in seconds"
    )

    # Authentication & JWT Configuration
    jwt_secret_key: str = Field(
        default="quantumflow-insecure-dev-secret-do-not-use-in-production-32bytes-min!",
        description="Cryptographic secret key for signing and verifying HMAC JWT tokens",
    )
    jwt_algorithm: str = Field(
        default="HS256",
        description="Default signing algorithm (HS256, RS256, ES256)",
    )
    jwt_allowed_algorithms: list[str] = Field(
        default=["HS256", "RS256", "ES256"],
        description="Strict whitelist of accepted token signing algorithms",
    )
    jwt_issuer: str | None = Field(
        default="quantum-flow-pqc-platform",
        description="Expected token issuer (iss claim); validated if configured",
    )
    jwt_audience: str | None = Field(
        default="quantum-flow-api",
        description="Expected token audience (aud claim); validated if configured",
    )
    jwt_access_token_expire_minutes: int = Field(
        default=60,
        description="Default lifespan for newly minted access tokens in minutes",
    )
    jwt_public_key: str | None = Field(
        default=None,
        description="Optional PEM public key for verifying asymmetric RS256/ES256 tokens",
    )
    trusted_api_keys: dict[str, Any] = Field(
        default_factory=dict,
        description="Configured API keys mapping key_id to client identity attributes",
    )

    # Engine & Catalogue Versions
    allow_test_targets_only: bool = Field(
        default=False,
        description="Strict safety flag restricting scans to RFC 5737 / RFC 3849 testnets",
    )
    collector_version: str = Field(
        default="1.0.0-sprint0", description="Collector version identifier stamped on observations"
    )
    risk_ruleset_version: str = Field(
        default="2026.11-draft", description="Ruleset version used for quantum risk evaluation"
    )

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        """Strict fail-closed startup validation for production and staging environments."""
        env = self.app_env.lower()
        if env in ("production", "staging"):
            insecure_secret = (
                "quantumflow-insecure-dev-secret-do-not-use-in-production-32bytes-min!"
            )
            if (
                not self.jwt_secret_key
                or self.jwt_secret_key == insecure_secret
                or len(self.jwt_secret_key) < 32
            ):
                raise ValueError(
                    "Production/staging requires a strong, explicit JWT_SECRET_KEY "
                    "with minimum 32 characters (256 bits)."
                )

            if "*" in self.cors_origins:
                raise ValueError(
                    "Wildcard CORS origin '*' is strictly prohibited in production/staging environments."
                )

            if self.scan_allow_private_networks:
                raise ValueError(
                    "SCAN_ALLOW_PRIVATE_NETWORKS cannot be enabled in production environments."
                )
        return self


settings = Settings()
