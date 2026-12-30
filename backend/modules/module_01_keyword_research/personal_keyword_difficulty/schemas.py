"""Personal Keyword Difficulty request schemas."""
from pydantic import BaseModel


class PersonalKdRequest(BaseModel):
    domain: str
    keyword: str
