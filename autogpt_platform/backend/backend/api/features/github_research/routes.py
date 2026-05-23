"""GitHub repository research routes.

Creating a research job:
- validates the GitHub repo reference
- persists a ``GitHubResearchJob`` row
- enqueues a ``GITHUB_REPO_RESEARCH`` task on the Task Board

A background worker drains the board, runs the heavy-reasoning pass against
the user's infrastructure goals, and calls back into
``backend.data.github_research.finalize_research_job`` to ingest qualifying
entries into Wili.
"""

from typing import Annotated, Optional

import autogpt_libs.auth as autogpt_auth_lib
import pydantic
from fastapi import APIRouter, HTTPException, Query, Security
from prisma.enums import GitHubResearchJobStatus

from backend.data import github_research as research_db

router = APIRouter(
    tags=["github-research", "private"],
    dependencies=[Security(autogpt_auth_lib.requires_user)],
)


class CreateResearchJobRequest(pydantic.BaseModel):
    repo: str = pydantic.Field(
        description=(
            "GitHub repo to research. Accepts either 'owner/name' or a full "
            "https://github.com/owner/name URL."
        )
    )
    infrastructure_goals: list[str] = pydantic.Field(
        default_factory=list,
        description=(
            "Free-form goals the reasoner aligns the repo against. Snapshot "
            "at job creation so re-runs are reproducible."
        ),
    )
    min_trust_score: float = pydantic.Field(default=0.5, ge=0.0, le=1.0)
    min_compatibility_score: float = pydantic.Field(default=0.5, ge=0.0, le=1.0)
    min_value_score: float = pydantic.Field(default=0.5, ge=0.0, le=1.0)
    priority: int = pydantic.Field(default=0, ge=0, le=10)


@router.post(
    "/jobs",
    summary="Queue a GitHub repository research job",
)
async def create_research_job(
    body: CreateResearchJobRequest,
    user_id: Annotated[str, Security(autogpt_auth_lib.get_user_id)],
) -> research_db.GitHubResearchJobModel:
    try:
        return await research_db.create_research_job(
            user_id=user_id,
            repo=body.repo,
            infrastructure_goals=body.infrastructure_goals,
            min_trust_score=body.min_trust_score,
            min_compatibility_score=body.min_compatibility_score,
            min_value_score=body.min_value_score,
            priority=body.priority,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get(
    "/jobs",
    summary="List GitHub research jobs for the current user",
)
async def list_research_jobs(
    user_id: Annotated[str, Security(autogpt_auth_lib.get_user_id)],
    status: Optional[GitHubResearchJobStatus] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[research_db.GitHubResearchJobModel]:
    return await research_db.list_research_jobs(
        user_id=user_id, status=status, limit=limit, offset=offset
    )


@router.get(
    "/jobs/{job_id}",
    summary="Get a single GitHub research job",
)
async def get_research_job(
    job_id: str,
    user_id: Annotated[str, Security(autogpt_auth_lib.get_user_id)],
) -> research_db.GitHubResearchJobModel:
    job = await research_db.get_research_job(job_id, user_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Research job not found")
    return job
