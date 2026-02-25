"""Templates router for listing pre-defined task templates."""

from fastapi import APIRouter, Depends, HTTPException, status
from typing import Optional

from app.schemas.template import TemplateResponse, TemplateListResponse
from app.core.auth import get_current_user, AuthenticatedUser
from app.services.template import TemplateService, get_template_service, Template

router = APIRouter(prefix="/templates", tags=["templates"])


def template_to_response(template: Template) -> TemplateResponse:
    """Convert Template model to response schema."""
    return TemplateResponse(
        id=template.id,
        name=template.name,
        description=template.description,
        category=template.category,
        initial_prompt=template.initial_prompt,
    )


@router.get("", response_model=TemplateListResponse)
async def list_templates(
    category: Optional[str] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: TemplateService = Depends(get_template_service),
):
    """
    List all available templates.
    
    Returns templates with name, description, and category. Optionally filter
    by category (document, data_analysis, content, webpage).
    """
    templates = service.list_templates(category=category)
    
    return TemplateListResponse(
        templates=[template_to_response(t) for t in templates],
    )


@router.get("/{template_id}", response_model=TemplateResponse)
async def get_template(
    template_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: TemplateService = Depends(get_template_service),
):
    """
    Get a specific template by ID.
    
    Returns the template details including the initial prompt that will be
    used to pre-fill a new conversation.
    """
    template = service.get_template(template_id)
    
    if template is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found",
        )
    
    return template_to_response(template)
