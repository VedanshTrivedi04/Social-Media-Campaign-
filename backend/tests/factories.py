"""factory-boy builders for request payloads."""

from __future__ import annotations

import factory


class BrandPayload(factory.DictFactory):
    name = factory.Sequence(lambda n: f"Chai Point {n}")
    industry = "Food and beverage"
    website = "https://chai.example.com"
    description = "Fresh chai delivered across Bengaluru"
    mission = "Better tea breaks"
    usp = "Brewed with whole spices"
    tone = factory.LazyFunction(
        lambda: {"formality": 35, "playfulness": 70, "notes": "Warm and friendly"}
    )
    colors = factory.LazyFunction(lambda: ["#0F766E"])
    do_words = factory.LazyFunction(lambda: ["fresh"])
    dont_words = factory.LazyFunction(lambda: ["cheap"])
    language_default = "english"


class PersonaPayload(factory.DictFactory):
    name = "Office goer"
    age_min = 22
    age_max = 40
    locations = factory.LazyFunction(lambda: ["Bengaluru"])
    interests = factory.LazyFunction(lambda: ["coffee breaks"])
    pain_points = factory.LazyFunction(lambda: ["stale office tea"])


class ProductPayload(factory.DictFactory):
    name = "Masala chai flask"
    category = "Beverage"
    price_inr = 249
    features = factory.LazyFunction(lambda: ["Stays hot for 3 hours"])
    benefits = factory.LazyFunction(lambda: ["No queue"])
    offer = "10% off the first order"
    landing_url = "https://chai.example.com/flask"


class CompetitorPayload(factory.DictFactory):
    name = "Tea Stall Co"
    url = "https://rival.example.com"
    notes = "Cheaper, slower"


class CampaignPayload(factory.DictFactory):
    name = factory.Sequence(lambda n: f"Winter push {n}")
    objective = "sales"
    start_date = "2027-10-20"
    budget_inr = 50000
    platforms = factory.LazyFunction(lambda: ["instagram", "email"])
    languages = factory.LazyFunction(lambda: ["english"])
    key_offer = "10% off the first order"
