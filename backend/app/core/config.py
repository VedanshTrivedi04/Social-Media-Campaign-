"""Application settings. Every environment variable is documented in `.env.example`."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Provider = Literal["claude", "openai", "gemini", "groq"]
EmbeddingProvider = Literal["openai", "gemini"]

DEFAULT_API_BASE_URL = "http://localhost:8000"

# Only acceptable outside production; `validate_runtime` rejects them in prod.
DEV_JWT_SECRET = "dev-only-insecure-jwt-secret-change-me-0123456789"  # noqa: S105
DEV_S3_CREDENTIAL = "minioadmin"


def _encode_password(location: str) -> str:
    """Percent-encode characters such as `@ # / ?` in a pasted password.

    The last `@` separates the credentials from the host. `%` is left alone so that a
    password which is already encoded is not encoded twice.
    """
    credentials, at, host = location.rpartition("@")
    if not at:
        return location
    user, colon, password = credentials.partition(":")
    return f"{user}{colon}{quote(password, safe='%!$&()*+,;=-._~')}@{host}"


def normalise_database_url(url: str) -> str:
    """Accept the connection string a provider shows and make it usable with asyncpg.

    `postgresql://` gains the asyncpg driver, libpq's `sslmode` becomes `ssl`, and
    Supabase hosts always use TLS.
    """
    scheme, separator, rest = url.partition("://")
    if not separator or scheme not in ("postgres", "postgresql", "postgresql+asyncpg"):
        return url
    parts = urlsplit(f"postgresql+asyncpg://{_encode_password(rest)}")
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    if mode := query.pop("sslmode", ""):
        query.setdefault("ssl", mode)
    host = parts.hostname or ""
    if host.endswith((".supabase.com", ".supabase.co")):
        query.setdefault("ssl", "require")
    return urlunsplit(parts._replace(query=urlencode(query)))


class ModelPrice(BaseSettings):
    """USD per one million tokens."""

    input: float = 0.0
    output: float = 0.0


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # --- runtime ---
    # "staging" is for a public deployment that is still being tested: every security
    # requirement applies, but billing, email delivery and live models are optional.
    app_env: Literal["dev", "test", "staging", "prod"] = "dev"
    debug: bool = False
    log_level: str = "INFO"
    api_base_url: str = DEFAULT_API_BASE_URL
    # Set by Render itself; used as the public API URL when API_BASE_URL is not given.
    render_external_url: str = ""
    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173"

    # --- data stores ---
    database_url: str = "postgresql+asyncpg://planner:planner@localhost:5433/planner"
    # When set, used instead of DATABASE_URL (for example a Supabase connection string).
    # docker compose pins DATABASE_URL to its own Postgres, so external databases go here.
    external_database_url: SecretStr = SecretStr("")
    db_pool_size: int = 10
    db_max_overflow: int = 10
    redis_url: str = "redis://localhost:6380/0"

    # --- auth ---
    jwt_secret: SecretStr = SecretStr(DEV_JWT_SECRET)
    jwt_access_ttl_min: int = 15
    jwt_refresh_ttl_days: int = 30
    email_verify_ttl_hours: int = 48
    password_reset_ttl_min: int = 30
    cookie_secure: bool = True
    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    google_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"

    # --- email ---
    email_backend: Literal["console", "smtp", "resend"] = "console"
    email_from: str = "Campaign Planner <no-reply@example.com>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_starttls: bool = True
    resend_api_key: SecretStr = SecretStr("")

    # --- LLM ---
    llm_mode: Literal["live", "fake"] = "live"
    llm_primary: Provider = "claude"
    llm_fallback: Provider | None = "openai"
    embedding_provider: EmbeddingProvider = "openai"
    anthropic_api_key: SecretStr = SecretStr("")
    openai_api_key: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")
    groq_api_key: SecretStr = SecretStr("")
    groq_base_url: str = "https://api.groq.com/openai/v1"
    # json_schema needs a Groq model that supports it; json_object works on more models.
    groq_structured_mode: Literal["json_schema", "json_object"] = "json_schema"
    # Groq counts requested output tokens against the per-minute limit.
    groq_max_output_tokens: int = Field(8000, ge=256)
    # Sent only when set; for reasoning models (for example "low").
    groq_reasoning_effort: str = ""
    # Model names are configuration only; there are no defaults in code.
    claude_model_strong: str = ""
    claude_model_fast: str = ""
    openai_model_strong: str = ""
    openai_model_fast: str = ""
    gemini_model_strong: str = ""
    gemini_model_fast: str = ""
    groq_model_strong: str = ""
    groq_model_fast: str = ""
    openai_embedding_model: str = ""
    gemini_embedding_model: str = ""
    claude_send_temperature: bool = False
    openai_send_temperature: bool = True
    gemini_send_temperature: bool = True
    groq_send_temperature: bool = True
    claude_server_fallback: bool = True
    claude_max_concurrency: int = Field(5, ge=1)
    openai_max_concurrency: int = Field(5, ge=1)
    gemini_max_concurrency: int = Field(5, ge=1)
    groq_max_concurrency: int = Field(2, ge=1)
    llm_timeout_sec: float = 120.0
    llm_max_retries: int = Field(3, ge=0)
    llm_retry_base_delay_sec: float = 1.0
    # Longest "retry-after" from a rate-limited provider that is worth waiting for.
    llm_max_retry_after_sec: float = 60.0
    llm_pricing: dict[str, dict[str, float]] = Field(default_factory=dict)
    usd_to_inr: float = 85.0
    post_concurrency: int = Field(5, ge=1)

    # --- image generation ---
    feature_image_generation: bool = False
    image_model: str = ""
    image_size: str = "1024x1024"

    # --- file storage ---
    # "database" keeps files in PostgreSQL; "s3" uses an S3-compatible service.
    storage_backend: Literal["database", "s3"] = "database"
    s3_endpoint: str = "http://localhost:9000"
    s3_public_endpoint: str = ""
    s3_region: str = "us-east-1"
    s3_bucket: str = "planner"
    s3_access_key: str = DEV_S3_CREDENTIAL
    s3_secret_key: SecretStr = SecretStr(DEV_S3_CREDENTIAL)
    presign_ttl_sec: int = 900
    max_upload_bytes: int = 10 * 1024 * 1024

    # --- billing ---
    razorpay_key_id: str = ""
    razorpay_key_secret: SecretStr = SecretStr("")
    razorpay_webhook_secret: SecretStr = SecretStr("")
    razorpay_plan_id_pro: str = ""
    razorpay_plan_id_agency: str = ""
    razorpay_total_billing_cycles: int = 120

    # --- credit costs ---
    credit_cost_campaign: int = 10
    credit_cost_strategy: int = 2
    credit_cost_post: int = 1
    credit_cost_ai_edit: int = 1
    credit_cost_variants: int = 1
    credit_cost_image: int = 3
    credit_cost_autofill: int = 1
    credit_cost_voice_ingest: int = 0
    credit_cost_export: int = 0

    # --- limits ---
    rate_limit_enabled: bool = True
    rate_limit_auth_per_min: int = 10
    rate_limit_generate_per_min: int = 5
    rate_limit_general_per_min: int = 120
    pdf_sync_timeout_sec: float = 2.0
    sse_heartbeat_sec: float = 15.0
    sse_max_duration_sec: float = 900.0
    campaign_soft_time_limit_sec: int = 600
    campaign_hard_time_limit_sec: int = 660
    stuck_job_minutes: int = 15
    stale_queued_job_minutes: int = 60

    # --- observability ---
    sentry_dsn: str = ""
    sentry_traces_sample_rate: float = 0.0
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")
    langfuse_host: str = "https://cloud.langfuse.com"

    @field_validator("llm_fallback", mode="before")
    @classmethod
    def blank_fallback_means_none(cls, value: object) -> object:
        return None if value == "" else value

    @model_validator(mode="after")
    def resolve_api_base_url(self) -> Settings:
        if self.api_base_url in ("", DEFAULT_API_BASE_URL):
            self.api_base_url = self.render_external_url or DEFAULT_API_BASE_URL
        return self

    @model_validator(mode="after")
    def resolve_database_url(self) -> Settings:
        chosen = self.external_database_url.get_secret_value().strip() or self.database_url
        self.database_url = normalise_database_url(chosen)
        return self

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"

    @property
    def is_public(self) -> bool:
        return self.app_env in ("staging", "prod")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def providers_in_use(self) -> list[Provider]:
        providers: list[Provider] = [self.llm_primary]
        if self.llm_fallback and self.llm_fallback != self.llm_primary:
            providers.append(self.llm_fallback)
        return providers

    def api_key_for(self, provider: Provider) -> str:
        keys: dict[Provider, SecretStr] = {
            "claude": self.anthropic_api_key,
            "openai": self.openai_api_key,
            "gemini": self.gemini_api_key,
            "groq": self.groq_api_key,
        }
        return keys[provider].get_secret_value()

    def model_for(self, provider: Provider, tier: Literal["strong", "fast"]) -> str:
        if self.llm_mode == "fake":
            return f"fake-{tier}"
        value: str = getattr(self, f"{provider}_model_{tier}")
        return value

    def embedding_model(self) -> str:
        if self.llm_mode == "fake":
            return "fake-embedding"
        value: str = getattr(self, f"{self.embedding_provider}_embedding_model")
        return value

    def sends_temperature(self, provider: Provider) -> bool:
        value: bool = getattr(self, f"{provider}_send_temperature")
        return value

    def concurrency_for(self, provider: Provider) -> int:
        value: int = getattr(self, f"{provider}_max_concurrency")
        return value

    def credit_cost(self, job_type: str) -> int:
        costs = {
            "campaign": self.credit_cost_campaign,
            "strategy": self.credit_cost_strategy,
            "post": self.credit_cost_post,
            "ai_edit": self.credit_cost_ai_edit,
            "variants": self.credit_cost_variants,
            "image": self.credit_cost_image,
            "autofill": self.credit_cost_autofill,
            "voice_ingest": self.credit_cost_voice_ingest,
            "export": self.credit_cost_export,
        }
        return costs[job_type]

    def security_problems(self) -> list[str]:
        """Reasons this configuration must not be reachable from the internet."""
        problems: list[str] = []
        if self.debug:
            problems.append("DEBUG must be false")
        secret = self.jwt_secret.get_secret_value()
        if secret == DEV_JWT_SECRET or len(secret) < 32:
            problems.append("JWT_SECRET must be a unique value of at least 32 characters")
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true")
        credentials = (self.s3_access_key, self.s3_secret_key.get_secret_value())
        if self.storage_backend == "s3" and DEV_S3_CREDENTIAL in credentials:
            problems.append("S3_ACCESS_KEY/S3_SECRET_KEY must not use development defaults")
        if "*" in self.cors_origin_list:
            problems.append("CORS_ORIGINS must not contain '*'")
        return problems

    def production_problems(self) -> list[str]:
        """Reasons this configuration must not serve production traffic."""
        problems = self.security_problems()
        if self.llm_mode != "live":
            problems.append("LLM_MODE must be 'live'")
        required = {
            "RAZORPAY_KEY_ID": self.razorpay_key_id,
            "RAZORPAY_KEY_SECRET": self.razorpay_key_secret.get_secret_value(),
            "RAZORPAY_WEBHOOK_SECRET": self.razorpay_webhook_secret.get_secret_value(),
            "RAZORPAY_PLAN_ID_PRO": self.razorpay_plan_id_pro,
            "RAZORPAY_PLAN_ID_AGENCY": self.razorpay_plan_id_agency,
        }
        if self.llm_mode == "live":
            for provider in self.providers_in_use:
                key_name = "ANTHROPIC" if provider == "claude" else provider.upper()
                required[f"{key_name}_API_KEY"] = self.api_key_for(provider)
                for tier in ("strong", "fast"):
                    name = f"{provider}_model_{tier}"
                    required[name.upper()] = getattr(self, name)
            embed_key = f"{self.embedding_provider.upper()}_API_KEY"
            required[embed_key] = self.api_key_for(self.embedding_provider)
            required[f"{self.embedding_provider.upper()}_EMBEDDING_MODEL"] = getattr(
                self, f"{self.embedding_provider}_embedding_model"
            )
        if self.feature_image_generation:
            required["IMAGE_MODEL"] = self.image_model
            required["OPENAI_API_KEY"] = self.openai_api_key.get_secret_value()
        if self.email_backend == "console":
            problems.append("EMAIL_BACKEND must be 'smtp' or 'resend'")
        elif self.email_backend == "smtp":
            required["SMTP_HOST"] = self.smtp_host
        else:
            required["RESEND_API_KEY"] = self.resend_api_key.get_secret_value()
        problems.extend(f"{name} is required" for name, value in required.items() if not value)
        return problems

    @model_validator(mode="after")
    def validate_runtime(self) -> Settings:
        if self.is_public:
            problems = self.production_problems() if self.is_prod else self.security_problems()
            if problems:
                raise ValueError(f"Refusing to start in {self.app_env}: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
