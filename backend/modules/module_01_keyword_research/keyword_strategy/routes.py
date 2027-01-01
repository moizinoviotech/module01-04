"""SE-I03 keyword lists, magic tool, and strategy routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from modules.module_01_keyword_research.keyword_strategy.schemas import (
    ListImportRequest,
    ListItemRequest,
    ListRequest,
    MoveClusterItemRequest,
    MoveListItemRequest,
    StrategyClusterRequest,
    StrategyFromListRequest,
    StrategyItemRequest,
    StrategyRequest,
)
from modules.module_01_keyword_research.keywords_explorer.service import get_keywords_explorer_service
from modules.module_01_keyword_research.shared_services.auth import require_user
from modules.module_01_keyword_research.shared_services.errors import http_error
from modules.module_01_keyword_research.shared_services.repository import ModuleRepositoryError, get_module_repository
from modules.module_01_keyword_research.shared_services.service import Module01Error, get_keyword_research_service

router = APIRouter(prefix="/api/module-01", tags=["Module 01 Keyword Strategy"])


@router.get("/keywords/{keyword_id}/overview")
async def keyword_overview(keyword_id: str) -> dict[str, Any]:
    record = await get_keyword_research_service().overview(keyword_id)
    if not record:
        raise HTTPException(status_code=404, detail="Keyword not found")
    return record


@router.get("/magic-tool")
async def magic_tool(
    q: str | None = None,
    intent: str | None = None,
    min_difficulty: float | None = Query(default=None, ge=0, le=100),
    max_difficulty: float | None = Query(default=None, ge=0, le=100),
    market: str = "default",
    language: str = "en",
    mode: str = "matching",
    sort: str = "keyword",
    min_volume: float | None = None,
    max_volume: float | None = None,
    min_cpc: float | None = None,
    max_cpc: float | None = None,
    treat_null_as_zero: bool = False,
    device: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().magic_tool(
            query=q,
            intent=intent,
            min_difficulty=min_difficulty,
            max_difficulty=max_difficulty,
            market=market,
            language=language,
            mode=mode,
            sort=sort,
            limit=limit,
            offset=offset,
            min_volume=min_volume,
            max_volume=max_volume,
            min_cpc=min_cpc,
            max_cpc=max_cpc,
            treat_null_as_zero=treat_null_as_zero,
            device=device,
        )
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.post("/lists")
async def create_list(payload: ListRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().create_list(str(user["id"]), payload.name)
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.get("/lists")
async def list_lists(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    repo = get_module_repository()
    rows = await repo.list_lists(str(user["id"]))
    items = []
    for row in rows:
        list_items = await repo.list_list_items(str(row["id"]))
        items.append({**row, "item_count": len(list_items)})
    return {"items": items, "count": len(items)}


@router.patch("/lists/{list_id}")
async def rename_list(list_id: str, payload: ListRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    record = await get_module_repository().get_list(list_id)
    if not record or str(record.get("user_id")) != str(user["id"]):
        raise HTTPException(status_code=404, detail="List not found")
    if not payload.name.strip():
        raise HTTPException(status_code=400, detail="List name is required")
    try:
        return await get_module_repository().rename_list(list_id, payload.name.strip()) or record
    except ModuleRepositoryError as exc:
        raise http_error(exc) from exc


@router.get("/lists/{list_id}")
async def get_list(list_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().list_detail(list_id, str(user["id"]))
    except Module01Error as exc:
        raise http_error(exc) from exc


@router.post("/lists/{list_id}/items")
async def add_list_item(
    list_id: str,
    payload: ListItemRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        detail = await get_keyword_research_service().list_detail(list_id, str(user["id"]))
        keyword_id = payload.keyword_id
        if not keyword_id and payload.keyword:
            saved = await get_keywords_explorer_service().save_keyword(payload.keyword)
            keyword_id = saved["id"]
        if not keyword_id:
            raise Module01Error("keyword_id or keyword is required")
        if not await get_keywords_explorer_service().get_keyword(str(keyword_id)):
            raise Module01Error("Keyword not found")
        return await get_module_repository().add_list_item(detail["id"], str(keyword_id))
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.delete("/lists/{list_id}/items/{keyword_id}")
async def remove_list_item(list_id: str, keyword_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        await get_keyword_research_service().list_detail(list_id, str(user["id"]))
        deleted = await get_module_repository().remove_list_item(list_id, keyword_id)
        return {"deleted": deleted}
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.delete("/lists/{list_id}")
async def delete_list(list_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        await get_keyword_research_service().list_detail(list_id, str(user["id"]))
        deleted = await get_module_repository().delete_list(list_id)
        return {"deleted": deleted}
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.post("/lists/{list_id}/items/move")
async def move_list_item(
    list_id: str,
    payload: MoveListItemRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        service = get_keyword_research_service()
        await service.list_detail(list_id, str(user["id"]))
        await service.list_detail(payload.target_list_id, str(user["id"]))
        await get_module_repository().remove_list_item(list_id, payload.keyword_id)
        return await get_module_repository().add_list_item(payload.target_list_id, payload.keyword_id)
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.post("/lists/{list_id}/import")
async def import_list(
    list_id: str,
    payload: ListImportRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().import_list(list_id, str(user["id"]), payload.model_dump())
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.get("/lists/{list_id}/export")
async def export_list(list_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().export_list(list_id, str(user["id"]))
    except Module01Error as exc:
        raise http_error(exc) from exc


@router.post("/strategies")
async def create_strategy(payload: StrategyRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().create_strategy(str(user["id"]), payload.name)
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.post("/strategies/from-list")
async def create_strategy_from_list(
    payload: StrategyFromListRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().strategy_from_list(
            str(user["id"]),
            payload.list_id,
            payload.name,
        )
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.get("/strategies")
async def list_strategies(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    rows = await get_module_repository().list_strategies(str(user["id"]))
    return {"items": rows, "count": len(rows)}


@router.get("/strategies/{strategy_id}")
async def get_strategy(strategy_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().strategy_detail(strategy_id, str(user["id"]))
    except Module01Error as exc:
        raise http_error(exc) from exc


@router.delete("/strategies/{strategy_id}")
async def delete_strategy(strategy_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        await get_keyword_research_service().strategy_detail(strategy_id, str(user["id"]))
        deleted = await get_module_repository().delete_strategy(strategy_id)
        return {"deleted": deleted}
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.post("/strategies/{strategy_id}/clusters")
async def add_strategy_cluster(
    strategy_id: str,
    payload: StrategyClusterRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        await get_keyword_research_service().strategy_detail(strategy_id, str(user["id"]))
        if not payload.name.strip():
            raise Module01Error("Cluster name is required")
        if payload.pillar_keyword_id and not await get_keywords_explorer_service().get_keyword(payload.pillar_keyword_id):
            raise Module01Error("Keyword not found")
        data = payload.model_dump()
        data["name"] = payload.name.strip()
        return await get_module_repository().add_strategy_cluster(strategy_id=strategy_id, **data)
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.post("/strategies/clusters/{cluster_id}/items")
async def add_strategy_item(
    cluster_id: str,
    payload: StrategyItemRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    repo = get_module_repository()
    owned = False
    for strategy in await repo.list_strategies(str(user["id"])):
        clusters = await repo.list_strategy_clusters(strategy["id"])
        if any(str(cluster["id"]) == str(cluster_id) for cluster in clusters):
            owned = True
            break
    if not owned:
        raise HTTPException(status_code=404, detail="Strategy cluster not found")
    keyword_id = payload.keyword_id
    if not await get_keywords_explorer_service().get_keyword(keyword_id):
        raise HTTPException(status_code=404, detail="Keyword not found")
    return await repo.add_strategy_item(cluster_id=cluster_id, **payload.model_dump())


@router.delete("/strategies/clusters/{cluster_id}/items/{keyword_id}")
async def remove_strategy_item(
    cluster_id: str,
    keyword_id: str,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    repo = get_module_repository()
    owned = False
    for strategy in await repo.list_strategies(str(user["id"])):
        clusters = await repo.list_strategy_clusters(strategy["id"])
        if any(str(cluster["id"]) == str(cluster_id) for cluster in clusters):
            owned = True
            break
    if not owned:
        raise HTTPException(status_code=404, detail="Strategy cluster not found")
    try:
        deleted = await repo.remove_strategy_item(cluster_id, keyword_id)
    except ModuleRepositoryError as exc:
        raise http_error(exc) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Strategy item not found")
    return {"deleted": True}


@router.post("/strategies/items/move")
async def move_strategy_item(payload: MoveClusterItemRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    repo = get_module_repository()
    cluster_strategy: dict[str, str] = {}
    for strategy in await repo.list_strategies(str(user["id"])):
        for cluster in await repo.list_strategy_clusters(strategy["id"]):
            cluster_strategy[str(cluster["id"])] = str(strategy["id"])
    if payload.from_cluster_id not in cluster_strategy or payload.to_cluster_id not in cluster_strategy:
        raise HTTPException(status_code=404, detail="Strategy cluster not found")
    if cluster_strategy[payload.from_cluster_id] != cluster_strategy[payload.to_cluster_id]:
        raise HTTPException(status_code=400, detail="Cannot move items across strategies")
    existing_target = await repo.list_strategy_items(payload.to_cluster_id)
    if any(str(item.get("keyword_id")) == str(payload.keyword_id) for item in existing_target):
        raise HTTPException(status_code=409, detail="Keyword already exists in target cluster")
    try:
        moved = await repo.move_strategy_item(payload.keyword_id, payload.from_cluster_id, payload.to_cluster_id)
    except ModuleRepositoryError as exc:
        raise http_error(exc) from exc
    if not moved:
        raise HTTPException(status_code=404, detail="Strategy item not found")
    keyword = await get_keywords_explorer_service().get_keyword(payload.keyword_id)
    return {
        "item": moved,
        "keyword_metrics_unchanged": True,
        "search_volume": None if not keyword else keyword.get("search_volume"),
        "cpc": None if not keyword else keyword.get("cpc"),
        "difficulty": None if not keyword else keyword.get("difficulty"),
    }
