"""Builds the five CRUD routes for a collection that belongs to a brand."""

# Annotations must stay real objects here: FastAPI reads the schema classes passed in.
import uuid

from fastapi import APIRouter, Response
from pydantic import BaseModel

from app.api.v1.common import LISTING, OWNED, PAGE_SIZE, Cursor, Limit, errors
from app.api.v1.presenters import page_of
from app.core.deps import DB, CurrentUser
from app.models import Competitor, Persona, Product
from app.schemas.api.common import PageResponse, PatchRequest
from app.services import brands as brands_service


def build_child_router(
    *,
    model: type[Persona] | type[Product] | type[Competitor],
    plural: str,
    singular: str,
    create_schema: type[BaseModel],
    update_schema: type[PatchRequest],
    response_schema: type[BaseModel],
    clearable: frozenset[str],
) -> APIRouter:
    router = APIRouter(prefix=f"/brands/{{brand_id}}/{plural}", tags=[plural])

    @router.get(
        "",
        name=f"list_{plural}",
        summary=f"List {plural}",
        description=f"The brand's {plural}, newest first.",
        response_model=PageResponse[response_schema],  # type: ignore[valid-type]
        responses=errors(*LISTING, "NOT_FOUND"),
    )
    async def list_items(
        brand_id: uuid.UUID,
        user: CurrentUser,
        db: DB,
        cursor: Cursor = None,
        limit: Limit = PAGE_SIZE,
    ) -> object:
        page = await brands_service.list_children(
            db, user.id, brand_id, model, cursor=cursor, limit=limit
        )
        return page_of(page, response_schema)

    @router.post(
        "",
        name=f"create_{singular}",
        status_code=201,
        summary=f"Add a {singular}",
        description=f"Adds a {singular} to the brand.",
        response_model=response_schema,
        responses=errors(*OWNED),
    )
    async def create_item(
        brand_id: uuid.UUID,
        body: create_schema,  # type: ignore[valid-type]
        user: CurrentUser,
        db: DB,
    ) -> object:
        data = body.model_dump()  # type: ignore[attr-defined]
        return await brands_service.create_child(db, user.id, brand_id, model, data)

    @router.get(
        "/{item_id}",
        name=f"get_{singular}",
        summary=f"Get a {singular}",
        description=f"One {singular}.",
        response_model=response_schema,
        responses=errors(*OWNED),
    )
    async def get_item(
        brand_id: uuid.UUID, item_id: uuid.UUID, user: CurrentUser, db: DB
    ) -> object:
        return await brands_service.get_child(db, user.id, brand_id, model, item_id)

    @router.patch(
        "/{item_id}",
        name=f"update_{singular}",
        summary=f"Update a {singular}",
        description="Partial update.",
        response_model=response_schema,
        responses=errors(*OWNED),
    )
    async def update_item(
        brand_id: uuid.UUID,
        item_id: uuid.UUID,
        body: update_schema,  # type: ignore[valid-type]
        user: CurrentUser,
        db: DB,
    ) -> object:
        changes = body.changes(clearable)  # type: ignore[attr-defined]
        return await brands_service.update_child(db, user.id, brand_id, model, item_id, changes)

    @router.delete(
        "/{item_id}",
        name=f"delete_{singular}",
        status_code=204,
        summary=f"Delete a {singular}",
        description=f"Removes the {singular}.",
        response_model=None,
        responses=errors(*OWNED),
    )
    async def delete_item(
        brand_id: uuid.UUID, item_id: uuid.UUID, user: CurrentUser, db: DB
    ) -> Response:
        await brands_service.delete_child(db, user.id, brand_id, model, item_id)
        return Response(status_code=204)

    return router
