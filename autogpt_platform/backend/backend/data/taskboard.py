"""
Database CRUD operations for the Task Board.

The Task Board is a generic queue of long-running, user-owned background
tasks. Two task types are currently produced:

- ``AGENT_TRAINING_UPLOAD`` - an uploaded artifact awaiting ingestion.
- ``GITHUB_REPO_RESEARCH``  - a GitHub repository awaiting heavy-reasoning
  research + ingestion into Wili.

The Task Board does not itself run the work; it persists the queued state so
worker processes can pick the next task in FIFO + priority order.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Optional

import pydantic
from prisma.enums import TaskBoardTaskStatus, TaskBoardTaskType
from prisma.models import TaskBoardTask

from backend.util.json import SafeJson

logger = logging.getLogger(__name__)


class TaskBoardTaskModel(pydantic.BaseModel):
    id: str
    user_id: str
    type: TaskBoardTaskType
    status: TaskBoardTaskStatus
    priority: int
    title: str
    description: Optional[str]
    payload: dict[str, Any]
    result: Optional[dict[str, Any]]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    attempts: int
    last_error: Optional[str]
    agent_training_upload_id: Optional[str]
    github_research_job_id: Optional[str]
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_db(cls, row: TaskBoardTask) -> "TaskBoardTaskModel":
        payload = row.payload if isinstance(row.payload, dict) else {}
        result = row.result if isinstance(row.result, dict) else None
        return cls(
            id=row.id,
            user_id=row.userId,
            type=row.type,
            status=row.status,
            priority=row.priority,
            title=row.title,
            description=row.description,
            payload=payload,
            result=result,
            started_at=row.startedAt,
            completed_at=row.completedAt,
            attempts=row.attempts,
            last_error=row.lastError,
            agent_training_upload_id=row.agentTrainingUploadId,
            github_research_job_id=row.gitHubResearchJobId,
            created_at=row.createdAt,
            updated_at=row.updatedAt,
        )


async def enqueue_task(
    *,
    user_id: str,
    task_type: TaskBoardTaskType,
    title: str,
    description: Optional[str] = None,
    priority: int = 0,
    payload: Optional[dict[str, Any]] = None,
    agent_training_upload_id: Optional[str] = None,
    github_research_job_id: Optional[str] = None,
) -> TaskBoardTaskModel:
    """Create a new task in QUEUED state."""
    row = await TaskBoardTask.prisma().create(
        data={
            "userId": user_id,
            "type": task_type,
            "status": TaskBoardTaskStatus.QUEUED,
            "priority": priority,
            "title": title,
            "description": description,
            "payload": SafeJson(payload or {}),
            "agentTrainingUploadId": agent_training_upload_id,
            "gitHubResearchJobId": github_research_job_id,
        }
    )
    logger.info(
        "Enqueued task %s (type=%s) for user %s", row.id, task_type, user_id
    )
    return TaskBoardTaskModel.from_db(row)


async def get_task(task_id: str, user_id: str) -> Optional[TaskBoardTaskModel]:
    row = await TaskBoardTask.prisma().find_first(
        where={"id": task_id, "userId": user_id}
    )
    return TaskBoardTaskModel.from_db(row) if row else None


async def list_tasks(
    *,
    user_id: str,
    status: Optional[TaskBoardTaskStatus] = None,
    task_type: Optional[TaskBoardTaskType] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[TaskBoardTaskModel]:
    where: dict[str, Any] = {"userId": user_id}
    if status is not None:
        where["status"] = status
    if task_type is not None:
        where["type"] = task_type

    rows = await TaskBoardTask.prisma().find_many(
        where=where,
        order=[{"priority": "desc"}, {"createdAt": "asc"}],
        take=limit,
        skip=offset,
    )
    return [TaskBoardTaskModel.from_db(r) for r in rows]


async def claim_next_task(
    task_type: Optional[TaskBoardTaskType] = None,
) -> Optional[TaskBoardTaskModel]:
    """Worker entrypoint: atomically claim the highest-priority QUEUED task.

    Returns ``None`` if no task is available. The claimed task is moved to
    ``RUNNING`` and ``startedAt`` is stamped to ``now``.
    """
    where: dict[str, Any] = {"status": TaskBoardTaskStatus.QUEUED}
    if task_type is not None:
        where["type"] = task_type

    candidate = await TaskBoardTask.prisma().find_first(
        where=where, order=[{"priority": "desc"}, {"createdAt": "asc"}]
    )
    if candidate is None:
        return None

    # Optimistic claim: only succeeds if the row is still QUEUED.
    claimed = await TaskBoardTask.prisma().update_many(
        where={"id": candidate.id, "status": TaskBoardTaskStatus.QUEUED},
        data={
            "status": TaskBoardTaskStatus.RUNNING,
            "startedAt": datetime.now(timezone.utc),
            "attempts": candidate.attempts + 1,
        },
    )
    if claimed == 0:
        return None  # another worker beat us to it

    row = await TaskBoardTask.prisma().find_unique(where={"id": candidate.id})
    return TaskBoardTaskModel.from_db(row) if row else None


async def complete_task(
    task_id: str,
    *,
    result: Optional[dict[str, Any]] = None,
) -> TaskBoardTaskModel:
    row = await TaskBoardTask.prisma().update(
        where={"id": task_id},
        data={
            "status": TaskBoardTaskStatus.COMPLETED,
            "completedAt": datetime.now(timezone.utc),
            "result": SafeJson(result) if result is not None else None,
            "lastError": None,
        },
    )
    if row is None:
        raise ValueError(f"TaskBoardTask {task_id} not found")
    return TaskBoardTaskModel.from_db(row)


async def fail_task(task_id: str, error: str) -> TaskBoardTaskModel:
    row = await TaskBoardTask.prisma().update(
        where={"id": task_id},
        data={
            "status": TaskBoardTaskStatus.FAILED,
            "completedAt": datetime.now(timezone.utc),
            "lastError": error,
        },
    )
    if row is None:
        raise ValueError(f"TaskBoardTask {task_id} not found")
    return TaskBoardTaskModel.from_db(row)


async def cancel_task(task_id: str, user_id: str) -> Optional[TaskBoardTaskModel]:
    """Cancel a task owned by ``user_id`` if it has not already finished."""
    updated = await TaskBoardTask.prisma().update_many(
        where={
            "id": task_id,
            "userId": user_id,
            "status": {"in": [TaskBoardTaskStatus.QUEUED, TaskBoardTaskStatus.RUNNING]},
        },
        data={
            "status": TaskBoardTaskStatus.CANCELLED,
            "completedAt": datetime.now(timezone.utc),
        },
    )
    if updated == 0:
        return None
    row = await TaskBoardTask.prisma().find_unique(where={"id": task_id})
    return TaskBoardTaskModel.from_db(row) if row else None
