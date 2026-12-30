"""Shared Module 01 HTTP error mapping."""
from fastapi import HTTPException

from modules.module_01_keyword_research.shared_services.repository import ModuleRepositoryError
from modules.module_01_keyword_research.shared_services.service import Module01Error


def http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, Module01Error):
        status = 404 if "not found" in str(exc).lower() else 400
        return HTTPException(status_code=status, detail=str(exc))
    if isinstance(exc, ModuleRepositoryError):
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Module 01 request failed")
