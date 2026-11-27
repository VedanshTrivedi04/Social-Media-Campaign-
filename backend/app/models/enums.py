from __future__ import annotations

from enum import StrEnum


class AuthProvider(StrEnum):
    email = "email"
    google = "google"


class EmailTokenPurpose(StrEnum):
    verify = "verify"
    reset = "reset"


class PlanCode(StrEnum):
    free = "free"
    pro = "pro"
    agency = "agency"


class SubscriptionStatus(StrEnum):
    created = "created"
    authenticated = "authenticated"
    active = "active"
    pending = "pending"
    halted = "halted"
    paused = "paused"
    cancelled = "cancelled"
    completed = "completed"
    expired = "expired"


class Platform(StrEnum):
    instagram = "instagram"
    facebook = "facebook"
    linkedin = "linkedin"
    x = "x"
    youtube = "youtube"
    whatsapp = "whatsapp"
    email = "email"
    google_ads = "google_ads"


class Language(StrEnum):
    english = "english"
    hindi = "hindi"
    hinglish = "hinglish"


class Objective(StrEnum):
    awareness = "awareness"
    leads = "leads"
    sales = "sales"
    launch = "launch"
    engagement = "engagement"
    app_installs = "app_installs"
    event = "event"
    festive = "festive"


class CampaignStatus(StrEnum):
    draft = "draft"
    generating = "generating"
    ready = "ready"
    active = "active"
    completed = "completed"
    failed = "failed"


class PostFormat(StrEnum):
    reel = "reel"
    carousel = "carousel"
    static = "static"
    story = "story"
    thread = "thread"
    tweet = "tweet"
    video = "video"
    email = "email"
    ad = "ad"
    broadcast = "broadcast"


class FunnelStage(StrEnum):
    awareness = "awareness"
    consideration = "consideration"
    conversion = "conversion"
    retention = "retention"


class PostStatus(StrEnum):
    draft = "draft"
    review = "review"
    approved = "approved"
    scheduled = "scheduled"
    posted = "posted"


class StrategyAuthor(StrEnum):
    ai = "ai"
    user = "user"


class VersionSource(StrEnum):
    ai = "ai"
    user = "user"
    ai_edit = "ai_edit"


class DocumentSource(StrEnum):
    website = "website"
    upload = "upload"
    past_post = "past_post"


class AssetKind(StrEnum):
    logo = "logo"
    product = "product"
    creative = "creative"
    export = "export"


class AssetSource(StrEnum):
    upload = "upload"
    ai = "ai"


class JobType(StrEnum):
    campaign = "campaign"
    strategy = "strategy"
    post = "post"
    ai_edit = "ai_edit"
    variants = "variants"
    image = "image"
    autofill = "autofill"
    voice_ingest = "voice_ingest"
    export = "export"


class JobStatus(StrEnum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    cancelled = "cancelled"


ACTIVE_JOB_STATUSES = (JobStatus.queued, JobStatus.running)
TERMINAL_JOB_STATUSES = (JobStatus.succeeded, JobStatus.failed, JobStatus.cancelled)
