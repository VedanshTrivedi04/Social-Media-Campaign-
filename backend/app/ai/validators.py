"""Deterministic checks on model output. Character counts are never taken from the model."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.models.enums import Platform
from app.schemas.llm.post import PostContent
from app.schemas.llm.variants import (
    EmailVariant,
    FacebookVariant,
    GoogleAdsVariant,
    InstagramVariant,
    LinkedInVariant,
    WhatsAppVariant,
    XVariant,
    YouTubeVariant,
)

INSTAGRAM_CAPTION_MAX = 2200
INSTAGRAM_HASHTAG_MAX = 30
X_TWEET_MAX = 280
LINKEDIN_MAX = 3000
FACEBOOK_MAX = 63206
YOUTUBE_TITLE_MAX = 100
YOUTUBE_TITLE_WARN = 70
YOUTUBE_DESCRIPTION_MAX = 5000
GOOGLE_HEADLINE_MAX = 30
GOOGLE_DESCRIPTION_MAX = 90
EMAIL_SUBJECT_MAX = 60
EMAIL_SUBJECT_WARN = 50
WHATSAPP_MAX = 1024

LIMIT_TEXT: dict[Platform, str] = {
    Platform.instagram: "caption including hashtags at most 2200 characters; at most 30 hashtags",
    Platform.facebook: "text at most 63206 characters",
    Platform.linkedin: "text including hashtags at most 3000 characters",
    Platform.x: "every tweet (and every caption) at most 280 characters",
    Platform.youtube: "title at most 100 characters (ideally 70); description at most 5000",
    Platform.whatsapp: "message at most 1024 characters",
    Platform.email: "each subject line at most 60 characters (ideally 50)",
    Platform.google_ads: "up to 15 headlines of at most 30 characters; "
    "up to 4 descriptions of at most 90 characters",
}

_PRIMARY_CAPTION_LIMITS: dict[Platform, int] = {
    Platform.instagram: INSTAGRAM_CAPTION_MAX,
    Platform.facebook: FACEBOOK_MAX,
    Platform.linkedin: LINKEDIN_MAX,
    Platform.x: X_TWEET_MAX,
    Platform.youtube: YOUTUBE_DESCRIPTION_MAX,
    Platform.whatsapp: WHATSAPP_MAX,
}

_BANNED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (label, re.compile(pattern, re.IGNORECASE))
    for label, pattern in (
        ("guaranteed", r"\b(?:guarantee[ds]?|guaranteeing)\b"),
        ("guaranteed (Hindi)", r"गारंटी(?:ड)?"),
        ("#1", r"(?<![\w&])#\s?1(?!\w)|\bnumber[\s-]one\b|\bno\.\s?1\b"),
        ("best in India", r"\bbest\s+in\s+india\b|\bindia['’]s\s+(?:best|no\.?\s?1)\b"),
        ("100%", r"(?<![\d.])100\s?(?:%|percent\b)"),
        ("cure", r"\b(?:cure[ds]?|curing)\b"),
        ("risk-free", r"\brisk[\s-]?free\b|\b(?:zero|no)[\s-]risk\b"),
        (
            "medical promise",
            r"\b(?:no side[\s-]?effects|clinically proven|doctor[\s-]recommended|"
            r"reverses? (?:diabetes|ageing|aging|hair loss)|heals? (?:your )?\w+|"
            r"lose \d+\s?(?:kg|kilos|pounds)\b|permanent (?:solution|relief|results))",
        ),
        (
            "financial promise",
            r"\b(?:assured returns?|fixed returns? of|double your (?:money|income)|"
            r"get rich|instant (?:loan )?approval|no[\s-]loss|earn ₹\s?[\d,]+)",
        ),
    )
)

WARNING_PREFIX = "warning: "


@dataclass(frozen=True)
class BrandRules:
    dont_words: tuple[str, ...] = ()
    claim_source: str = ""


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    char_count: int = 0

    @property
    def is_valid(self) -> bool:
        return not self.errors

    @property
    def issues(self) -> list[str]:
        return self.errors + [WARNING_PREFIX + w for w in self.warnings]


def _normalise(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def find_banned_claims(text: str, claim_source: str = "") -> list[str]:
    """Return labels of banned claims in `text` that the brand did not itself supply."""
    normalised = unicodedata.normalize("NFKC", text)
    source = _normalise(claim_source)
    found: list[str] = []
    for label, pattern in _BANNED_PATTERNS:
        for match in pattern.finditer(normalised):
            if _normalise(match.group(0)) not in source:
                found.append(label)
                break
    return found


def find_dont_words(text: str, dont_words: Iterable[str]) -> list[str]:
    haystack = _normalise(text)
    return [
        word
        for word in dont_words
        if word.strip() and re.search(rf"(?<!\w){re.escape(_normalise(word))}(?!\w)", haystack)
    ]


def check_text_rules(texts: Iterable[str], rules: BrandRules) -> list[str]:
    combined = "\n".join(texts)
    errors = [
        f"contains the unsupported claim '{label}'"
        for label in find_banned_claims(combined, rules.claim_source)
    ]
    errors.extend(
        f"uses the forbidden word '{word}'" for word in find_dont_words(combined, rules.dont_words)
    )
    return errors


def x_length(text: str) -> int:
    """X's weighted length: every URL is 23, and most emoji and CJK characters count twice."""
    urls = re.findall(r"https?://\S+", text)
    stripped = re.sub(r"https?://\S+", "", text)
    weight = 0
    for char in unicodedata.normalize("NFC", stripped):
        code = ord(char)
        single = code <= 4351 or 8192 <= code <= 8205 or 8208 <= code <= 8223
        weight += 1 if single or 8242 <= code <= 8247 else 2
    return weight + 23 * len(urls)


def _joined(text: str, hashtags: Sequence[str]) -> str:
    missing = [h for h in hashtags if h and h not in text]
    return f"{text}\n{' '.join(missing)}" if missing else text


def _hashtag_count(text: str) -> int:
    return len(re.findall(r"(?<![\w&])#(?=\w*[^\W\d])\w+", text))


def _too_long(errors: list[str], label: str, length: int, limit: int) -> None:
    if length > limit:
        errors.append(f"{label} is {length} characters; the limit is {limit}")


def validate_post_content(content: PostContent, platform: Platform, rules: BrandRules) -> Report:
    report = Report()
    limit = _PRIMARY_CAPTION_LIMITS.get(platform)
    for caption in content.captions:
        full = caption.text
        if platform == Platform.instagram:
            full = _joined(caption.text, content.hashtags)
            if (count := _hashtag_count(full)) > INSTAGRAM_HASHTAG_MAX:
                report.errors.append(
                    f"{caption.style} caption has {count} hashtags; the limit is "
                    f"{INSTAGRAM_HASHTAG_MAX}"
                )
        length = x_length(full) if platform == Platform.x else len(full)
        if limit:
            _too_long(report.errors, f"{caption.style} caption", length, limit)
    report.char_count = len(content.captions[0].text)
    brief = content.creative_brief
    texts = [c.text for c in content.captions] + [c.text for c in content.ctas]
    texts += [*content.hashtags, brief.text_on_image]
    if content.script:
        for scene in content.script.scenes:
            texts += [scene.voiceover, scene.on_screen_text]
    report.errors.extend(check_text_rules(texts, rules))
    report.errors = list(dict.fromkeys(report.errors))
    return report


type VariantModel = (
    InstagramVariant
    | FacebookVariant
    | LinkedInVariant
    | XVariant
    | YouTubeVariant
    | WhatsAppVariant
    | EmailVariant
    | GoogleAdsVariant
)


def validate_variant(variant: object, rules: BrandRules) -> Report:
    report = Report()
    errors, warnings = report.errors, report.warnings
    texts: list[str]
    match variant:
        case InstagramVariant():
            full = _joined(variant.caption, variant.hashtags)
            _too_long(errors, "caption", len(full), INSTAGRAM_CAPTION_MAX)
            if (count := _hashtag_count(full)) > INSTAGRAM_HASHTAG_MAX:
                errors.append(f"{count} hashtags; the limit is {INSTAGRAM_HASHTAG_MAX}")
            texts, report.char_count = [full], len(full)
        case FacebookVariant():
            _too_long(errors, "text", len(variant.text), FACEBOOK_MAX)
            texts, report.char_count = [variant.text, variant.link_headline], len(variant.text)
        case LinkedInVariant():
            full = _joined(variant.text, variant.hashtags)
            _too_long(errors, "text", len(full), LINKEDIN_MAX)
            texts, report.char_count = [full], len(full)
        case XVariant():
            for number, tweet in enumerate(variant.tweets, 1):
                _too_long(errors, f"tweet {number}", x_length(tweet), X_TWEET_MAX)
            texts = list(variant.tweets)
            report.char_count = sum(x_length(t) for t in variant.tweets)
        case YouTubeVariant():
            title = len(variant.title)
            _too_long(errors, "title", title, YOUTUBE_TITLE_MAX)
            if YOUTUBE_TITLE_WARN < title <= YOUTUBE_TITLE_MAX:
                warnings.append(f"title is {title} characters and may be truncated after 70")
            _too_long(errors, "description", len(variant.description), YOUTUBE_DESCRIPTION_MAX)
            texts = [variant.title, variant.description, *variant.tags]
            report.char_count = len(variant.description)
        case WhatsAppVariant():
            _too_long(errors, "message", len(variant.message), WHATSAPP_MAX)
            texts = [variant.message, variant.button_text]
            report.char_count = len(variant.message)
        case EmailVariant():
            for number, subject in enumerate(variant.subject, 1):
                size = len(subject)
                _too_long(errors, f"subject {number}", size, EMAIL_SUBJECT_MAX)
                if EMAIL_SUBJECT_WARN < size <= EMAIL_SUBJECT_MAX:
                    warnings.append(f"subject {number} is {size} characters; aim for 50 or fewer")
            texts = [*variant.subject, variant.preview_text, variant.body]
            report.char_count = len(variant.body)
        case GoogleAdsVariant():
            for number, headline in enumerate(variant.headlines, 1):
                _too_long(errors, f"headline {number}", len(headline), GOOGLE_HEADLINE_MAX)
            for number, text in enumerate(variant.descriptions, 1):
                _too_long(errors, f"description {number}", len(text), GOOGLE_DESCRIPTION_MAX)
            texts = [*variant.headlines, *variant.descriptions]
            report.char_count = sum(len(t) for t in texts)
        case _:
            raise TypeError(f"Unsupported variant type: {type(variant).__name__}")
    errors.extend(check_text_rules(texts, rules))
    return report


def hook_key(hook: str) -> str:
    return "".join(c for c in _normalise(hook) if c.isalnum() or c.isspace()).strip()


def find_duplicate_hooks(hooks: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    duplicates: list[str] = []
    for hook in hooks:
        key = hook_key(hook) or _normalise(hook)
        if key in seen:
            duplicates.append(hook)
        seen.add(key)
    return duplicates


def date_in_campaign(day: date, start: date, duration_days: int) -> bool:
    return start <= day <= start + timedelta(days=duration_days - 1)
