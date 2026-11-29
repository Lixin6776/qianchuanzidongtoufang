from __future__ import annotations

import base64
import binascii

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

from app.services.review_frameworks import SCOPE_LABELS, ReviewFrameworkStore

router = APIRouter(prefix="/api/review-frameworks", tags=["review-frameworks"])


class ReviewFrameworkFileUpload(BaseModel):
    name: str
    content_base64: str
    content_type: str = ""


class ReviewFrameworkFileUpdate(BaseModel):
    enabled: bool


def _scope(scope: str) -> str:
    if scope not in SCOPE_LABELS:
        raise HTTPException(status_code=404, detail="复盘框架类型不存在")
    return scope


@router.get("")
def review_framework_overview() -> dict:
    store = ReviewFrameworkStore()
    return {
        scope: store.overview(scope)
        for scope in SCOPE_LABELS
    }


@router.get("/{scope}")
def get_review_framework(scope: str) -> dict:
    return ReviewFrameworkStore().overview(_scope(scope))


@router.post("/{scope}/files", status_code=201)
def upload_review_framework_file(scope: str, payload: ReviewFrameworkFileUpload) -> dict:
    _scope(scope)
    try:
        content = base64.b64decode(payload.content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=422, detail="文件内容不是有效的 base64") from exc
    try:
        return ReviewFrameworkStore().save_file(
            scope, payload.name, content, payload.content_type
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.patch("/{scope}/files/{file_id}")
def update_review_framework_file(
    scope: str,
    file_id: str,
    payload: ReviewFrameworkFileUpdate,
) -> dict:
    _scope(scope)
    try:
        return ReviewFrameworkStore().set_file_enabled(scope, file_id, payload.enabled)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="复盘框架文件不存在") from exc


@router.delete("/{scope}/files/{file_id}", status_code=204)
def delete_review_framework_file(scope: str, file_id: str) -> Response:
    _scope(scope)
    if not ReviewFrameworkStore().delete_file(scope, file_id):
        raise HTTPException(status_code=404, detail="复盘框架文件不存在")
    return Response(status_code=204)
