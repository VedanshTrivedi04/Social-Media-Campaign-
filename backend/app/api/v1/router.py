from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    assets,
    auth,
    billing,
    brands,
    campaigns,
    competitors,
    exports,
    files,
    health,
    jobs,
    me,
    personas,
    posts,
    products,
    templates,
    usage,
)

api_router = APIRouter(prefix="/api/v1")
for module in (
    health,
    auth,
    me,
    usage,
    brands,
    personas,
    products,
    competitors,
    assets,
    files,
    campaigns,
    exports,
    posts,
    jobs,
    billing,
    templates,
):
    api_router.include_router(module.router)
