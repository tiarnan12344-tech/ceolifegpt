"""
Wili - the consolidated knowledge base.

``WiliEntry`` rows hold high-value distilled information produced by the
heavy-reasoning pipeline (currently GitHub repo research, eventually any
ingestion source). Each entry carries three 0..1 scores:

- ``trust_score``         - how much we trust the source.
- ``compatibility_score`` - how well it fits the user's stated infra goals.
- ``value_score``         - how much novel value the entry carries.

Callers typically filter on a minimum threshold of these scores when
surfacing entries to agents or to the UI.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Optional

import pydantic
from prisma.enums import WiliEntrySource
from prisma.models import WiliEntry

from backend.util.json import SafeJson

logger = logging.getLogger(__name__)


class WiliEntryModel(pydantic.BaseModel):
    id: str
    user_id: Optional[str]
    source: WiliEntrySource
    source_url: Optional[str]
    source_ref: Optional[str]
    title: str
    summary: str
    content: str
    trust_score: float
    compatibility_score: float
    value_score: float
    reasoning_notes: Optional[str]
    evaluated_goals: list[str]
    tags: list[str]
    metadata: dict[str, Any]
    is_retracted: bool
    github_research_job_id: Optional[str]
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_db(cls, row: WiliEntry) -> "WiliEntryModel":
        metadata = row.metadata if isinstance(row.metadata, dict) else {}
        return cls(
            id=row.id,
            user_id=row.userId,
            source=row.source,
            source_url=row.sourceUrl,
            source_ref=row.sourceRef,
            title=row.title,
            summary=row.summary,
            content=row.content,
            trust_score=row.trustScore,
            compatibility_score=row.compatibilityScore,
            value_score=row.valueScore,
            reasoning_notes=row.reasoningNotes,
            evaluated_goals=list(row.evaluatedGoals or []),
            tags=list(row.tags or []),
            metadata=metadata,
            is_retracted=row.isRetracted,
            github_research_job_id=row.gitHubResearchJobId,
            created_at=row.createdAt,
            updated_at=row.updatedAt,
        )


def _validate_score(name: str, value: float) -> float:
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be in [0, 1], got {value}")
    return value


async def create_wili_entry(
    *,
    source: WiliEntrySource,
    title: str,
    summary: str,
    content: str,
    trust_score: float,
    compatibility_score: float,
    value_score: float,
    reasoning_notes: Optional[str] = None,
    evaluated_goals: Optional[list[str]] = None,
    tags: Optional[list[str]] = None,
    source_url: Optional[str] = None,
    source_ref: Optional[str] = None,
    user_id: Optional[str] = None,
    github_research_job_id: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> WiliEntryModel:
    _validate_score("trust_score", trust_score)
    _validate_score("compatibility_score", compatibility_score)
    _validate_score("value_score", value_score)

    row = await WiliEntry.prisma().create(
        data={
            "userId": user_id,
            "source": source,
            "sourceUrl": source_url,
            "sourceRef": source_ref,
            "title": title,
            "summary": summary,
            "content": content,
            "trustScore": trust_score,
            "compatibilityScore": compatibility_score,
            "valueScore": value_score,
            "reasoningNotes": reasoning_notes,
            "evaluatedGoals": evaluated_goals or [],
            "tags": tags or [],
            "metadata": SafeJson(metadata or {}),
            "gitHubResearchJobId": github_research_job_id,
        }
    )
    logger.info("Ingested Wili entry %s (source=%s)", row.id, source)
    return WiliEntryModel.from_db(row)


async def get_wili_entry(
    entry_id: str, *, user_id: Optional[str] = None
) -> Optional[WiliEntryModel]:
    """Fetch a single entry. Public entries (userId NULL) are visible to all."""
    row = await WiliEntry.prisma().find_unique(where={"id": entry_id})
    if row is None or row.isRetracted:
        return None
    if row.userId is not None and user_id is not None and row.userId != user_id:
        return None
    return WiliEntryModel.from_db(row)


async def list_wili_entries(
    *,
    user_id: Optional[str] = None,
    source: Optional[WiliEntrySource] = None,
    min_trust_score: float = 0.0,
    min_compatibility_score: float = 0.0,
    min_value_score: float = 0.0,
    tag: Optional[str] = None,
    include_public: bool = True,
    limit: int = 50,
    offset: int = 0,
) -> list[WiliEntryModel]:
    """List entries visible to ``user_id``, applying score thresholds."""
    where: dict[str, Any] = {"isRetracted": False}

    if user_id is not None:
        if include_public:
            where["OR"] = [{"userId": user_id}, {"userId": None}]
        else:
            where["userId"] = user_id
    elif not include_public:
        # No user_id and not including public means nothing matches.
        return []
    else:
        where["userId"] = None

    if source is not None:
        where["source"] = source
    if min_trust_score > 0:
        where["trustScore"] = {"gte": min_trust_score}
    if min_compatibility_score > 0:
        where["compatibilityScore"] = {"gte": min_compatibility_score}
    if min_value_score > 0:
        where["valueScore"] = {"gte": min_value_score}
    if tag:
        where["tags"] = {"has": tag}

    rows = await WiliEntry.prisma().find_many(
        where=where,
        order=[{"valueScore": "desc"}, {"createdAt": "desc"}],
        take=limit,
        skip=offset,
    )
    return [WiliEntryModel.from_db(r) for r in rows]


async def retract_wili_entry(
    entry_id: str, *, user_id: Optional[str] = None
) -> Optional[WiliEntryModel]:
    """Soft-delete an entry. Only the owner (or admin via user_id=None) can retract."""
    where: dict[str, Any] = {"id": entry_id, "isRetracted": False}
    if user_id is not None:
        where["userId"] = user_id

    updated = await WiliEntry.prisma().update_many(
        where=where,
        data={"isRetracted": True, "retractedAt": datetime.now(timezone.utc)},
    )
    if updated == 0:
        return None
    row = await WiliEntry.prisma().find_unique(where={"id": entry_id})
    return WiliEntryModel.from_db(row) if row else None
