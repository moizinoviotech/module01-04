"""AH-M07 SEO Patches routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from modules.module_03_technical_audit.bot_analytics.repository import Module03Error
from modules.module_03_technical_audit.seo_patches.schemas import (
    PatchCreateRequest,
    PatchDecisionRequest,
    PatchNoteRequest,
    PatchSuggestRequest,
)
from modules.module_03_technical_audit.seo_patches.service import get_patches_service
from modules.module_03_technical_audit.shared.auth import require_user

router = APIRouter(prefix="/api/module-03/seo-patches", tags=["Module 03 SEO Patches"])


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, Module03Error):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Module 03 request failed")


@router.post("/suggest")
async def suggest_patches(payload: PatchSuggestRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_patches_service().suggest(str(user["id"]), payload.domain)
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.post("")
async def create_patch(payload: PatchCreateRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_patches_service().create(str(user["id"]), payload.model_dump())
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.get("")
async def list_patches(
    status: str | None = None,
    domain: str | None = None,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_patches_service().list_patches(str(user["id"]), status, domain)
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.get("/{patch_id}/diff")
async def patch_diff(patch_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_patches_service().diff(str(user["id"]), patch_id)
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.patch("/{patch_id}/approve")
async def approve_patch(patch_id: str, payload: PatchNoteRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_patches_service().approve(str(user["id"]), patch_id, payload.notes)
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.patch("/{patch_id}/reject")
async def reject_patch(patch_id: str, payload: PatchNoteRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_patches_service().reject(str(user["id"]), patch_id, payload.notes)
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.patch("/{patch_id}/apply")
async def apply_patch(patch_id: str, payload: PatchNoteRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_patches_service().apply(str(user["id"]), patch_id, payload.notes)
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.patch("/{patch_id}/rollback")
async def rollback_patch(patch_id: str, payload: PatchNoteRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_patches_service().rollback(str(user["id"]), patch_id, payload.notes)
    except Module03Error as exc:
        raise _http_error(exc) from exc
