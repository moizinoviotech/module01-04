"""Temporary Tavily status route. Not a production API."""
from fastapi import APIRouter

from shared.tavily import tavily_status

router = APIRouter(prefix="/api/tavily", tags=["Tavily experiment"])


@router.get("/status")
async def tavily_experiment_status() -> dict:
    return tavily_status()
