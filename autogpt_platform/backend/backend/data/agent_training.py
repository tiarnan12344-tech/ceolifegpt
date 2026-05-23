"""
Database CRUD for agent training uploads.

Users upload an artifact (a dataset, a transcript bundle, a corpus of prompts
+ responses, etc.). The upload row is persisted, the file is stashed in cloud
storage and an ``AGENT_TRAINING_UPLOAD`` task is enqueued on the Task Board
for an async worker to ingest.
"""

import logging
from typing import Any, Optional

import pydantic
from prisma.enums import AgentTrainingUploadStatus, TaskBoardTaskType
from prisma.models import AgentTrainingUpload

from backend.data import taskboard as taskboard_db
from backend.util.json import SafeJson

logger = logging.getLogger(__name__)


class AgentTrainingUploadModel(pydantic.BaseModel):
    id: str
    user_id: str
    agent_graph_id: Optional[str]
    agent_graph_version: Optional[int]
    name: str
    description: Optional[str]
    storage_path: str
    file_name: str
    mime_type: str
    size_bytes: int
    status: AgentTrainingUploadStatus
    example_count: int
    accepted_count: int
    rejected_count: int
    metadata: dict[str, Any]
    task_board_task_id: Optional[str] = None

    @classmethod
    def from_db(
        cls,
        row: AgentTrainingUpload,
        task_board_task_id: Optional[str] = None,
    ) -> "AgentTrainingUploadModel":
        metadata = row.metadata if isinstance(row.metadata, dict) else {}
        return cls(
            id=row.id,
            user_id=row.userId,
            agent_graph_id=row.agentGraphId,
            agent_graph_version=row.agentGraphVersion,
            name=row.name,
            description=row.description,
            storage_path=row.storagePath,
            file_name=row.fileName,
            mime_type=row.mimeType,
            size_bytes=int(row.sizeBytes),
            status=row.status,
            example_count=row.exampleCount,
            accepted_count=row.acceptedCount,
            rejected_count=row.rejectedCount,
            metadata=metadata,
            task_board_task_id=task_board_task_id,
        )


async def create_training_upload(
    *,
    user_id: str,
    name: str,
    storage_path: str,
    file_name: str,
    mime_type: str,
    size_bytes: int,
    description: Optional[str] = None,
    agent_graph_id: Optional[str] = None,
    agent_graph_version: Optional[int] = None,
    metadata: Optional[dict[str, Any]] = None,
    priority: int = 0,
) -> AgentTrainingUploadModel:
    """Persist the upload + enqueue a task board entry for ingestion.

    Both rows are linked (1:1) via ``TaskBoardTask.agentTrainingUploadId``.
    """
    row = await AgentTrainingUpload.prisma().create(
        data={
            "userId": user_id,
            "agentGraphId": agent_graph_id,
            "agentGraphVersion": agent_graph_version,
            "name": name,
            "description": description,
            "storagePath": storage_path,
            "fileName": file_name,
            "mimeType": mime_type,
            "sizeBytes": size_bytes,
            "status": AgentTrainingUploadStatus.QUEUED,
            "metadata": SafeJson(metadata or {}),
        }
    )

    task = await taskboard_db.enqueue_task(
        user_id=user_id,
        task_type=TaskBoardTaskType.AGENT_TRAINING_UPLOAD,
        title=f"Train agent: {name}",
        description=description,
        priority=priority,
        payload={
            "upload_id": row.id,
            "agent_graph_id": agent_graph_id,
            "agent_graph_version": agent_graph_version,
            "storage_path": storage_path,
            "file_name": file_name,
            "mime_type": mime_type,
            "size_bytes": size_bytes,
        },
        agent_training_upload_id=row.id,
    )

    logger.info(
        "Created training upload %s and task %s for user %s", row.id, task.id, user_id
    )
    return AgentTrainingUploadModel.from_db(row, task_board_task_id=task.id)


async def get_training_upload(
    upload_id: str, user_id: str
) -> Optional[AgentTrainingUploadModel]:
    row = await AgentTrainingUpload.prisma().find_first(
        where={"id": upload_id, "userId": user_id},
        include={"TaskBoardTask": True},
    )
    if row is None:
        return None
    task_id = row.TaskBoardTask.id if row.TaskBoardTask else None
    return AgentTrainingUploadModel.from_db(row, task_board_task_id=task_id)


async def list_training_uploads(
    *,
    user_id: str,
    status: Optional[AgentTrainingUploadStatus] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[AgentTrainingUploadModel]:
    where: dict[str, Any] = {"userId": user_id}
    if status is not None:
        where["status"] = status

    rows = await AgentTrainingUpload.prisma().find_many(
        where=where,
        include={"TaskBoardTask": True},
        order={"createdAt": "desc"},
        take=limit,
        skip=offset,
    )
    return [
        AgentTrainingUploadModel.from_db(
            r, task_board_task_id=r.TaskBoardTask.id if r.TaskBoardTask else None
        )
        for r in rows
    ]


async def update_training_upload_status(
    upload_id: str,
    status: AgentTrainingUploadStatus,
    *,
    example_count: Optional[int] = None,
    accepted_count: Optional[int] = None,
    rejected_count: Optional[int] = None,
) -> AgentTrainingUploadModel:
    data: dict[str, Any] = {"status": status}
    if example_count is not None:
        data["exampleCount"] = example_count
    if accepted_count is not None:
        data["acceptedCount"] = accepted_count
    if rejected_count is not None:
        data["rejectedCount"] = rejected_count

    row = await AgentTrainingUpload.prisma().update(
        where={"id": upload_id},
        data=data,
        include={"TaskBoardTask": True},
    )
    if row is None:
        raise ValueError(f"AgentTrainingUpload {upload_id} not found")
    task_id = row.TaskBoardTask.id if row.TaskBoardTask else None
    return AgentTrainingUploadModel.from_db(row, task_board_task_id=task_id)
