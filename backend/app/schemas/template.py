from pydantic import BaseModel
from typing import Literal


class TemplateResponse(BaseModel):
    id: str
    name: str
    description: str
    category: Literal["document", "data_analysis", "content", "webpage"]
    initial_prompt: str


class TemplateListResponse(BaseModel):
    templates: list[TemplateResponse]
