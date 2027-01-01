"""Keyword list and strategy request schemas."""
from pydantic import BaseModel


class ListRequest(BaseModel):
    name: str


class ListItemRequest(BaseModel):
    keyword_id: str | None = None
    keyword: str | None = None


class ListImportRequest(BaseModel):
    keywords: list[str] | None = None
    csv: str | None = None


class MoveListItemRequest(BaseModel):
    keyword_id: str
    target_list_id: str


class StrategyRequest(BaseModel):
    name: str


class StrategyFromListRequest(BaseModel):
    list_id: str
    name: str | None = None


class StrategyClusterRequest(BaseModel):
    name: str
    pillar_keyword_id: str | None = None
    suggested_pillar_page: str | None = None


class StrategyItemRequest(BaseModel):
    keyword_id: str
    role: str = "supporting"
    suggested_page: str | None = None


class MoveClusterItemRequest(BaseModel):
    keyword_id: str
    from_cluster_id: str
    to_cluster_id: str
