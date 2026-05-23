"""Agent training upload routes.

The user uploads a training artifact; we virus-scan, persist to cloud
storage, create an ``AgentTrainingUpload`` row, and enqueue an
``AGENT_TRAINING_UPLOAD`` task on the Task Board for a worker to process.
"""

import base64
import logging
from typing import Annotated, Optional

import autogpt_libs.auth as autogpt_auth_lib
from fastapi import APIRouter, File, Form, HTTPException, Query, Security, UploadFile
from prisma.enums import AgentTrainingUploadStatus

from backend.data import agent_training as training_db
from backend.util.cloud_storage import get_cloud_storage_handler
from backend.util.settings import Settings
from backend.util.virus_scanner import scan_content_safe

logger = logging.getLogger(__name__)
settings = Settings()

router = APIRouter(
    tags=["agent-training", "private"],
    dependencies=[Security(autogpt_auth_lib.requires_user)],
)


@router.post(
    "/uploads",
    summary="Upload an agent training artifact and queue it for ingestion",
)
async def upload_training_artifact(
    user_id: Annotated[str, Security(autogpt_auth_lib.get_user_id)],
    file: UploadFile = File(..., description="Training artifact to ingest"),
    name: str = Form(..., description="Human-readable name for the upload"),
    description: Optional[str] = Form(default=None),
    agent_graph_id: Optional[str] = Form(default=None),
    agent_graph_version: Optional[int] = Form(default=None),
    priority: int = Form(default=0, ge=0, le=10),
) -> training_db.AgentTrainingUploadModel:
    max_size_mb = settings.config.upload_file_size_limit_mb
    max_size_bytes = max_size_mb * 1024 * 1024

    if file.size is not None and file.size > max_size_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"File size ({file.size} bytes) exceeds the {max_size_mb}MB limit",
        )

    content = await file.read()
    if len(content) > max_size_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"File size ({len(content)} bytes) exceeds the {max_size_mb}MB limit",
        )
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    file_name = file.filename or "training_artifact"
    mime_type = file.content_type or "application/octet-stream"

    await scan_content_safe(content, filename=file_name)

    cloud_storage = await get_cloud_storage_handler()
    if cloud_storage.config.gcs_bucket_name:
        storage_path = await cloud_storage.store_file(
            content=content,
            filename=file_name,
            provider="gcs",
            expiration_hours=48,
            user_id=user_id,
        )
    else:
        # Fallback for environments without cloud storage: keep content inline
        # as a data URI so the worker can still pick it up.
        encoded = base64.b64encode(content).decode("ascii")
        storage_path = f"data:{mime_type};base64,{encoded}"

    return await training_db.create_training_upload(
        user_id=user_id,
        name=name,
        description=description,
        agent_graph_id=agent_graph_id,
        agent_graph_version=agent_graph_version,
        storage_path=storage_path,
        file_name=file_name,
        mime_type=mime_type,
        size_bytes=len(content),
        priority=priority,
    )


@router.get(
    "/uploads",
    summary="List the current user's training uploads",
)
async def list_training_uploads(
    user_id: Annotated[str, Security(autogpt_auth_lib.get_user_id)],
    status: Optional[AgentTrainingUploadStatus] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[training_db.AgentTrainingUploadModel]:
    return await training_db.list_training_uploads(
        user_id=user_id, status=status, limit=limit, offset=offset
    )


@router.get(
    "/uploads/{upload_id}",
    summary="Get a single training upload",
)
async def get_training_upload(
    upload_id: str,
    user_id: Annotated[str, Security(autogpt_auth_lib.get_user_id)],
) -> training_db.AgentTrainingUploadModel:
    upload = await training_db.get_training_upload(upload_id, user_id)
    if upload is None:
        raise HTTPException(status_code=404, detail="Training upload not found")
    return upload
