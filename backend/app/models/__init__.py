"""Importing this package registers every table on `Base.metadata`."""

from app.models.asset import Asset
from app.models.audit import AuditLog
from app.models.billing import CreditLedger, PaymentEvent, Plan, Subscription
from app.models.brand import Brand, BrandDocument, Competitor, Persona, Product
from app.models.campaign import (
    CalendarPost,
    Campaign,
    CampaignStrategyVersion,
    PlatformVariantRow,
    PostContentRow,
    PostContentVersion,
)
from app.models.job import GenerationJob, LLMCall
from app.models.stored_file import StoredFile
from app.models.template import Template
from app.models.user import EmailToken, RefreshToken, User

__all__ = [
    "Asset",
    "AuditLog",
    "Brand",
    "BrandDocument",
    "CalendarPost",
    "Campaign",
    "CampaignStrategyVersion",
    "Competitor",
    "CreditLedger",
    "EmailToken",
    "GenerationJob",
    "LLMCall",
    "PaymentEvent",
    "Persona",
    "Plan",
    "PlatformVariantRow",
    "PostContentRow",
    "PostContentVersion",
    "Product",
    "RefreshToken",
    "StoredFile",
    "Subscription",
    "Template",
    "User",
]
