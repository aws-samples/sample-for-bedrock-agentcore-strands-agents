"""
Task Planner - Intelligent task decomposition using LLM.

Analyzes user goals and generates structured execution plans with subtasks,
dependencies, and parallel execution opportunities.
"""

import logging
import json
import uuid
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
from enum import Enum

from strands.models import BedrockModel

logger = logging.getLogger(__name__)


class TaskComplexity(str, Enum):
    """Task complexity levels."""
    SIMPLE = "simple"          # Single tool, < 1 min
    MODERATE = "moderate"      # 2-3 tools, < 5 min
    COMPLEX = "complex"        # 4+ tools, > 5 min
    MULTI_PHASE = "multi_phase"  # Multiple phases with dependencies


@dataclass
class SubTask:
    """Individual subtask within a task plan."""
    id: str
    description: str
    tool_name: str
    inputs: Dict[str, Any]
    dependencies: List[str]  # Prerequisite subtask IDs
    can_parallel: bool
    verification_criteria: Dict[str, Any]
    estimated_duration: int  # Estimated duration in seconds

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


@dataclass
class TaskPlan:
    """Complete execution plan for a user goal."""
    id: str
    user_goal: str
    complexity: TaskComplexity
    subtasks: List[SubTask]
    success_criteria: Dict[str, Any]
    fallback_strategies: List[Dict[str, Any]]
    total_estimated_duration: int  # Total estimated duration in seconds

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        data = asdict(self)
        data['subtasks'] = [st.to_dict() for st in self.subtasks]
        return data


class TaskPlanner:
    """
    Analyzes user goals and generates structured execution plans.

    Uses Claude Sonnet 4.5 to decompose complex tasks into executable subtasks
    with dependencies, parallel execution opportunities, and quality criteria.
    """

    # Planning prompt template
    PLANNING_PROMPT = """You are an expert task planning AI. Your role is to analyze user goals and create detailed, executable task plans.

Available tools:
{available_tools}

User goal: {user_goal}

{history_context}

Analyze this goal and create a structured execution plan with the following requirements:

1. **Complexity Analysis**: Determine the task complexity level:
   - simple: Single tool, < 1 minute
   - moderate: 2-3 tools, < 5 minutes
   - complex: 4+ tools, > 5 minutes
   - multi_phase: Multiple phases with dependencies

2. **Task Decomposition**: Break down the goal into specific, executable subtasks.
   Each subtask should:
   - Use exactly ONE tool
   - Have a clear, specific description
   - Include necessary input parameters
   - Specify dependencies on other subtasks (by ID)
   - Indicate if it can run in parallel with others

3. **Dependency Management**: Identify which subtasks depend on others.
   - subtask_2 depends on subtask_1 if it needs subtask_1's output
   - Identify parallelization opportunities (tasks with no dependencies)

4. **Quality Criteria**: Define how to verify each subtask's success.

5. **Fallback Strategies**: Suggest alternative approaches if subtasks fail.

Return your analysis as a JSON object with this exact structure:
{{
  "complexity": "simple|moderate|complex|multi_phase",
  "subtasks": [
    {{
      "id": "task_1",
      "description": "Clear description of what this subtask does",
      "tool_name": "tool_name_from_available_tools",
      "inputs": {{"param1": "value1", "param2": "value2"}},
      "dependencies": [],  // List of subtask IDs this depends on
      "can_parallel": true,  // Can this run in parallel with others?
      "verification_criteria": {{
        "type": "content_quality|file_exists|format_valid",
        "threshold": 70
      }},
      "estimated_duration": 30  // Estimated seconds
    }}
  ],
  "success_criteria": {{
    "description": "What defines overall success",
    "metrics": ["metric1", "metric2"]
  }},
  "fallback_strategies": [
    {{
      "condition": "If subtask X fails",
      "action": "Try alternative approach Y"
    }}
  ]
}}

IMPORTANT:
- Use tool names EXACTLY as listed in available_tools
- Keep subtasks atomic (one tool per subtask)
- Estimate durations realistically
- Identify all parallelization opportunities
- Be specific with verification criteria

Return ONLY the JSON object, no additional text."""

    def __init__(
        self,
        model: Optional[BedrockModel] = None,
        region: str = "us-west-2",
        temperature: float = 0.3,
        cache_manager: Optional[Any] = None,
    ):
        """
        Initialize the TaskPlanner.

        Args:
            model: Optional Bedrock model instance (defaults to Claude Sonnet 4.5)
            region: AWS region for Bedrock
            temperature: LLM temperature (0.3 for consistency)
            cache_manager: Optional cache manager for LLM response caching
        """
        self.model = model or BedrockModel(
            model_id="us.anthropic.claude-sonnet-4-20250514-v1:0",
            region_name=region,
            temperature=temperature,
            max_tokens=4000,
        )
        self.cache_manager = cache_manager
        self.model_id = "us.anthropic.claude-sonnet-4-20250514-v1:0"
        logger.info("TaskPlanner initialized with Claude Sonnet 4.5")

    async def create_plan(
        self,
        user_goal: str,
        available_tools: List[str],
        context: Optional[Dict[str, Any]] = None,
        history_context: str = "",
    ) -> TaskPlan:
        """
        Create an execution plan for the user's goal.

        Args:
            user_goal: The user's original request
            available_tools: List of available tool names
            context: Optional additional context
            history_context: Optional historical context from memory

        Returns:
            TaskPlan with structured subtasks and dependencies

        Raises:
            ValueError: If plan generation fails or produces invalid JSON
        """
        try:
            # Format available tools as a readable list
            tools_list = "\n".join([f"- {tool}" for tool in available_tools])

            # Build the prompt
            prompt = self.PLANNING_PROMPT.format(
                available_tools=tools_list,
                user_goal=user_goal,
                history_context=history_context or "No historical context available.",
            )

            logger.info(f"Generating plan for goal: {user_goal[:100]}...")

            # Call LLM for planning
            response = await self._call_llm(prompt)

            # Parse the JSON response
            plan_data = self._parse_plan_response(response)

            # Create TaskPlan object
            task_plan = self._build_task_plan(user_goal, plan_data)

            logger.info(
                f"Plan created: {task_plan.complexity}, "
                f"{len(task_plan.subtasks)} subtasks, "
                f"~{task_plan.total_estimated_duration}s"
            )

            return task_plan

        except Exception as e:
            logger.error(f"Failed to create task plan: {e}", exc_info=True)
            # Fall back to simple single-task plan
            return self._create_fallback_plan(user_goal, available_tools)

    async def _call_llm(self, prompt: str) -> str:
        """Call the LLM and get response with caching."""
        try:
            # Check cache first
            if self.cache_manager:
                cached_response = await self.cache_manager.get_cached_llm_response(
                    model=self.model_id,
                    prompt=prompt,
                    params={"temperature": 0.3, "max_tokens": 4000},
                )
                if cached_response:
                    logger.info("Using cached LLM response for planning")
                    return cached_response

            # Use synchronous call (Strands handles async internally)
            response = self.model(prompt)
            result = response.message

            # Cache the response
            if self.cache_manager:
                await self.cache_manager.cache_llm_response(
                    model=self.model_id,
                    prompt=prompt,
                    params={"temperature": 0.3, "max_tokens": 4000},
                    response=result,
                )

            return result
        except Exception as e:
            logger.warning(f"LLM call failed: {e}")
            raise

    def _parse_plan_response(self, response: str) -> Dict[str, Any]:
        """
        Parse the LLM's JSON response.

        Args:
            response: Raw LLM response

        Returns:
            Parsed JSON data

        Raises:
            ValueError: If JSON parsing fails
        """
        try:
            # Extract JSON from response (handle markdown code blocks)
            json_str = response.strip()

            # Remove markdown code blocks if present
            if json_str.startswith("```"):
                lines = json_str.split("\n")
                # Remove first line (```json or ```) and last line (```)
                json_str = "\n".join(lines[1:-1])

            # Parse JSON
            plan_data = json.loads(json_str)

            # Validate required fields
            required_fields = ["complexity", "subtasks", "success_criteria", "fallback_strategies"]
            for field in required_fields:
                if field not in plan_data:
                    raise ValueError(f"Missing required field: {field}")

            return plan_data

        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse JSON response: {e}\nResponse: {response[:500]}")
            raise ValueError(f"Invalid JSON response from LLM: {e}")

    def _build_task_plan(self, user_goal: str, plan_data: Dict[str, Any]) -> TaskPlan:
        """
        Build TaskPlan object from parsed data.

        Args:
            user_goal: Original user goal
            plan_data: Parsed plan data from LLM

        Returns:
            TaskPlan instance
        """
        # Create SubTask objects
        subtasks = []
        total_duration = 0

        for st_data in plan_data["subtasks"]:
            subtask = SubTask(
                id=st_data.get("id", f"task_{uuid.uuid4().hex[:8]}"),
                description=st_data["description"],
                tool_name=st_data["tool_name"],
                inputs=st_data.get("inputs", {}),
                dependencies=st_data.get("dependencies", []),
                can_parallel=st_data.get("can_parallel", False),
                verification_criteria=st_data.get("verification_criteria", {}),
                estimated_duration=st_data.get("estimated_duration", 60),
            )
            subtasks.append(subtask)
            total_duration += subtask.estimated_duration

        # Create TaskPlan
        task_plan = TaskPlan(
            id=f"plan_{uuid.uuid4().hex}",
            user_goal=user_goal,
            complexity=TaskComplexity(plan_data["complexity"]),
            subtasks=subtasks,
            success_criteria=plan_data["success_criteria"],
            fallback_strategies=plan_data.get("fallback_strategies", []),
            total_estimated_duration=total_duration,
        )

        return task_plan

    def _create_fallback_plan(
        self,
        user_goal: str,
        available_tools: List[str],
    ) -> TaskPlan:
        """
        Create a simple fallback plan when LLM planning fails.

        Args:
            user_goal: User's goal
            available_tools: Available tools

        Returns:
            Simple TaskPlan with single subtask
        """
        logger.warning("Creating fallback plan (single task)")

        # Use the first available tool or a generic one
        tool_name = available_tools[0] if available_tools else "code_interpreter"

        subtask = SubTask(
            id="task_1",
            description=f"Execute: {user_goal}",
            tool_name=tool_name,
            inputs={"instruction": user_goal},
            dependencies=[],
            can_parallel=False,
            verification_criteria={"type": "content_quality", "threshold": 70},
            estimated_duration=120,
        )

        return TaskPlan(
            id=f"plan_{uuid.uuid4().hex}",
            user_goal=user_goal,
            complexity=TaskComplexity.SIMPLE,
            subtasks=[subtask],
            success_criteria={
                "description": "Task completes without errors",
                "metrics": ["completion"]
            },
            fallback_strategies=[],
            total_estimated_duration=120,
        )
