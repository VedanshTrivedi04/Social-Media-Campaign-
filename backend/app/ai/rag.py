"""Brand-voice retrieval: chunk, embed, store and search with pgvector.

Token counts are approximated as words and punctuation marks. That avoids a tokenizer
download and is precise enough for chunk sizing.
"""

from __future__ import annotations

import re
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import LLMClient
from app.db.session import SessionFactory
from app.models import BrandDocument
from app.models.enums import DocumentSource
from app.repositories import brands as brands_repo

CHUNK_TOKENS = 500
CHUNK_OVERLAP = 50
TOP_K = 5
_TOKEN = re.compile(r"[^\s\W]+|[^\w\s]", re.UNICODE)
_WORDISH = re.compile(r"\S+")


def count_tokens(text: str) -> int:
    return len(_TOKEN.findall(text))


def chunk_text(text: str, size: int = CHUNK_TOKENS, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split on whitespace boundaries into chunks of about `size` tokens with `overlap`."""
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")
    spans = [(m.start(), m.end(), max(1, count_tokens(m.group()))) for m in _WORDISH.finditer(text)]
    chunks: list[str] = []
    start = 0
    while start < len(spans):
        end, total = start, 0
        while end < len(spans) and (total + spans[end][2] <= size or end == start):
            total += spans[end][2]
            end += 1
        chunks.append(text[spans[start][0] : spans[end - 1][1]])
        if end >= len(spans):
            break
        back, carried = end, 0
        while back - 1 > start and carried + spans[back - 1][2] <= overlap:
            back -= 1
            carried += spans[back][2]
        start = back
    return chunks


async def embed_and_store(
    sessions: SessionFactory,
    llm: LLMClient,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    texts: list[str],
    source: DocumentSource,
    job_id: uuid.UUID | None = None,
) -> int:
    """Idempotent: re-storing the same chunk replaces it. Returns the chunk count."""
    chunks = list(dict.fromkeys(c for text in texts for c in chunk_text(text.strip())))
    if not chunks:
        return 0
    vectors = await llm.embed(chunks, job_id=job_id)
    async with sessions() as db:
        if await brands_repo.get_brand(db, user_id, brand_id) is None:
            return 0
        await brands_repo.delete_documents(db, user_id, brand_id, chunks)
        db.add_all(
            BrandDocument(
                brand_id=brand_id,
                source=source,
                content=chunk,
                embedding=vector,
                token_count=count_tokens(chunk),
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        )
        await db.commit()
    return len(chunks)


async def search(
    db: AsyncSession,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    query_vector: list[float],
    k: int = TOP_K,
) -> list[str]:
    documents = await brands_repo.similar_documents(db, user_id, brand_id, query_vector, k)
    return [d.content for d in documents]


async def retrieve_voice_examples(
    sessions: SessionFactory,
    llm: LLMClient,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    query: str,
    job_id: uuid.UUID | None = None,
) -> list[str]:
    async with sessions() as db:
        if not await brands_repo.has_documents(db, user_id, brand_id):
            return []
    vector = (await llm.embed([query], job_id=job_id))[0]
    async with sessions() as db:
        return await search(db, user_id, brand_id, vector)
