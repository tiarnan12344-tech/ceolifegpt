"""Wili knowledge base API routes.

Read-only browse for the current user (their own entries + any public
entries), plus a retract endpoint so users can withdraw their own entries.

Wili entries are not directly creatable here - they are produced by the
research pipeline. The ``MANUAL`` source variant is reserved for admin /
worker tooling.
"""

from typing import Annotated, Optional

import autogpt_libs.auth as autogpt_auth_lib
from fastapi import APIRouter, HTTPException, Query, Security
from prisma.enums import WiliEntrySource

from backend.data import wili as wili_db

router = APIRouter(
    tags=["wili", "private"],
    dependencies=[Security(autogpt_auth_lib.requires_user)],
)


@router.get(
    "/entries",
    summary="List Wili knowledge base entries visible to the user",
)
async def list_entries(
    user_id: Annotated[str, Security(autogpt_auth_lib.get_user_id)],
    source: Optional[WiliEntrySource] = Query(default=None),
    min_trust_score: float = Query(default=0.0, ge=0.0, le=1.0),
    min_compatibility_score: float = Query(default=0.0, ge=0.0, le=1.0),
    min_value_score: float = Query(default=0.0, ge=0.0, le=1.0),
    tag: Optional[str] = Query(default=None),
    include_public: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[wili_db.WiliEntryModel]:
    return await wili_db.list_wili_entries(
        user_id=user_id,
        source=source,
        min_trust_score=min_trust_score,
        min_compatibility_score=min_compatibility_score,
        min_value_score=min_value_score,
        tag=tag,
        include_public=include_public,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/entries/{entry_id}",
    summary="Get a single Wili entry",
)
async def get_entry(
    entry_id: str,
    user_id: Annotated[str, Security(autogpt_auth_lib.get_user_id)],
) -> wili_db.WiliEntryModel:
    entry = await wili_db.get_wili_entry(entry_id, user_id=user_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Wili entry not found")
    return entry


@router.delete(
    "/entries/{entry_id}",
    summary="Retract one of the user's Wili entries",
)
async def retract_entry(
    entry_id: str,
    user_id: Annotated[str, Security(autogpt_auth_lib.get_user_id)],
) -> wili_db.WiliEntryModel:
    entry = await wili_db.retract_wili_entry(entry_id, user_id=user_id)
    if entry is None:
        raise HTTPException(
            status_code=404,
            detail="Wili entry not found, not owned by user, or already retracted",
        )
    return entry
