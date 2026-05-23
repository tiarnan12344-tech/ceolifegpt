"""
GitHub repository research jobs.

A research job represents a request to point the heavy-reasoning pipeline at a
GitHub repository, score what it finds against the user's stated
infrastructure goals, and ingest anything that clears the trust /
compatibility / value thresholds into Wili.

This module persists the job, enqueues it on the Task Board, and exposes the
helpers a worker calls back into once it has reasoning output to record.
"""

import logging
import re
from typing import Any, Optional
from urllib.parse import urlparse

import pydantic
from prisma.enums import (
    GitHubResearchJobStatus,
    TaskBoardTaskType,
    WiliEntrySource,
)
from prisma.models import GitHubResearchJob

from backend.data import taskboard as taskboard_db
from backend.data import wili as wili_db
from backend.util.json import SafeJson

logger = logging.getLogger(__name__)


# Allow either a full https URL or a short `owner/name` form.
_REPO_URL_RE = re.compile(
    r"^https?://github\.com/(?P<owner>[A-Za-z0-9_.\-]+)/(?P<name>[A-Za-z0-9_.\-]+?)(?:\.git)?/?$"
)
_REPO_SHORT_RE = re.compile(r"^(?P<owner>[A-Za-z0-9_.\-]+)/(?P<name>[A-Za-z0-9_.\-]+)$")


def parse_repo(repo: str) -> tuple[str, str, str]:
    """Return ``(owner, name, canonical_url)`` for ``owner/name`` or a full URL.

    Raises ``ValueError`` if the input does not look like a GitHub repo
    reference.
    """
    repo = repo.strip()
    m = _REPO_URL_RE.match(repo)
    if m is None:
        m = _REPO_SHORT_RE.match(repo)
    if m is None:
        raise ValueError(
            f"Invalid GitHub repo reference: {repo!r}. "
            "Expected 'owner/name' or 'https://github.com/owner/name'."
        )
    owner = m.group("owner")
    name = m.group("name")
    # Defence in depth: reject anything that could escape the path.
    if urlparse(f"https://github.com/{owner}/{name}").netloc != "github.com":
        raise ValueError(f"Invalid GitHub repo reference: {repo!r}")
    return owner, name, f"https://github.com/{owner}/{name}"


class GitHubResearchJobModel(pydantic.BaseModel):
    id: str
    user_id: str
    repo_owner: str
    repo_name: str
    repo_url: str
    infrastructure_goals: list[str]
    min_trust_score: float
    min_compatibility_score: float
    min_value_score: float
    status: GitHubResearchJobStatus
    entries_ingested: int
    entries_rejected: int
    summary: Optional[str]
    findings: dict[str, Any]
    last_error: Optional[str]
    task_board_task_id: Optional[str] = None

    @classmethod
    def from_db(
        cls,
        row: GitHubResearchJob,
        task_board_task_id: Optional[str] = None,
    ) -> "GitHubResearchJobModel":
        findings = row.findings if isinstance(row.findings, dict) else {}
        return cls(
            id=row.id,
            user_id=row.userId,
            repo_owner=row.repoOwner,
            repo_name=row.repoName,
            repo_url=row.repoUrl,
            infrastructure_goals=list(row.infrastructureGoals or []),
            min_trust_score=row.minTrustScore,
            min_compatibility_score=row.minCompatibilityScore,
            min_value_score=row.minValueScore,
            status=row.status,
            entries_ingested=row.entriesIngested,
            entries_rejected=row.entriesRejected,
            summary=row.summary,
            findings=findings,
            last_error=row.lastError,
            task_board_task_id=task_board_task_id,
        )


async def create_research_job(
    *,
    user_id: str,
    repo: str,
    infrastructure_goals: Optional[list[str]] = None,
    min_trust_score: float = 0.5,
    min_compatibility_score: float = 0.5,
    min_value_score: float = 0.5,
    priority: int = 0,
) -> GitHubResearchJobModel:
    """Persist a new research job and queue it on the Task Board."""
    owner, name, url = parse_repo(repo)

    for score_name, value in (
        ("min_trust_score", min_trust_score),
        ("min_compatibility_score", min_compatibility_score),
        ("min_value_score", min_value_score),
    ):
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{score_name} must be in [0, 1], got {value}")

    goals = [g.strip() for g in (infrastructure_goals or []) if g.strip()]

    row = await GitHubResearchJob.prisma().create(
        data={
            "userId": user_id,
            "repoOwner": owner,
            "repoName": name,
            "repoUrl": url,
            "infrastructureGoals": goals,
            "minTrustScore": min_trust_score,
            "minCompatibilityScore": min_compatibility_score,
            "minValueScore": min_value_score,
            "status": GitHubResearchJobStatus.QUEUED,
        }
    )

    task = await taskboard_db.enqueue_task(
        user_id=user_id,
        task_type=TaskBoardTaskType.GITHUB_REPO_RESEARCH,
        title=f"Research GitHub repo: {owner}/{name}",
        description=(
            f"Reason about https://github.com/{owner}/{name} against "
            f"{len(goals)} infrastructure goal(s); ingest entries clearing "
            f"trust>={min_trust_score:.2f}, compat>={min_compatibility_score:.2f}, "
            f"value>={min_value_score:.2f}."
        ),
        priority=priority,
        payload={
            "research_job_id": row.id,
            "repo_owner": owner,
            "repo_name": name,
            "repo_url": url,
            "infrastructure_goals": goals,
            "min_trust_score": min_trust_score,
            "min_compatibility_score": min_compatibility_score,
            "min_value_score": min_value_score,
        },
        github_research_job_id=row.id,
    )

    logger.info(
        "Queued GitHub research job %s for %s/%s (user=%s, task=%s)",
        row.id, owner, name, user_id, task.id,
    )
    return GitHubResearchJobModel.from_db(row, task_board_task_id=task.id)


async def get_research_job(
    job_id: str, user_id: str
) -> Optional[GitHubResearchJobModel]:
    row = await GitHubResearchJob.prisma().find_first(
        where={"id": job_id, "userId": user_id},
        include={"TaskBoardTask": True},
    )
    if row is None:
        return None
    task_id = row.TaskBoardTask.id if row.TaskBoardTask else None
    return GitHubResearchJobModel.from_db(row, task_board_task_id=task_id)


async def list_research_jobs(
    *,
    user_id: str,
    status: Optional[GitHubResearchJobStatus] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[GitHubResearchJobModel]:
    where: dict[str, Any] = {"userId": user_id}
    if status is not None:
        where["status"] = status

    rows = await GitHubResearchJob.prisma().find_many(
        where=where,
        include={"TaskBoardTask": True},
        order={"createdAt": "desc"},
        take=limit,
        skip=offset,
    )
    return [
        GitHubResearchJobModel.from_db(
            r, task_board_task_id=r.TaskBoardTask.id if r.TaskBoardTask else None
        )
        for r in rows
    ]


class IngestionCandidate(pydantic.BaseModel):
    """Reasoner output for one candidate piece of information.

    The worker produces a list of these from the repo and passes them to
    :func:`finalize_research_job`. Entries clearing all three thresholds are
    persisted as ``WiliEntry`` rows; the rest are recorded under
    ``findings.rejected`` for audit.
    """

    title: str
    summary: str
    content: str
    trust_score: float = pydantic.Field(ge=0.0, le=1.0)
    compatibility_score: float = pydantic.Field(ge=0.0, le=1.0)
    value_score: float = pydantic.Field(ge=0.0, le=1.0)
    reasoning_notes: Optional[str] = None
    source_ref: Optional[str] = None
    tags: list[str] = pydantic.Field(default_factory=list)
    metadata: dict[str, Any] = pydantic.Field(default_factory=dict)


async def finalize_research_job(
    job_id: str,
    *,
    candidates: list[IngestionCandidate],
    summary: Optional[str] = None,
    extra_findings: Optional[dict[str, Any]] = None,
) -> GitHubResearchJobModel:
    """Apply reasoning output: ingest qualifying candidates + close the job.

    Each candidate is evaluated against the job's thresholds. Accepted
    candidates become ``WiliEntry`` rows attributed to this job; rejected
    candidates are recorded in ``findings.rejected`` with the reason so the UI
    can render why something was held back.
    """
    job = await GitHubResearchJob.prisma().find_unique(where={"id": job_id})
    if job is None:
        raise ValueError(f"GitHubResearchJob {job_id} not found")

    accepted_ids: list[str] = []
    rejected: list[dict[str, Any]] = []

    for c in candidates:
        reasons: list[str] = []
        if c.trust_score < job.minTrustScore:
            reasons.append(f"trust<{job.minTrustScore:.2f}")
        if c.compatibility_score < job.minCompatibilityScore:
            reasons.append(f"compatibility<{job.minCompatibilityScore:.2f}")
        if c.value_score < job.minValueScore:
            reasons.append(f"value<{job.minValueScore:.2f}")

        if reasons:
            rejected.append(
                {
                    "title": c.title,
                    "trust_score": c.trust_score,
                    "compatibility_score": c.compatibility_score,
                    "value_score": c.value_score,
                    "source_ref": c.source_ref,
                    "rejection_reasons": reasons,
                }
            )
            continue

        entry = await wili_db.create_wili_entry(
            source=WiliEntrySource.GITHUB_REPO,
            title=c.title,
            summary=c.summary,
            content=c.content,
            trust_score=c.trust_score,
            compatibility_score=c.compatibility_score,
            value_score=c.value_score,
            reasoning_notes=c.reasoning_notes,
            evaluated_goals=list(job.infrastructureGoals or []),
            tags=c.tags,
            source_url=job.repoUrl,
            source_ref=c.source_ref,
            user_id=job.userId,
            github_research_job_id=job.id,
            metadata=c.metadata,
        )
        accepted_ids.append(entry.id)

    findings: dict[str, Any] = {}
    if isinstance(job.findings, dict):
        findings.update(job.findings)
    if extra_findings:
        findings.update(extra_findings)
    findings["accepted_entry_ids"] = accepted_ids
    findings["rejected"] = rejected

    row = await GitHubResearchJob.prisma().update(
        where={"id": job.id},
        data={
            "status": GitHubResearchJobStatus.COMPLETED,
            "entriesIngested": len(accepted_ids),
            "entriesRejected": len(rejected),
            "summary": summary,
            "findings": SafeJson(findings),
            "lastError": None,
        },
        include={"TaskBoardTask": True},
    )
    if row is None:
        raise ValueError(f"GitHubResearchJob {job_id} disappeared during update")

    if row.TaskBoardTask:
        await taskboard_db.complete_task(
            row.TaskBoardTask.id,
            result={
                "entries_ingested": len(accepted_ids),
                "entries_rejected": len(rejected),
                "summary": summary,
            },
        )

    logger.info(
        "Finalized research job %s: %d ingested / %d rejected",
        job.id, len(accepted_ids), len(rejected),
    )
    task_id = row.TaskBoardTask.id if row.TaskBoardTask else None
    return GitHubResearchJobModel.from_db(row, task_board_task_id=task_id)


async def fail_research_job(job_id: str, error: str) -> GitHubResearchJobModel:
    row = await GitHubResearchJob.prisma().update(
        where={"id": job_id},
        data={
            "status": GitHubResearchJobStatus.FAILED,
            "lastError": error,
        },
        include={"TaskBoardTask": True},
    )
    if row is None:
        raise ValueError(f"GitHubResearchJob {job_id} not found")
    if row.TaskBoardTask:
        await taskboard_db.fail_task(row.TaskBoardTask.id, error)
    task_id = row.TaskBoardTask.id if row.TaskBoardTask else None
    return GitHubResearchJobModel.from_db(row, task_board_task_id=task_id)
