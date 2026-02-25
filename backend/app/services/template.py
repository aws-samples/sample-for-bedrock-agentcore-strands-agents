"""Template service for managing pre-defined task templates."""

from typing import List, Optional
from dataclasses import dataclass
from functools import lru_cache


@dataclass
class Template:
    """Template data model."""
    id: str
    name: str
    description: str
    category: str  # document, data_analysis, content, webpage
    initial_prompt: str


# Seed data for templates
TEMPLATES: List[Template] = [
    # Document templates
    Template(
        id="doc-report",
        name="Business Report",
        description="Create a professional business report with executive summary, analysis, and recommendations.",
        category="document",
        initial_prompt="I need help creating a business report. Please help me structure and write a professional report that includes an executive summary, detailed analysis, and actionable recommendations.",
    ),
    Template(
        id="doc-proposal",
        name="Project Proposal",
        description="Draft a compelling project proposal with objectives, timeline, and budget.",
        category="document",
        initial_prompt="I want to create a project proposal. Help me draft a compelling proposal that includes clear objectives, a realistic timeline, resource requirements, and budget estimates.",
    ),
    Template(
        id="doc-presentation",
        name="Presentation Slides",
        description="Design presentation slides with key points and visual elements.",
        category="document",
        initial_prompt="I need to create a presentation. Help me design effective slides with clear key points, supporting visuals, and a logical flow that engages the audience.",
    ),
    
    # Data analysis templates
    Template(
        id="data-analysis",
        name="Data Analysis Report",
        description="Analyze data and generate insights with visualizations and statistical summaries.",
        category="data_analysis",
        initial_prompt="I have data that needs analysis. Help me analyze this data, identify patterns and trends, create visualizations, and generate a comprehensive report with actionable insights.",
    ),
    Template(
        id="data-dashboard",
        name="Interactive Dashboard",
        description="Create an interactive dashboard to visualize key metrics and KPIs.",
        category="data_analysis",
        initial_prompt="I want to create an interactive dashboard. Help me design and build a dashboard that displays key metrics and KPIs with interactive charts and filters.",
    ),
    Template(
        id="data-forecast",
        name="Trend Forecasting",
        description="Analyze historical data and forecast future trends.",
        category="data_analysis",
        initial_prompt="I need to forecast future trends based on historical data. Help me analyze the data, identify patterns, and create predictions with confidence intervals.",
    ),
    
    # Content creation templates
    Template(
        id="content-blog",
        name="Blog Article",
        description="Write an engaging blog article with SEO optimization.",
        category="content",
        initial_prompt="I want to write a blog article. Help me create an engaging, well-structured article that's optimized for search engines and resonates with readers.",
    ),
    Template(
        id="content-social",
        name="Social Media Content",
        description="Create social media posts with images and captions for multiple platforms.",
        category="content",
        initial_prompt="I need social media content. Help me create engaging posts with compelling captions and eye-catching images optimized for different platforms.",
    ),
    Template(
        id="content-video",
        name="Video Script",
        description="Write a video script with scenes, dialogue, and visual directions.",
        category="content",
        initial_prompt="I want to create a video. Help me write a compelling script with scene descriptions, dialogue, and visual directions that tells a great story.",
    ),
    Template(
        id="content-image",
        name="Image Generation",
        description="Generate custom images based on your description and style preferences.",
        category="content",
        initial_prompt="I need custom images created. Help me generate high-quality images based on my descriptions, with specific styles and compositions.",
    ),
    
    # Web page templates
    Template(
        id="web-landing",
        name="Landing Page",
        description="Design and deploy a conversion-focused landing page.",
        category="webpage",
        initial_prompt="I want to create a landing page. Help me design and build a conversion-focused landing page with compelling copy, clear CTAs, and professional design.",
    ),
    Template(
        id="web-portfolio",
        name="Portfolio Website",
        description="Create a personal or professional portfolio website.",
        category="webpage",
        initial_prompt="I need a portfolio website. Help me create a professional portfolio that showcases my work, skills, and experience in an engaging way.",
    ),
    Template(
        id="web-interactive",
        name="Interactive Web App",
        description="Build an interactive web application with custom functionality.",
        category="webpage",
        initial_prompt="I want to build an interactive web application. Help me design and develop a web app with custom functionality, user interactions, and a polished interface.",
    ),
]


class TemplateService:
    """Service for template operations with caching."""
    
    _instance: Optional['TemplateService'] = None
    
    def __init__(self):
        self._templates = {t.id: t for t in TEMPLATES}
        self._templates_list = list(self._templates.values())
        self._categories = list(set(t.category for t in self._templates.values()))
    
    @classmethod
    def get_instance(cls) -> 'TemplateService':
        """Get singleton instance for caching."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    def list_templates(self, category: str = None) -> List[Template]:
        """
        List all available templates.
        
        Args:
            category: Optional category to filter by
        
        Returns:
            List of Template objects
        """
        if category:
            return [t for t in self._templates_list if t.category == category]
        return self._templates_list
    
    def get_template(self, template_id: str) -> Optional[Template]:
        """
        Get a template by ID.
        
        Args:
            template_id: The template ID
        
        Returns:
            Template object or None if not found
        """
        return self._templates.get(template_id)
    
    def get_categories(self) -> List[str]:
        """Get list of available categories."""
        return self._categories


@lru_cache(maxsize=1)
def get_template_service() -> TemplateService:
    """Dependency to get template service (cached singleton)."""
    return TemplateService.get_instance()
