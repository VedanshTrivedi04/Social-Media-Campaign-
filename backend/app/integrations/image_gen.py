"""Creative image generation (feature-flagged)."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Protocol

from openai import AsyncOpenAI

from app.core.config import Settings


@dataclass
class GeneratedImage:
    data: bytes
    mime: str


class ImageGenerator(Protocol):
    async def generate(self, prompt: str) -> GeneratedImage: ...


class OpenAIImageGenerator:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def generate(self, prompt: str) -> GeneratedImage:
        async with AsyncOpenAI(
            api_key=self.settings.openai_api_key.get_secret_value(),
            timeout=self.settings.llm_timeout_sec,
        ) as client:
            response = await client.images.generate(
                model=self.settings.image_model,
                prompt=prompt,
                size=self.settings.image_size,
                n=1,
            )
        data = response.data[0].b64_json if response.data else None
        if not data:
            raise RuntimeError("Image provider returned no image data")
        return GeneratedImage(base64.b64decode(data), "image/png")


class PlaceholderImageGenerator:
    """Used when LLM_MODE=fake: returns a valid 1x1 PNG."""

    PNG = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhWMjWwAAAABJRU5E"
        "rkJggg=="
    )

    async def generate(self, prompt: str) -> GeneratedImage:
        return GeneratedImage(self.PNG, "image/png")


def build_image_generator(settings: Settings) -> ImageGenerator:
    if settings.llm_mode == "fake":
        return PlaceholderImageGenerator()
    return OpenAIImageGenerator(settings)
