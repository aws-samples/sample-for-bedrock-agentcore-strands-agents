"""
Execution Orchestrator - Manages parallel execution of subtasks based on dependencies.

Builds dependency graphs (DAG), orchestrates parallel execution with concurrency limits,
handles failures, and streams real-time progress events.
"""

import logging
import asyncio
from typing import Dict, List, Any, Optional, Set, Callable
from dataclasses import dataclass, field
from datetime import datetime
from collections import defaultdict, deque

from app.agent.planning.planner import TaskPlan, SubTask, TaskComplexity
from app.models.task_plan import SubTaskStatus, PlanStatus

logger = logging.getLogger(__name__)


@dataclass
class ExecutionResult:
    """Result of executing a task plan."""
    plan_id: str
    success: bool
    completed_subtasks: int
    failed_subtasks: int
    total_duration: float
    subtask_results: Dict[str, Any]
    error_message: Optional[str] = None


@dataclass
class DependencyNode:
    """Node in the dependency graph."""
    subtask: SubTask
    dependencies: Set[str] = field(default_factory=set)
    dependents: Set[str] = field(default_factory=set)
    level: int = 0  # Execution level (0 = no dependencies)


class ExecutionOrchestrator:
    """
    Orchestrates parallel execution of subtasks based on dependency graph.

    Uses topological sorting to determine execution layers, executes subtasks
    in parallel with concurrency limits, handles failures, and streams events.
    """

    def __init__(
        self,
        max_concurrent: int = 3,
        retry_limit: int = 2,
        event_callback: Optional[Callable] = None,
    ):
        """
        Initialize the ExecutionOrchestrator.

        Args:
            max_concurrent: Maximum number of parallel subtasks (default: 3)
            retry_limit: Maximum retry attempts for failed subtasks (default: 2)
            event_callback: Async callback for streaming events (WebSocket)
        """
        self.max_concurrent = max_concurrent
        self.retry_limit = retry_limit
        self.event_callback = event_callback
        self.semaphore = asyncio.Semaphore(max_concurrent)
        logger.info(f"ExecutionOrchestrator initialized (max_concurrent={max_concurrent})")

    async def execute_plan(
        self,
        plan: TaskPlan,
        tool_executor: Callable,  # Function to execute tools
        db_session: Any,  # Database session for updating status
    ) -> ExecutionResult:
        """
        Execute a task plan with parallel subtask orchestration.

        Args:
            plan: TaskPlan to execute
            tool_executor: Async function to execute tools (tool_name, inputs) -> result
            db_session: Database session for persisting status updates

        Returns:
            ExecutionResult with success status and results

        Raises:
            ValueError: If dependency graph is invalid (cyclic dependencies)
        """
        start_time = datetime.now()
        logger.info(f"Starting execution of plan {plan.id} ({plan.complexity})")

        try:
            # 1. Build dependency graph
            dep_graph = self._build_dependency_graph(plan.subtasks)

            # 2. Validate graph (detect cycles)
            if self._has_cycle(dep_graph):
                raise ValueError("Cyclic dependencies detected in task plan")

            # 3. Compute execution levels (topological sort)
            levels = self._compute_execution_levels(dep_graph)
            logger.info(f"Execution plan has {len(levels)} levels")

            # 4. Send plan_created event
            await self._send_event({
                "type": "plan_created",
                "data": {
                    "plan_id": plan.id,
                    "subtasks": [st.to_dict() for st in plan.subtasks],
                    "levels": len(levels),
                    "total_estimated_duration": plan.total_estimated_duration,
                }
            })

            # 5. Update plan status to executing
            await self._update_plan_status(db_session, plan.id, PlanStatus.EXECUTING)

            # 6. Execute levels sequentially, tasks within levels in parallel
            subtask_results = {}
            completed = 0
            failed = 0

            for level_idx, level_tasks in enumerate(levels):
                logger.info(f"Executing level {level_idx} with {len(level_tasks)} tasks")

                # Execute all tasks in this level in parallel (up to max_concurrent)
                level_results = await self._execute_level(
                    level_tasks,
                    dep_graph,
                    subtask_results,
                    tool_executor,
                    db_session,
                )

                # Collect results
                for task_id, result in level_results.items():
                    subtask_results[task_id] = result
                    if result.get("success"):
                        completed += 1
                    else:
                        failed += 1

                # Check for critical failures (blocking tasks)
                critical_failures = [
                    task_id for task_id, result in level_results.items()
                    if not result.get("success") and self._is_critical(task_id, dep_graph)
                ]

                if critical_failures:
                    logger.error(f"Critical subtasks failed: {critical_failures}")
                    # Trigger replanning or abort
                    error_msg = f"Critical subtasks failed: {', '.join(critical_failures)}"
                    await self._update_plan_status(
                        db_session, plan.id, PlanStatus.FAILED, error_msg
                    )
                    return ExecutionResult(
                        plan_id=plan.id,
                        success=False,
                        completed_subtasks=completed,
                        failed_subtasks=failed,
                        total_duration=(datetime.now() - start_time).total_seconds(),
                        subtask_results=subtask_results,
                        error_message=error_msg,
                    )

            # 7. All levels completed successfully
            duration = (datetime.now() - start_time).total_seconds()
            logger.info(
                f"Plan {plan.id} completed: {completed} succeeded, {failed} failed, {duration:.1f}s"
            )

            await self._update_plan_status(db_session, plan.id, PlanStatus.COMPLETED)

            return ExecutionResult(
                plan_id=plan.id,
                success=(failed == 0),
                completed_subtasks=completed,
                failed_subtasks=failed,
                total_duration=duration,
                subtask_results=subtask_results,
            )

        except Exception as e:
            logger.warning(f"Plan execution failed: {e}", exc_info=True)
            await self._update_plan_status(db_session, plan.id, PlanStatus.FAILED, str(e))
            raise

    def _build_dependency_graph(self, subtasks: List[SubTask]) -> Dict[str, DependencyNode]:
        """
        Build a dependency graph from subtasks.

        Args:
            subtasks: List of SubTask objects

        Returns:
            Dict mapping subtask_id to DependencyNode
        """
        graph = {}

        # Create nodes
        for subtask in subtasks:
            graph[subtask.id] = DependencyNode(
                subtask=subtask,
                dependencies=set(subtask.dependencies or []),
            )

        # Build reverse edges (dependents)
        for node_id, node in graph.items():
            for dep_id in node.dependencies:
                if dep_id in graph:
                    graph[dep_id].dependents.add(node_id)

        return graph

    def _has_cycle(self, graph: Dict[str, DependencyNode]) -> bool:
        """
        Detect cycles in the dependency graph using DFS.

        Args:
            graph: Dependency graph

        Returns:
            True if cycle exists, False otherwise
        """
        visited = set()
        rec_stack = set()

        def dfs(node_id: str) -> bool:
            visited.add(node_id)
            rec_stack.add(node_id)

            for dependent in graph[node_id].dependents:
                if dependent not in visited:
                    if dfs(dependent):
                        return True
                elif dependent in rec_stack:
                    return True

            rec_stack.remove(node_id)
            return False

        for node_id in graph:
            if node_id not in visited:
                if dfs(node_id):
                    return True

        return False

    def _compute_execution_levels(
        self, graph: Dict[str, DependencyNode]
    ) -> List[List[str]]:
        """
        Compute execution levels using topological sort.

        Level 0: Tasks with no dependencies
        Level 1: Tasks depending only on Level 0
        ...

        Args:
            graph: Dependency graph

        Returns:
            List of levels, each containing subtask IDs
        """
        # Calculate level for each node
        in_degree = {node_id: len(node.dependencies) for node_id, node in graph.items()}
        queue = deque([node_id for node_id, degree in in_degree.items() if degree == 0])

        levels = []
        current_level = []

        while queue:
            # Process all nodes at current level
            level_size = len(queue)
            current_level = []

            for _ in range(level_size):
                node_id = queue.popleft()
                current_level.append(node_id)
                graph[node_id].level = len(levels)

                # Reduce in-degree of dependents
                for dependent in graph[node_id].dependents:
                    in_degree[dependent] -= 1
                    if in_degree[dependent] == 0:
                        queue.append(dependent)

            if current_level:
                levels.append(current_level)

        return levels

    async def _execute_level(
        self,
        task_ids: List[str],
        graph: Dict[str, DependencyNode],
        previous_results: Dict[str, Any],
        tool_executor: Callable,
        db_session: Any,
    ) -> Dict[str, Any]:
        """
        Execute all tasks in a level in parallel.

        Args:
            task_ids: List of subtask IDs in this level
            graph: Dependency graph
            previous_results: Results from previous levels
            tool_executor: Tool execution function
            db_session: Database session

        Returns:
            Dict mapping subtask_id to execution result
        """
        tasks = [
            self._execute_subtask(
                graph[task_id].subtask,
                previous_results,
                tool_executor,
                db_session,
            )
            for task_id in task_ids
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Map results to task IDs
        level_results = {}
        for task_id, result in zip(task_ids, results):
            if isinstance(result, Exception):
                logger.error(f"Subtask {task_id} raised exception: {result}")
                level_results[task_id] = {
                    "success": False,
                    "error": str(result),
                    "result": None,
                }
            else:
                level_results[task_id] = result

        return level_results

    async def _execute_subtask(
        self,
        subtask: SubTask,
        previous_results: Dict[str, Any],
        tool_executor: Callable,
        db_session: Any,
    ) -> Dict[str, Any]:
        """
        Execute a single subtask with retry logic.

        Args:
            subtask: SubTask to execute
            previous_results: Results from dependency subtasks
            tool_executor: Tool execution function
            db_session: Database session

        Returns:
            Dict with success status, result, and metadata
        """
        async with self.semaphore:  # Limit concurrency
            logger.info(f"Executing subtask {subtask.id}: {subtask.description}")

            # Send subtask_started event
            await self._send_event({
                "type": "subtask_started",
                "data": {
                    "subtask_id": subtask.id,
                    "description": subtask.description,
                    "tool": subtask.tool_name,
                }
            })

            # Update subtask status to running
            await self._update_subtask_status(
                db_session, subtask.id, SubTaskStatus.RUNNING
            )

            # Attempt execution with retries
            for attempt in range(self.retry_limit + 1):
                try:
                    start_time = datetime.now()

                    # Resolve inputs with previous results
                    resolved_inputs = self._resolve_inputs(
                        subtask.inputs, previous_results
                    )

                    # Execute tool
                    result = await tool_executor(
                        tool_name=subtask.tool_name,
                        inputs=resolved_inputs,
                    )

                    duration = (datetime.now() - start_time).total_seconds()

                    # Update subtask status to completed
                    await self._update_subtask_status(
                        db_session,
                        subtask.id,
                        SubTaskStatus.COMPLETED,
                        result=result,
                    )

                    # Send subtask_completed event
                    await self._send_event({
                        "type": "subtask_completed",
                        "data": {
                            "subtask_id": subtask.id,
                            "status": "completed",
                            "duration": duration,
                            "result": result,
                        }
                    })

                    logger.info(f"Subtask {subtask.id} completed in {duration:.1f}s")

                    return {
                        "success": True,
                        "result": result,
                        "duration": duration,
                        "attempts": attempt + 1,
                    }

                except Exception as e:
                    logger.warning(
                        f"Subtask {subtask.id} attempt {attempt + 1} failed: {e}"
                    )

                    if attempt == self.retry_limit:
                        # Final failure
                        await self._update_subtask_status(
                            db_session,
                            subtask.id,
                            SubTaskStatus.FAILED,
                            error_message=str(e),
                        )

                        await self._send_event({
                            "type": "subtask_completed",
                            "data": {
                                "subtask_id": subtask.id,
                                "status": "failed",
                                "error": str(e),
                            }
                        })

                        return {
                            "success": False,
                            "error": str(e),
                            "result": None,
                            "attempts": attempt + 1,
                        }

                    # Wait before retry (exponential backoff)
                    await asyncio.sleep(2 ** attempt)

    def _resolve_inputs(
        self, inputs: Dict[str, Any], previous_results: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Resolve input placeholders with results from previous subtasks.

        Supports references like: {"data": "$task_1.result.output"}

        Args:
            inputs: Raw input dict
            previous_results: Results from previous subtasks

        Returns:
            Resolved input dict
        """
        resolved = {}

        for key, value in inputs.items():
            if isinstance(value, str) and value.startswith("$"):
                # Reference to previous result
                ref_parts = value[1:].split(".")
                task_id = ref_parts[0]

                if task_id in previous_results:
                    resolved_value = previous_results[task_id]
                    for part in ref_parts[1:]:
                        if isinstance(resolved_value, dict):
                            resolved_value = resolved_value.get(part)
                        else:
                            break
                    resolved[key] = resolved_value
                else:
                    resolved[key] = value  # Keep original if not found
            else:
                resolved[key] = value

        return resolved

    def _is_critical(self, task_id: str, graph: Dict[str, DependencyNode]) -> bool:
        """
        Check if a subtask is critical (has dependents).

        Args:
            task_id: Subtask ID
            graph: Dependency graph

        Returns:
            True if task has dependents, False otherwise
        """
        return len(graph[task_id].dependents) > 0

    async def _send_event(self, event: Dict[str, Any]):
        """Send event through callback if available."""
        if self.event_callback:
            try:
                await self.event_callback(event)
            except Exception as e:
                logger.error(f"Failed to send event: {e}")

    async def _update_plan_status(
        self,
        db_session: Any,
        plan_id: str,
        status: PlanStatus,
        error_message: Optional[str] = None,
    ):
        """Update task plan status in database."""
        try:
            from app.models.task_plan import TaskPlan as TaskPlanModel

            plan = db_session.query(TaskPlanModel).filter_by(id=plan_id).first()
            if plan:
                plan.status = status
                if status == PlanStatus.COMPLETED:
                    plan.completed_at = datetime.now()
                db_session.commit()
        except Exception as e:
            logger.error(f"Failed to update plan status: {e}")

    async def _update_subtask_status(
        self,
        db_session: Any,
        subtask_id: str,
        status: SubTaskStatus,
        result: Optional[Any] = None,
        error_message: Optional[str] = None,
    ):
        """Update subtask status in database."""
        try:
            from app.models.task_plan import SubTask as SubTaskModel

            subtask = db_session.query(SubTaskModel).filter_by(id=subtask_id).first()
            if subtask:
                subtask.status = status
                if status == SubTaskStatus.RUNNING:
                    subtask.started_at = datetime.now()
                elif status in [SubTaskStatus.COMPLETED, SubTaskStatus.FAILED]:
                    subtask.completed_at = datetime.now()
                    if result is not None:
                        subtask.result = result
                    if error_message:
                        subtask.error_message = error_message
                db_session.commit()
        except Exception as e:
            logger.error(f"Failed to update subtask status: {e}")
