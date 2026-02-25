"""
Enhanced Memory Manager - Extends AgentMemoryManager with multi-strategy support.

Implements task history learning, user preference tracking, and context-aware
planning using AWS Bedrock AgentCore Memory with multiple semantic strategies.
"""

import logging
from typing import Optional, List, Dict, Any
from datetime import datetime

# Import from parent directory to avoid circular import with __init__.py
from app.agent.memory_base import AgentMemoryManager

logger = logging.getLogger(__name__)


class EnhancedMemoryManager(AgentMemoryManager):
    """
    Enhanced memory manager with multi-strategy support for learning and context.

    Extends the base AgentMemoryManager to support:
    - UserContext: User background, skills, work domain
    - TaskHistory: Historical task execution experiences
    - UserPreferences: User preferences for tools, formats, interaction style
    """

    async def _create_memory_resource(self) -> str:
        """
        Create a new memory resource with multiple semantic strategies.

        Overrides base implementation to add TaskHistory and UserPreferences strategies.

        Returns:
            Memory resource ID
        """
        try:
            response = self.client.create_memory(
                name=self.memory_id,
                description=f"Enhanced memory for Zmead user {self.user_id}",
                eventExpiryDays=self.event_expiry_days,
                strategies=[
                    # User context: background, skills, domain knowledge
                    {"semanticMemoryStrategy": {"name": "UserContext"}},
                    # Task history: execution patterns, success/failure cases
                    {"semanticMemoryStrategy": {"name": "TaskHistory"}},
                    # User preferences: tool choices, output formats, interaction style
                    {"semanticMemoryStrategy": {"name": "UserPreferences"}},
                ],
            )

            logger.info(
                f"Created enhanced memory with 3 strategies: "
                f"UserContext, TaskHistory, UserPreferences"
            )

            return response["memoryId"]

        except Exception as e:
            logger.warning(f"Failed to create enhanced memory resource: {e}")
            raise

    async def store_task_interaction(
        self,
        user_goal: str,
        complexity: str,
        tools_used: List[str],
        subtask_count: int,
        success: bool,
        duration_sec: float,
        verification_scores: Optional[List[float]] = None,
        error_type: Optional[str] = None,
    ) -> bool:
        """
        Store a task execution record in TaskHistory (LTM).

        Captures execution patterns for future planning optimization.

        Args:
            user_goal: Original user request
            complexity: Task complexity (simple/moderate/complex/multi_phase)
            tools_used: List of tool names used
            subtask_count: Number of subtasks in the plan
            success: Whether the task succeeded
            duration_sec: Total execution duration in seconds
            verification_scores: Quality scores for subtasks
            error_type: Type of error if failed

        Returns:
            True if stored successfully
        """
        if not self._memory_resource_id:
            await self.initialize()

        try:
            # Build semantic fact text
            outcome = "succeeded" if success else "failed"
            tools_str = ", ".join(tools_used) if tools_used else "none"

            fact_text = f"""
Task Execution Record:
User Goal: {user_goal[:200]}
Complexity: {complexity}
Outcome: {outcome}
Duration: {duration_sec:.1f} seconds
Tools Used: {tools_str}
Subtasks: {subtask_count}
"""

            if verification_scores:
                avg_score = sum(verification_scores) / len(verification_scores)
                fact_text += f"Average Quality Score: {avg_score:.1f}/100\n"

            if not success and error_type:
                fact_text += f"Error Type: {error_type}\n"

            # Add execution timestamp
            fact_text += f"Timestamp: {datetime.utcnow().isoformat()}\n"

            # Store to TaskHistory namespace
            return await self.store_fact(fact_text, namespace="TaskHistory")

        except Exception as e:
            logger.error(f"Failed to store task interaction: {e}", exc_info=True)
            return False

    async def store_user_preference(
        self,
        preference_type: str,
        preference_value: str,
        context: Optional[str] = None,
        confidence: float = 1.0,
    ) -> bool:
        """
        Store a user preference in UserPreferences (LTM).

        Examples:
        - Tool choice: "Prefers web_search over browser for simple queries"
        - Output format: "Prefers markdown over plain text"
        - Interaction style: "Prefers detailed explanations"

        Args:
            preference_type: Category of preference
            preference_value: The actual preference
            context: Optional context when this preference was observed
            confidence: Confidence score (0-1)

        Returns:
            True if stored successfully
        """
        if not self._memory_resource_id:
            await self.initialize()

        try:
            fact_text = f"Preference - {preference_type}: {preference_value}"

            if context:
                fact_text += f"\nContext: {context}"

            if confidence < 1.0:
                fact_text += f"\nConfidence: {confidence:.2f}"

            fact_text += f"\nTimestamp: {datetime.utcnow().isoformat()}"

            # Store to UserPreferences namespace
            return await self.store_fact(fact_text, namespace="UserPreferences")

        except Exception as e:
            logger.error(f"Failed to store user preference: {e}", exc_info=True)
            return False

    async def retrieve_relevant_history(
        self,
        current_goal: str,
        max_results: int = 3,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve task execution history relevant to the current goal.

        Uses semantic search to find similar past tasks for learning.

        Args:
            current_goal: The current user goal
            max_results: Maximum number of historical records to return

        Returns:
            List of relevant task execution records
        """
        if not self._memory_resource_id:
            await self.initialize()

        try:
            results = await self.retrieve_context(
                query=current_goal,
                namespace="TaskHistory",
                max_results=max_results,
            )

            logger.info(f"Retrieved {len(results)} relevant task history records")
            return results

        except Exception as e:
            logger.error(f"Failed to retrieve task history: {e}", exc_info=True)
            return []

    async def retrieve_user_preferences(
        self,
        preference_type: Optional[str] = None,
        max_results: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve user preferences from memory.

        Args:
            preference_type: Optional type filter (e.g., "tool_choice")
            max_results: Maximum number of preferences to return

        Returns:
            List of user preferences
        """
        if not self._memory_resource_id:
            await self.initialize()

        try:
            # If type filter is provided, use it as query
            query = preference_type if preference_type else "user preferences"

            results = await self.retrieve_context(
                query=query,
                namespace="UserPreferences",
                max_results=max_results,
            )

            logger.info(f"Retrieved {len(results)} user preferences")
            return results

        except Exception as e:
            logger.error(f"Failed to retrieve user preferences: {e}", exc_info=True)
            return []

    async def build_planning_context(
        self,
        user_goal: str,
        include_history: bool = True,
        include_preferences: bool = True,
    ) -> str:
        """
        Build a context string for task planning with historical insights.

        Retrieves relevant task history and user preferences to inject
        into the TaskPlanner prompt for better planning decisions.

        Args:
            user_goal: The current user goal
            include_history: Whether to include task history
            include_preferences: Whether to include user preferences

        Returns:
            Formatted context string for planning prompt
        """
        if not self._memory_resource_id:
            await self.initialize()

        context_parts = []

        try:
            # Retrieve similar historical tasks
            if include_history:
                history = await self.retrieve_relevant_history(user_goal, max_results=3)
                if history:
                    context_parts.append("## Historical Task Experience:")
                    for i, record in enumerate(history, 1):
                        content = record.get("content", "")
                        # Truncate long content
                        if len(content) > 300:
                            content = content[:300] + "..."
                        context_parts.append(f"{i}. {content}")

            # Retrieve user preferences
            if include_preferences:
                preferences = await self.retrieve_user_preferences(max_results=3)
                if preferences:
                    context_parts.append("\n## User Preferences:")
                    for pref in preferences:
                        content = pref.get("content", "")
                        if len(content) > 200:
                            content = content[:200] + "..."
                        context_parts.append(f"- {content}")

            if context_parts:
                context_parts.insert(
                    0,
                    "## Context from Memory:\n"
                    "Use the following historical insights to optimize your planning strategy.\n"
                )
                return "\n".join(context_parts)
            else:
                return ""

        except Exception as e:
            logger.error(f"Failed to build planning context: {e}", exc_info=True)
            return ""

    async def track_task_event(
        self,
        event_type: str,
        task_data: Dict[str, Any],
        session_id: str,
    ) -> bool:
        """
        Track a task execution event in short-term memory (STM).

        Records real-time task events for session continuity.

        Args:
            event_type: Event type (e.g., "task_started", "subtask_completed")
            task_data: Event data
            session_id: Session identifier

        Returns:
            True if event was stored successfully
        """
        if not self._memory_resource_id:
            await self.initialize()

        try:
            return await self.store_event(
                event_type=event_type,
                content=task_data,
                session_id=session_id,
            )

        except Exception as e:
            logger.error(f"Failed to track task event: {e}", exc_info=True)
            return False

    async def learn_from_feedback(
        self,
        feedback_type: str,
        rating: int,
        feedback_text: Optional[str],
        task_context: Dict[str, Any],
    ) -> bool:
        """
        Learn from explicit user feedback.

        Stores high-value feedback as preferences or task insights.

        Args:
            feedback_type: Type of feedback ("explicit", "implicit", "behavioral")
            rating: Rating score (1-5 stars)
            feedback_text: Optional feedback text
            task_context: Context about the task being rated

        Returns:
            True if feedback was processed successfully
        """
        if not self._memory_resource_id:
            await self.initialize()

        try:
            # Store positive feedback as preferences (rating >= 4)
            if rating >= 4:
                tools_used = task_context.get("tools_used", [])
                if tools_used:
                    preference = f"Successful workflow using: {', '.join(tools_used)}"
                    if feedback_text:
                        preference += f" - User comment: {feedback_text}"

                    await self.store_user_preference(
                        preference_type="successful_workflow",
                        preference_value=preference,
                        context=task_context.get("user_goal", ""),
                        confidence=rating / 5.0,
                    )

            # Store negative feedback as task history for avoidance (rating <= 2)
            elif rating <= 2:
                issue_text = f"""
Task Issue (Rating: {rating}/5):
Goal: {task_context.get('user_goal', 'Unknown')}
Tools: {', '.join(task_context.get('tools_used', []))}
"""
                if feedback_text:
                    issue_text += f"User Feedback: {feedback_text}\n"

                await self.store_fact(issue_text, namespace="TaskHistory")

            logger.info(f"Learned from feedback: rating={rating}, type={feedback_type}")
            return True

        except Exception as e:
            logger.error(f"Failed to learn from feedback: {e}", exc_info=True)
            return False

    async def get_user_context_summary(self) -> Dict[str, Any]:
        """
        Get a summary of the user's context, history, and preferences.

        Useful for displaying to the user or for debugging.

        Returns:
            Dict with counts and sample items from each memory strategy
        """
        if not self._memory_resource_id:
            await self.initialize()

        try:
            # Query each namespace
            user_context = await self.retrieve_context(
                query="user information",
                namespace="UserContext",
                max_results=5,
            )

            task_history = await self.retrieve_context(
                query="recent tasks",
                namespace="TaskHistory",
                max_results=5,
            )

            preferences = await self.retrieve_context(
                query="preferences",
                namespace="UserPreferences",
                max_results=5,
            )

            return {
                "user_context": {
                    "count": len(user_context),
                    "sample": user_context[:2] if user_context else [],
                },
                "task_history": {
                    "count": len(task_history),
                    "sample": task_history[:2] if task_history else [],
                },
                "preferences": {
                    "count": len(preferences),
                    "sample": preferences[:2] if preferences else [],
                },
                "memory_id": self._memory_resource_id,
            }

        except Exception as e:
            logger.error(f"Failed to get context summary: {e}", exc_info=True)
            return {
                "error": str(e),
                "memory_id": self._memory_resource_id,
            }
