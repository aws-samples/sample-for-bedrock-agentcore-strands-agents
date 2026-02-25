"""Analytics API endpoints - Expose metrics and insights."""

import logging
import time
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.metrics import get_metrics_collector, MetricsCollector
from app.core.database import get_db
from app.core.redis import get_session_storage, SessionStorage
from app.services.auth import AuthService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


# Request/Response Models
class TimeRange(BaseModel):
    """Time range for analytics queries."""
    start_time: Optional[float] = Field(
        None,
        description="Start timestamp (Unix epoch). Defaults to 24h ago."
    )
    end_time: Optional[float] = Field(
        None,
        description="End timestamp (Unix epoch). Defaults to now."
    )

    @property
    def start(self) -> float:
        """Get start timestamp with default."""
        if self.start_time is not None:
            return self.start_time
        # Default: 24 hours ago
        return time.time() - 86400

    @property
    def end(self) -> float:
        """Get end timestamp with default."""
        if self.end_time is not None:
            return self.end_time
        return time.time()


class OverviewStatsResponse(BaseModel):
    """Overview statistics response."""
    task_success_rate: float = Field(..., description="Task success rate (%)")
    avg_task_duration: float = Field(..., description="Average task duration (seconds)")
    total_tasks: int = Field(..., description="Total tasks completed")
    cache_hit_rate: Dict[str, float] = Field(
        ...,
        description="Cache hit rates by layer (tool, llm, user)"
    )
    llm_api_calls: int = Field(..., description="Total LLM API calls")
    avg_llm_latency: float = Field(..., description="Average LLM latency (seconds)")
    time_range: Dict[str, float] = Field(..., description="Query time range")


class TrendDataPoint(BaseModel):
    """Single data point for trend charts."""
    timestamp: float
    value: float


class TrendResponse(BaseModel):
    """Trend data response."""
    metric_name: str
    data_points: List[TrendDataPoint]
    aggregation: str
    time_range: Dict[str, float]


class ToolUsageResponse(BaseModel):
    """Tool usage distribution response."""
    tool_name: str
    count: int
    percentage: float


class ErrorSummary(BaseModel):
    """Error summary statistics."""
    tool: str
    error_count: int
    failure_rate: float


class AggregateResponse(BaseModel):
    """Generic aggregated metric response."""
    metric_name: str
    aggregation: str
    value: float
    sample_count: int
    time_range: Dict[str, float]
    tags: Dict[str, str]


# Helper Functions
def get_metrics() -> MetricsCollector:
    """Dependency to get metrics collector."""
    collector = get_metrics_collector()
    if not collector:
        raise HTTPException(
            status_code=503,
            detail="Metrics collector not initialized"
        )
    return collector


async def get_current_user(
    token: str = Query(..., description="Session token"),
    db: AsyncSession = Depends(get_db),
    session_storage: SessionStorage = Depends(get_session_storage),
) -> dict:
    """Get current user from session token."""
    auth_service = AuthService(db, session_storage)
    session_info = await auth_service.validate_session(token)

    if not session_info:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return {
        "user_id": session_info.get("user_id"),
        "is_admin": session_info.get("is_admin", False),
    }


# Endpoints
@router.get("/overview", response_model=OverviewStatsResponse)
async def get_overview_stats(
    start_time: Optional[float] = Query(None, description="Start timestamp"),
    end_time: Optional[float] = Query(None, description="End timestamp"),
    user_id: Optional[str] = Query(None, description="Filter by user ID"),
    metrics: MetricsCollector = Depends(get_metrics),
    auth: dict = Depends(get_current_user),
):
    """
    Get overview statistics for the dashboard.

    Provides high-level metrics including task success rate, average duration,
    cache hit rates, and LLM usage statistics.
    """
    try:
        time_range_obj = TimeRange(start_time=start_time, end_time=end_time)
        start = time_range_obj.start
        end = time_range_obj.end

        # Use requesting user's ID if not admin
        if not auth.get("is_admin"):
            user_id = auth["user_id"]

        logger.info(
            f"Getting overview stats for user={user_id} "
            f"from {start} to {end}"
        )

        # Task success rate
        success_rate = await metrics.get_task_success_rate(
            start_time=start,
            end_time=end,
            user_id=user_id,
        )

        # Average task duration
        avg_duration_result = await metrics.aggregate_metric(
            metric_name="metrics:task.duration",
            aggregation="avg",
            start_time=start,
            end_time=end,
            tags={"user_id": user_id} if user_id else None,
        )
        avg_task_duration = avg_duration_result.value if avg_duration_result else 0.0

        # Total tasks
        total_tasks_result = await metrics.aggregate_metric(
            metric_name="metrics:task.completed",
            aggregation="count",
            start_time=start,
            end_time=end,
            tags={"user_id": user_id} if user_id else None,
        )
        total_tasks = int(total_tasks_result.value) if total_tasks_result else 0

        # Cache hit rates
        cache_hit_rates = {}
        for layer in ["tool", "llm", "user"]:
            hit_rate = await metrics.get_cache_hit_rate(
                cache_layer=layer,
                start_time=start,
                end_time=end,
            )
            cache_hit_rates[layer] = hit_rate

        # LLM API calls
        llm_calls_result = await metrics.aggregate_metric(
            metric_name="metrics:llm.api_call.duration",
            aggregation="count",
            start_time=start,
            end_time=end,
        )
        llm_api_calls = int(llm_calls_result.value) if llm_calls_result else 0

        # Average LLM latency
        llm_latency_result = await metrics.aggregate_metric(
            metric_name="metrics:llm.api_call.duration",
            aggregation="avg",
            start_time=start,
            end_time=end,
        )
        avg_llm_latency = llm_latency_result.value if llm_latency_result else 0.0

        return OverviewStatsResponse(
            task_success_rate=success_rate,
            avg_task_duration=avg_task_duration,
            total_tasks=total_tasks,
            cache_hit_rate=cache_hit_rates,
            llm_api_calls=llm_api_calls,
            avg_llm_latency=avg_llm_latency,
            time_range={"start": start, "end": end},
        )

    except Exception as e:
        logger.warning(f"Failed to get overview stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/trends", response_model=TrendResponse)
async def get_trend_data(
    metric: str = Query(
        ...,
        description="Metric name (e.g., 'task.duration', 'llm.api_call.duration')"
    ),
    aggregation: Literal["avg", "sum", "count", "min", "max", "p95", "p99"] = Query(
        "avg",
        description="Aggregation function"
    ),
    start_time: Optional[float] = Query(None, description="Start timestamp"),
    end_time: Optional[float] = Query(None, description="End timestamp"),
    interval: int = Query(
        3600,
        description="Bucket interval in seconds (default: 1 hour)",
        ge=60,
        le=86400,
    ),
    metrics_collector: MetricsCollector = Depends(get_metrics),
    auth: dict = Depends(get_current_user),
):
    """
    Get trend data for a metric over time.

    Returns time-series data points aggregated by the specified interval.
    Useful for line charts and area charts.
    """
    try:
        time_range_obj = TimeRange(start_time=start_time, end_time=end_time)
        start = time_range_obj.start
        end = time_range_obj.end

        logger.info(
            f"Getting trend data for {metric} ({aggregation}) "
            f"from {start} to {end} with interval {interval}s"
        )

        # Get raw data points
        full_metric_name = f"metrics:{metric}" if not metric.startswith("metrics:") else metric
        points = await metrics_collector.get_metrics(
            metric_name=full_metric_name,
            start_time=start,
            end_time=end,
        )

        # Bucket points by interval
        buckets: Dict[int, List[float]] = {}
        for point in points:
            bucket_timestamp = int(point.timestamp // interval) * interval
            if bucket_timestamp not in buckets:
                buckets[bucket_timestamp] = []
            buckets[bucket_timestamp].append(point.value)

        # Aggregate each bucket
        data_points = []
        for bucket_time in sorted(buckets.keys()):
            values = buckets[bucket_time]

            if aggregation == "avg":
                value = sum(values) / len(values)
            elif aggregation == "sum":
                value = sum(values)
            elif aggregation == "count":
                value = len(values)
            elif aggregation == "min":
                value = min(values)
            elif aggregation == "max":
                value = max(values)
            elif aggregation == "p95":
                value = metrics_collector._percentile(values, 95)
            elif aggregation == "p99":
                value = metrics_collector._percentile(values, 99)
            else:
                value = sum(values) / len(values)

            data_points.append(
                TrendDataPoint(timestamp=float(bucket_time), value=value)
            )

        return TrendResponse(
            metric_name=metric,
            data_points=data_points,
            aggregation=aggregation,
            time_range={"start": start, "end": end},
        )

    except Exception as e:
        logger.warning(f"Failed to get trend data: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tool_usage", response_model=List[ToolUsageResponse])
async def get_tool_usage_distribution(
    start_time: Optional[float] = Query(None, description="Start timestamp"),
    end_time: Optional[float] = Query(None, description="End timestamp"),
    metrics: MetricsCollector = Depends(get_metrics),
    auth: dict = Depends(get_current_user),
):
    """
    Get tool usage distribution.

    Returns the number and percentage of executions for each tool.
    Useful for pie charts and bar charts.
    """
    try:
        time_range_obj = TimeRange(start_time=start_time, end_time=end_time)
        start = time_range_obj.start
        end = time_range_obj.end

        logger.info(f"Getting tool usage distribution from {start} to {end}")

        # Get distribution
        distribution = await metrics.get_tool_usage_distribution(
            start_time=start,
            end_time=end,
        )

        if not distribution:
            return []

        # Calculate total and percentages
        total = sum(distribution.values())
        results = []

        for tool_name, count in sorted(
            distribution.items(),
            key=lambda x: x[1],
            reverse=True
        ):
            percentage = (count / total * 100) if total > 0 else 0.0
            results.append(
                ToolUsageResponse(
                    tool_name=tool_name,
                    count=count,
                    percentage=percentage,
                )
            )

        return results

    except Exception as e:
        logger.warning(f"Failed to get tool usage distribution: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/errors", response_model=List[ErrorSummary])
async def get_error_statistics(
    start_time: Optional[float] = Query(None, description="Start timestamp"),
    end_time: Optional[float] = Query(None, description="End timestamp"),
    metrics: MetricsCollector = Depends(get_metrics),
    auth: dict = Depends(get_current_user),
):
    """
    Get error statistics by tool.

    Returns error counts and failure rates for each tool.
    """
    try:
        time_range_obj = TimeRange(start_time=start_time, end_time=end_time)
        start = time_range_obj.start
        end = time_range_obj.end

        logger.info(f"Getting error statistics from {start} to {end}")

        # Get all tool executions
        all_executions = await metrics.get_metrics(
            metric_name="metrics:tool.execution.count",
            start_time=start,
            end_time=end,
        )

        # Count by tool and status
        tool_stats: Dict[str, Dict[str, int]] = {}
        for point in all_executions:
            tool = point.tags.get("tool", "unknown")
            status = point.tags.get("status", "unknown")

            if tool not in tool_stats:
                tool_stats[tool] = {"success": 0, "failed": 0}

            if status == "failed":
                tool_stats[tool]["failed"] += int(point.value)
            else:
                tool_stats[tool]["success"] += int(point.value)

        # Calculate failure rates
        results = []
        for tool, stats in sorted(
            tool_stats.items(),
            key=lambda x: x[1]["failed"],
            reverse=True
        ):
            total = stats["success"] + stats["failed"]
            failure_rate = (stats["failed"] / total * 100) if total > 0 else 0.0

            results.append(
                ErrorSummary(
                    tool=tool,
                    error_count=stats["failed"],
                    failure_rate=failure_rate,
                )
            )

        return results

    except Exception as e:
        logger.warning(f"Failed to get error statistics: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/aggregate", response_model=AggregateResponse)
async def aggregate_metric(
    metric: str = Query(..., description="Metric name"),
    aggregation: Literal["avg", "sum", "count", "min", "max", "p95", "p99"] = Query(
        ...,
        description="Aggregation function"
    ),
    start_time: Optional[float] = Query(None, description="Start timestamp"),
    end_time: Optional[float] = Query(None, description="End timestamp"),
    metrics: MetricsCollector = Depends(get_metrics),
    auth: dict = Depends(get_current_user),
):
    """
    Aggregate a metric over a time range.

    Generic endpoint for computing aggregations like average, sum, percentiles, etc.
    """
    try:
        time_range_obj = TimeRange(start_time=start_time, end_time=end_time)
        start = time_range_obj.start
        end = time_range_obj.end

        logger.info(
            f"Aggregating {metric} ({aggregation}) from {start} to {end}"
        )

        # Perform aggregation
        full_metric_name = f"metrics:{metric}" if not metric.startswith("metrics:") else metric
        result = await metrics.aggregate_metric(
            metric_name=full_metric_name,
            aggregation=aggregation,
            start_time=start,
            end_time=end,
        )

        if not result:
            raise HTTPException(
                status_code=404,
                detail=f"No data found for metric '{metric}' in the specified time range"
            )

        return AggregateResponse(
            metric_name=metric,
            aggregation=aggregation,
            value=result.value,
            sample_count=result.sample_count,
            time_range={"start": start, "end": end},
            tags=result.tags,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to aggregate metric: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/summary")
async def get_metric_summary(
    metric: str = Query(..., description="Metric name"),
    start_time: Optional[float] = Query(None, description="Start timestamp"),
    end_time: Optional[float] = Query(None, description="End timestamp"),
    metrics: MetricsCollector = Depends(get_metrics),
    auth: dict = Depends(get_current_user),
):
    """
    Get comprehensive summary statistics for a metric.

    Returns avg, min, max, p95, p99, and count in a single response.
    """
    try:
        time_range_obj = TimeRange(start_time=start_time, end_time=end_time)
        start = time_range_obj.start
        end = time_range_obj.end

        logger.info(f"Getting summary for {metric} from {start} to {end}")

        # Get summary
        full_metric_name = f"metrics:{metric}" if not metric.startswith("metrics:") else metric
        summary = await metrics.get_metric_summary(
            metric_name=full_metric_name,
            start_time=start,
            end_time=end,
        )

        if not summary:
            raise HTTPException(
                status_code=404,
                detail=f"No data found for metric '{metric}' in the specified time range"
            )

        return summary

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get metric summary: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
