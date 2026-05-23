"""Task Board API routes.

The board is read-only from the user's perspective (entries are created by
the agent training / GitHub research endpoints); the only mutation a user can
perform is cancelling a queued task they own.
"""

from typing import Annotated, Optional

import autogpt_libs.auth as autogpt_auth_lib
from fastapi import APIRouter, HTTPException, Query, Security
from prisma.enums import TaskBoardTaskStatus, TaskBoardTaskType

from backend.data import taskboard as taskboard_db

router = APIRouter(
    tags=["taskboard", "private"],
    dependencies=[Security(autogpt_auth_lib.requires_user)],
)


@router.get(
    "/tasks",
    summary="List task board tasks for the current user",
)
async def list_taskboard_tasks(
    user_id: Annotated[str, Security(autogpt_auth_lib.get_user_id)],
    status: Optional[TaskBoardTaskStatus] = Query(default=None),
    type: Optional[TaskBoardTaskType] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[taskboard_db.TaskBoardTaskModel]:
    return await taskboard_db.list_tasks(
        user_id=user_id,
        status=status,
        task_type=type,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/tasks/{task_id}",
    summary="Get a single task board task",
)
async def get_taskboard_task(
    task_id: str,
    user_id: Annotated[str, Security(autogpt_auth_lib.get_user_id)],
) -> taskboard_db.TaskBoardTaskModel:
    task = await taskboard_db.get_task(task_id, user_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post(
    "/tasks/{task_id}/cancel",
    summary="Cancel a queued or running task",
)
async def cancel_taskboard_task(
    task_id: str,
    user_id: Annotated[str, Security(autogpt_auth_lib.get_user_id)],
) -> taskboard_db.TaskBoardTaskModel:
    task = await taskboard_db.cancel_task(task_id, user_id)
    if task is None:
        raise HTTPException(
            status_code=409,
            detail="Task not found, not owned by user, or already finished",
        )
    return task
