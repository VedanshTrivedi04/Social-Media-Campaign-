"""enable row level security on every table

Managed Postgres such as Supabase serves the `public` schema over a REST API. With row
level security on and no policies, those API roles can read nothing. The application
connects as the table owner, which is not subject to these (non-forced) policies.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "alembic_version",
    "assets",
    "audit_logs",
    "brand_documents",
    "brands",
    "calendar_posts",
    "campaign_strategies",
    "campaigns",
    "competitors",
    "credit_ledger",
    "email_tokens",
    "generation_jobs",
    "llm_calls",
    "payment_events",
    "personas",
    "plans",
    "platform_variants",
    "post_content_versions",
    "post_contents",
    "products",
    "refresh_tokens",
    "subscriptions",
    "templates",
    "users",
)


def upgrade() -> None:
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
