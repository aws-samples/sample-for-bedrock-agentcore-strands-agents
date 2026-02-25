"""
Agent tools module for Zmead AI Agent.
Contains all tool implementations for the agent.
"""

from typing import List, Any, Optional, Callable, Tuple
from app.agent.config import AgentConfig


def get_agent_tools(
    user_id: str,
    conversation_id: str,
    config: AgentConfig,
    browser_event_callback: Optional[Callable] = None,
    domain_tool_names: Optional[List[str]] = None,
) -> Tuple[List[Any], Any]:
    """
    Get tools for the Zmead Agent.

    Tools are split into two tiers:
    - **Core tools** — always loaded (code, browser, search, files, deploy,
      code-gen, image-gen, video-gen, knowledge, tasks).
    - **Domain tools** — loaded only when requested via *domain_tool_names*,
      which is derived from the ``tools`` field in enabled SKILL.md files.

    Args:
        user_id: The user's unique identifier
        conversation_id: The conversation's unique identifier
        config: Agent configuration
        browser_event_callback: Optional callback for browser events
        domain_tool_names: List of domain tool identifiers to load.
            Valid names: ``aws_pricing``, ``architecture_diagram``,
            ``competitor_mapping``, ``content_review``, ``billing_analysis``.
            When ``None`` or empty, no domain tools are loaded.

    Returns:
        Tuple of (list of tool instances, browser tool instance)
    """
    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"get_agent_tools called with:")
    logger.info(f"  - aws_region: {config.aws_region}")
    logger.info(f"  - image_model_id: {config.image_model_id}")
    logger.info(f"  - video_model_id: {config.video_model_id}")
    logger.info(f"  - domain_tool_names: {domain_tool_names}")
    
    from app.agent.tools.code_interpreter import CodeInterpreterTool
    from app.agent.tools.browser import BrowserTool
    from app.agent.tools.web_search import WebSearchTool
    from app.agent.tools.file_operations import FileOperationsTool
    from app.agent.tools.web_deployment import WebDeploymentTool
    from app.agent.tools.code_generation import CodeGenerationTool
    from app.agent.tools.image_generation import ImageGenerationTool
    from app.agent.tools.video_generation import VideoGenerationTool
    from app.agent.tools.knowledge_base import KnowledgeBaseTool
    from app.agent.tools.task_manager import TaskManagerTool
    from app.core.database import get_session_maker
    
    tools = []
    
    # DB session factory for tools that need database access
    _session_maker = get_session_maker()
    
    async def _db_session_factory():
        return _session_maker()
    
    # ===================================================================
    # Core Tools — always loaded
    # ===================================================================
    
    # Code Interpreter Tool - ALWAYS use AgentCore for security isolation
    code_interpreter = CodeInterpreterTool(
        region=config.aws_region,
        timeout_seconds=config.code_execution_timeout,
        user_id=user_id,
        conversation_id=conversation_id,
        use_agentcore=True,  # Required for security - isolates code execution
    )
    tools.append(code_interpreter.execute_code)
    
    # Browser Tool
    browser = BrowserTool(
        region=config.aws_region,
        user_id=user_id,
        conversation_id=conversation_id,
        event_callback=browser_event_callback,
    )
    tools.extend([
        browser.navigate,
        browser.click,
        browser.fill,
        browser.screenshot,
        browser.get_content,
    ])
    
    # Web Search Tool (uses Nova 2 Lite Web Grounding)
    # Web Grounding requires US region, use us-east-1 for best availability
    web_search = WebSearchTool(region="us-east-1")
    tools.append(web_search.search)
    
    # File Operations Tool
    file_ops = FileOperationsTool(
        user_id=user_id,
        conversation_id=conversation_id,
    )
    tools.extend([
        file_ops.create_file,
        file_ops.read_file,
        file_ops.list_files,
    ])
    
    # Web Deployment Tool
    web_deploy = WebDeploymentTool(
        user_id=user_id,
        conversation_id=conversation_id,
    )
    tools.append(web_deploy.deploy)
    
    # Code Generation Tool
    code_gen = CodeGenerationTool(
        model_id=config.conversational_model_id,
        region=config.aws_region,
    )
    tools.append(code_gen.generate)
    
    # Image Generation Tool
    image_gen = ImageGenerationTool(
        model_id=config.image_model_id,
        region=config.aws_region,
        user_id=user_id,
        conversation_id=conversation_id,
    )
    tools.append(image_gen.generate)
    
    # Video Generation Tool
    video_gen = VideoGenerationTool(
        model_id=config.video_model_id,
        region=config.aws_region,
        user_id=user_id,
        conversation_id=conversation_id,
    )
    tools.append(video_gen.generate)
    
    # Knowledge Base Tool
    kb = KnowledgeBaseTool(
        user_id=user_id,
        conversation_id=conversation_id,
        db_session_factory=_db_session_factory,
    )
    tools.extend([
        kb.save_knowledge, kb.search_knowledge, kb.delete_knowledge,
        kb.import_url, kb.publish_knowledge, kb.unpublish_knowledge,
    ])
    
    # Task Manager Tool
    task_mgr = TaskManagerTool(
        user_id=user_id,
        db_session_factory=_db_session_factory,
    )
    tools.extend([
        task_mgr.create_task, task_mgr.list_tasks, task_mgr.complete_task,
        task_mgr.get_weekly_summary, task_mgr.check_reminders,
    ])
    
    # ===================================================================
    # Domain Tools — loaded only when required by enabled skills
    # ===================================================================
    
    requested = set(domain_tool_names or [])
    
    if "aws_pricing" in requested:
        from app.agent.tools.aws_pricing import AWSPricingTool
        pricing = AWSPricingTool(region=config.aws_region)
        tools.append(pricing.query_price)
        logger.info("  [domain] loaded: aws_pricing")
    
    if "architecture_diagram" in requested:
        from app.agent.tools.architecture_diagram import ArchitectureDiagramTool
        arch_diagram = ArchitectureDiagramTool(
            user_id=user_id, conversation_id=conversation_id,
        )
        tools.extend([
            arch_diagram.generate_diagram,
            arch_diagram.modify_diagram,
            arch_diagram.list_aws_icons,
        ])
        logger.info("  [domain] loaded: architecture_diagram")
    
    if "competitor_mapping" in requested:
        from app.agent.tools.competitor_mapping import CompetitorMappingTool
        competitor = CompetitorMappingTool()
        tools.append(competitor.map_competitor)
        logger.info("  [domain] loaded: competitor_mapping")
    
    if "content_review" in requested:
        from app.agent.tools.content_review import ContentReviewTool
        content_review = ContentReviewTool()
        tools.append(content_review.review_content)
        logger.info("  [domain] loaded: content_review")
    
    if "billing_analysis" in requested:
        from app.agent.tools.billing_analysis import BillingAnalysisTool
        billing = BillingAnalysisTool(
            user_id=user_id,
            conversation_id=conversation_id,
        )
        tools.append(billing.analyze_billing)
        logger.info("  [domain] loaded: billing_analysis")
    
    logger.info(f"  Total tools loaded: {len(tools)} (domain: {len(requested & {'aws_pricing','architecture_diagram','competitor_mapping','content_review','billing_analysis'})})")
    
    return tools, browser


__all__ = ["get_agent_tools"]
