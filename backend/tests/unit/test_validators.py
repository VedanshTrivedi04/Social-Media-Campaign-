"""Each platform limit at its boundary, banned claims, forbidden words, hooks and dates."""

from __future__ import annotations

from datetime import date

import pytest

from app.ai.fake import fixture
from app.ai.validators import (
    BrandRules,
    date_in_campaign,
    find_banned_claims,
    find_dont_words,
    find_duplicate_hooks,
    validate_post_content,
    validate_variant,
    x_length,
)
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

RULES = BrandRules()


def tags(count: int) -> list[str]:
    return [f"#tag{i}" for i in range(count)]


def yt(title: int = 10, description: int = 10) -> YouTubeVariant:
    return YouTubeVariant(title="t" * title, description="d" * description, tags=[])


def mail(subject: int) -> EmailVariant:
    return EmailVariant(subject=["s" * subject, "ok"], preview_text="p", body="b")


def ads(headline: int = 30, description: int = 90) -> GoogleAdsVariant:
    return GoogleAdsVariant(headlines=["h" * headline], descriptions=["d" * description])


@pytest.mark.parametrize(
    ("at_limit", "over_limit"),
    [
        (
            InstagramVariant(caption="a" * 2200, hashtags=[]),
            InstagramVariant(caption="a" * 2201, hashtags=[]),
        ),
        (
            InstagramVariant(caption="a", hashtags=tags(30)),
            InstagramVariant(caption="a", hashtags=tags(31)),
        ),
        (XVariant(tweets=["a" * 280]), XVariant(tweets=["ok", "a" * 281])),
        (
            LinkedInVariant(text="a" * 3000, hashtags=[]),
            LinkedInVariant(text="a" * 3001, hashtags=[]),
        ),
        (
            FacebookVariant(text="a" * 63206, link_headline=""),
            FacebookVariant(text="a" * 63207, link_headline=""),
        ),
        (yt(title=100), yt(title=101)),
        (yt(description=5000), yt(description=5001)),
        (ads(headline=30), ads(headline=31)),
        (ads(description=90), ads(description=91)),
        (mail(60), mail(61)),
        (
            WhatsAppVariant(message="a" * 1024, button_text=""),
            WhatsAppVariant(message="a" * 1025, button_text=""),
        ),
    ],
)
def test_platform_limits(at_limit: object, over_limit: object) -> None:
    assert validate_variant(at_limit, RULES).is_valid
    report = validate_variant(over_limit, RULES)
    assert not report.is_valid and report.issues


@pytest.mark.parametrize(("variant", "expected"), [(yt(title=71), "70"), (mail(51), "50")])
def test_soft_limits_warn_but_stay_valid(variant: object, expected: str) -> None:
    report = validate_variant(variant, RULES)
    assert report.is_valid
    assert report.issues[0].startswith("warning: ") and expected in report.issues[0]


def test_instagram_limit_includes_appended_hashtags() -> None:
    variant = InstagramVariant(caption="a" * 2195, hashtags=["#abcdef"])
    assert not validate_variant(variant, RULES).is_valid


def test_variant_list_caps_are_enforced_by_schema() -> None:
    with pytest.raises(ValueError):
        GoogleAdsVariant(headlines=["h"] * 16, descriptions=["d"])
    with pytest.raises(ValueError):
        GoogleAdsVariant(headlines=["h"], descriptions=["d"] * 5)


def test_unsupported_variant_type() -> None:
    with pytest.raises(TypeError):
        validate_variant(object(), RULES)


@pytest.mark.parametrize(
    "text",
    [
        "Results guaranteed!",
        "We are #1 in town",
        "India's number one tea",
        "The best in India",
        "100% natural",
        "This will cure your fatigue",
        "A risk-free trial",
        "Zero risk for you",
        "Clinically proven formula",
        "No side effects",
        "Lose 10 kg this month",
        "Assured returns every year",
        "Double your money",
        "Instant loan approval",
        "पक्की गारंटी",
    ],
)
def test_banned_claims_are_detected(text: str) -> None:
    assert find_banned_claims(text)


@pytest.mark.parametrize(
    "text",
    [
        "Secure checkout and curated picks",
        "Join the #100DaysOfTea challenge",
        "Over 1100% is not a claim we make",
        "Tag your #1stOrder",
        "A procurement guide",
    ],
)
def test_lookalikes_are_not_flagged(text: str) -> None:
    assert find_banned_claims(text) == []


def test_claim_supplied_by_brand_is_allowed_but_others_are_not() -> None:
    source = "Our tea is 100% natural."
    assert find_banned_claims("Enjoy 100% natural tea", source) == []
    assert find_banned_claims("100% natural and guaranteed", source) == ["guaranteed"]


def test_dont_words_match_whole_words_case_insensitively() -> None:
    assert find_dont_words("So CHEAP today", ["cheap"]) == ["cheap"]
    assert find_dont_words("The cheapest", ["cheap"]) == []
    assert find_dont_words("buy one get one free", ["get one free", "  "]) == ["get one free"]


def post_content(**overrides: object) -> PostContent:
    return PostContent.model_validate(fixture("post_content") | overrides)


@pytest.mark.parametrize(
    ("platform", "limit"),
    [
        (Platform.instagram, 2200),
        (Platform.x, 280),
        (Platform.linkedin, 3000),
        (Platform.whatsapp, 1024),
        (Platform.youtube, 5000),
    ],
)
def test_primary_caption_limits(platform: Platform, limit: int) -> None:
    captions = fixture("post_content")["captions"]
    captions[0]["text"] = "a" * (limit + 1)
    report = validate_post_content(post_content(captions=captions), platform, RULES)
    assert any("short caption" in e for e in report.errors)


def test_post_content_checks_hashtag_count_words_and_script() -> None:
    assert validate_post_content(post_content(), Platform.instagram, RULES).is_valid
    many = validate_post_content(post_content(hashtags=tags(31)), Platform.instagram, RULES)
    assert not many.is_valid
    script = fixture("post_content")["script"]
    script["scenes"][0]["voiceover"] = "Guaranteed to wake you"
    report = validate_post_content(
        post_content(script=script), Platform.instagram, BrandRules(("mornings",))
    )
    joined = " ".join(report.errors)
    assert "guaranteed" in joined and "mornings" in joined


def test_post_content_needs_one_of_each_caption_style() -> None:
    captions = fixture("post_content")["captions"]
    captions[1]["style"] = "short"
    with pytest.raises(ValueError, match="one each"):
        post_content(captions=captions)


def test_duplicate_hooks_ignore_case_punctuation_and_spacing() -> None:
    assert find_duplicate_hooks(["Why wait?", "why   wait", "Other"]) == ["why   wait"]
    assert find_duplicate_hooks(["a", "b"]) == []


def test_dates_within_campaign_range() -> None:
    start = date(2027, 1, 1)
    assert date_in_campaign(date(2027, 1, 1), start, 15)
    assert date_in_campaign(date(2027, 1, 15), start, 15)
    assert not date_in_campaign(date(2027, 1, 16), start, 15)
    assert not date_in_campaign(date(2026, 12, 31), start, 15)


def test_x_weighted_length() -> None:
    assert x_length("hello") == 5
    assert x_length("see https://example.com/a/very/long/path/indeed") == 4 + 23
    assert x_length("चाय") == 3  # Devanagari counts once
    assert x_length("茶🙂") == 4  # CJK and emoji count twice
