"""
Metrics - Time-series metrics collection and aggregation using Redis.

Provides comprehensive metrics tracking for tasks, LLM usage, tool execution,
and caching with Redis-based time-series storage and aggregation queries.
"""

import logging
import time
import json
import hashlib
from typing import Dict, List, Any, Optional, Literal
from datetime import datetime, timedelta
from collections import defaultdict
from dataclasses import dataclass, asdict

import redis.asyncio as redis

logger = logging.getLogger(__name__)


@dataclass
class MetricPoint:
    """Single metric data point."""
    value: float
    timestamp: float
    tags: Dict[str, str]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


@dataclass
class AggregatedMetric:
    """Aggregated metric result."""
    metric_name: str
    aggregation: str  # avg, sum, count, min, max, p95, p99
    value: float
    start_time: float
    end_time: float
    tags: Dict[str, str]
    sample_count: int

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


class MetricsCollector:
    """
    Time-series metrics collector using Redis.

    Stores metrics in Redis Sorted Sets with automatic 90-day retention.
    Supports tagging, aggregation, and efficient time-range queries.
    """

    # Metric retention period (90 days)
    RETENTION_DAYS = 90
    RETENTION_SECONDS = RETENTION_DAYS * 86400

    # Metric prefixes
    PREFIX_TASK = "metrics:task"
    PREFIX_LLM = "metrics:llm"
    PREFIX_TOOL = "metrics:tool"
    PREFIX_CACHE = "metrics:cache"
    PREFIX_SYSTEM = "metrics:system"

    def __init__(self, redis_client: redis.Redis):
        """
        Initialize metrics collector.

        Args:
            redis_client: Async Redis client
        """
        self.redis = redis_client
        logger.info("MetricsCollector initialized")

    async def record_metric(
        self,
        metric_name: str,
        value: float,
        tags: Optional[Dict[str, str]] = None,
        timestamp: Optional[float] = None,
    ) -> bool:
        """
        Record a metric data point.

        Args:
            metric_name: Metric name (e.g., "task.duration")
            value: Metric value
            tags: Optional tags (e.g., {"user_id": "123", "status": "success"})
            timestamp: Optional timestamp (defaults to now)

        Returns:
            True if recorded successfully
        """
        try:
            tags = tags or {}
            timestamp = timestamp or time.time()

            # Generate key with tag hash
            key = self._generate_metric_key(metric_name, tags)

            # Create metric point
            point = MetricPoint(
                value=value,
                timestamp=timestamp,
                tags=tags,
            )

            # Store in sorted set (score = timestamp)
            await self.redis.zadd(
                key,
                {json.dumps(point.to_dict()): timestamp}
            )

            # Set expiration (90 days from now)
            await self.redis.expire(key, self.RETENTION_SECONDS)

            logger.debug(
                f"Recorded metric: {metric_name}={value} "
                f"tags={tags} timestamp={timestamp}"
            )

            return True

        except Exception as e:
            logger.error(f"Failed to record metric {metric_name}: {e}")
            return False

    async def get_metrics(
        self,
        metric_name: str,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        tags: Optional[Dict[str, str]] = None,
        limit: int = 1000,
    ) -> List[MetricPoint]:
        """
        Retrieve metric data points for a time range.

        Args:
            metric_name: Metric name
            start_time: Start timestamp (defaults to 1 hour ago)
            end_time: End timestamp (defaults to now)
            tags: Optional tag filter
            limit: Maximum number of points to return

        Returns:
            List of MetricPoint objects
        """
        try:
            # Default time range: last hour
            end_time = end_time or time.time()
            start_time = start_time or (end_time - 3600)

            # Generate key
            key = self._generate_metric_key(metric_name, tags or {})

            # Query sorted set by score (timestamp)
            raw_points = await self.redis.zrangebyscore(
                key,
                min=start_time,
                max=end_time,
                start=0,
                num=limit,
            )

            # Parse points
            points = []
            for raw_point in raw_points:
                try:
                    data = json.loads(raw_point)
                    point = MetricPoint(
                        value=data["value"],
                        timestamp=data["timestamp"],
                        tags=data["tags"],
                    )
                    points.append(point)
                except (json.JSONDecodeError, KeyError) as e:
                    logger.warning(f"Failed to parse metric point: {e}")
                    continue

            logger.debug(
                f"Retrieved {len(points)} points for {metric_name} "
                f"from {start_time} to {end_time}"
            )

            return points

        except Exception as e:
            logger.error(f"Failed to get metrics {metric_name}: {e}")
            return []

    async def aggregate_metric(
        self,
        metric_name: str,
        aggregation: Literal["avg", "sum", "count", "min", "max", "p95", "p99"],
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        tags: Optional[Dict[str, str]] = None,
    ) -> Optional[AggregatedMetric]:
        """
        Aggregate metric over a time range.

        Args:
            metric_name: Metric name
            aggregation: Aggregation function
            start_time: Start timestamp
            end_time: End timestamp
            tags: Optional tag filter

        Returns:
            AggregatedMetric or None if no data
        """
        try:
            # Get raw data points
            points = await self.get_metrics(
                metric_name=metric_name,
                start_time=start_time,
                end_time=end_time,
                tags=tags,
            )

            if not points:
                logger.debug(f"No data points for {metric_name}")
                return None

            # Extract values
            values = [p.value for p in points]

            # Calculate aggregation
            if aggregation == "avg":
                result = sum(values) / len(values)
            elif aggregation == "sum":
                result = sum(values)
            elif aggregation == "count":
                result = len(values)
            elif aggregation == "min":
                result = min(values)
            elif aggregation == "max":
                result = max(values)
            elif aggregation == "p95":
                result = self._percentile(values, 95)
            elif aggregation == "p99":
                result = self._percentile(values, 99)
            else:
                raise ValueError(f"Unknown aggregation: {aggregation}")

            # Use actual time range from points
            actual_start = min(p.timestamp for p in points)
            actual_end = max(p.timestamp for p in points)

            aggregated = AggregatedMetric(
                metric_name=metric_name,
                aggregation=aggregation,
                value=result,
                start_time=actual_start,
                end_time=actual_end,
                tags=tags or {},
                sample_count=len(points),
            )

            logger.debug(
                f"Aggregated {metric_name} ({aggregation}): {result} "
                f"from {len(points)} samples"
            )

            return aggregated

        except Exception as e:
            logger.error(f"Failed to aggregate metric {metric_name}: {e}")
            return None

    async def get_metric_summary(
        self,
        metric_name: str,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        tags: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Get comprehensive summary statistics for a metric.

        Args:
            metric_name: Metric name
            start_time: Start timestamp
            end_time: End timestamp
            tags: Optional tag filter

        Returns:
            Dict with avg, min, max, p95, p99, count
        """
        try:
            # Get all aggregations
            aggregations = ["avg", "min", "max", "p95", "p99", "count"]
            results = {}

            for agg in aggregations:
                aggregated = await self.aggregate_metric(
                    metric_name=metric_name,
                    aggregation=agg,
                    start_time=start_time,
                    end_time=end_time,
                    tags=tags,
                )
                if aggregated:
                    results[agg] = aggregated.value

            # Add metadata
            if results:
                results["metric_name"] = metric_name
                results["tags"] = tags or {}
                results["start_time"] = start_time
                results["end_time"] = end_time

            return results

        except Exception as e:
            logger.error(f"Failed to get metric summary {metric_name}: {e}")
            return {}

    async def record_task_created(
        self,
        user_id: str,
        complexity: str,
        conversation_id: Optional[str] = None,
    ) -> bool:
        """Record task creation event."""
        return await self.record_metric(
            metric_name=f"{self.PREFIX_TASK}.created",
            value=1,
            tags={
                "user_id": user_id,
                "complexity": complexity,
                "conversation_id": conversation_id or "unknown",
            },
        )

    async def record_task_completed(
        self,
        user_id: str,
        complexity: str,
        status: str,  # "success" or "failed"
        duration: float,
        conversation_id: Optional[str] = None,
    ) -> bool:
        """Record task completion event."""
        await self.record_metric(
            metric_name=f"{self.PREFIX_TASK}.completed",
            value=1,
            tags={
                "user_id": user_id,
                "complexity": complexity,
                "status": status,
                "conversation_id": conversation_id or "unknown",
            },
        )

        return await self.record_metric(
            metric_name=f"{self.PREFIX_TASK}.duration",
            value=duration,
            tags={
                "user_id": user_id,
                "complexity": complexity,
                "status": status,
            },
        )

    async def record_subtask_execution(
        self,
        tool_name: str,
        duration: float,
        status: str,
        user_id: Optional[str] = None,
    ) -> bool:
        """Record subtask execution metrics."""
        return await self.record_metric(
            metric_name=f"{self.PREFIX_TASK}.subtask_duration",
            value=duration,
            tags={
                "tool": tool_name,
                "status": status,
                "user_id": user_id or "unknown",
            },
        )

    async def record_llm_call(
        self,
        model: str,
        operation: str,
        duration: float,
        input_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
        cached: bool = False,
    ) -> bool:
        """Record LLM API call metrics."""
        await self.record_metric(
            metric_name=f"{self.PREFIX_LLM}.api_call.duration",
            value=duration,
            tags={
                "model": model,
                "operation": operation,
                "cached": "true" if cached else "false",
            },
        )

        if input_tokens is not None:
            await self.record_metric(
                metric_name=f"{self.PREFIX_LLM}.tokens.input",
                value=input_tokens,
                tags={"model": model, "operation": operation},
            )

        if output_tokens is not None:
            await self.record_metric(
                metric_name=f"{self.PREFIX_LLM}.tokens.output",
                value=output_tokens,
                tags={"model": model, "operation": operation},
            )

        return True

    async def record_tool_execution(
        self,
        tool_name: str,
        duration: float,
        status: str,
        user_id: Optional[str] = None,
    ) -> bool:
        """Record tool execution metrics."""
        await self.record_metric(
            metric_name=f"{self.PREFIX_TOOL}.execution.duration",
            value=duration,
            tags={
                "tool": tool_name,
                "status": status,
                "user_id": user_id or "unknown",
            },
        )

        return await self.record_metric(
            metric_name=f"{self.PREFIX_TOOL}.execution.count",
            value=1,
            tags={
                "tool": tool_name,
                "status": status,
            },
        )

    async def record_cache_event(
        self,
        cache_layer: str,  # "tool", "llm", "user"
        event_type: str,   # "hit" or "miss"
        key_prefix: Optional[str] = None,
    ) -> bool:
        """Record cache hit/miss events."""
        return await self.record_metric(
            metric_name=f"{self.PREFIX_CACHE}.{event_type}",
            value=1,
            tags={
                "layer": cache_layer,
                "key_prefix": key_prefix or "unknown",
            },
        )

    async def get_task_success_rate(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        user_id: Optional[str] = None,
    ) -> float:
        """
        Calculate task success rate.

        Returns:
            Success rate as percentage (0-100)
        """
        try:
            tags = {"user_id": user_id} if user_id else {}

            # Get completed tasks
            completed = await self.get_metrics(
                metric_name=f"{self.PREFIX_TASK}.completed",
                start_time=start_time,
                end_time=end_time,
                tags=tags,
            )

            if not completed:
                return 0.0

            # Count successes
            success_count = sum(
                1 for p in completed
                if p.tags.get("status") == "success"
            )

            success_rate = (success_count / len(completed)) * 100

            logger.debug(
                f"Task success rate: {success_rate:.1f}% "
                f"({success_count}/{len(completed)} tasks)"
            )

            return success_rate

        except Exception as e:
            logger.error(f"Failed to calculate success rate: {e}")
            return 0.0

    async def get_cache_hit_rate(
        self,
        cache_layer: str,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> float:
        """
        Calculate cache hit rate for a layer.

        Args:
            cache_layer: Cache layer ("tool", "llm", "user")
            start_time: Start timestamp
            end_time: End timestamp

        Returns:
            Hit rate as percentage (0-100)
        """
        try:
            # Get hits
            hits = await self.get_metrics(
                metric_name=f"{self.PREFIX_CACHE}.hit",
                start_time=start_time,
                end_time=end_time,
                tags={"layer": cache_layer},
            )

            # Get misses
            misses = await self.get_metrics(
                metric_name=f"{self.PREFIX_CACHE}.miss",
                start_time=start_time,
                end_time=end_time,
                tags={"layer": cache_layer},
            )

            total = len(hits) + len(misses)

            if total == 0:
                return 0.0

            hit_rate = (len(hits) / total) * 100

            logger.debug(
                f"{cache_layer} cache hit rate: {hit_rate:.1f}% "
                f"({len(hits)}/{total} requests)"
            )

            return hit_rate

        except Exception as e:
            logger.error(f"Failed to calculate cache hit rate: {e}")
            return 0.0

    async def get_tool_usage_distribution(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> Dict[str, int]:
        """
        Get tool usage distribution.

        Returns:
            Dict mapping tool names to execution counts
        """
        try:
            # Get all tool executions
            executions = await self.get_metrics(
                metric_name=f"{self.PREFIX_TOOL}.execution.count",
                start_time=start_time,
                end_time=end_time,
            )

            # Count by tool
            distribution = defaultdict(int)
            for point in executions:
                tool_name = point.tags.get("tool", "unknown")
                distribution[tool_name] += int(point.value)

            logger.debug(f"Tool usage distribution: {dict(distribution)}")

            return dict(distribution)

        except Exception as e:
            logger.error(f"Failed to get tool usage distribution: {e}")
            return {}

    async def cleanup_old_metrics(
        self,
        older_than_days: int = 90,
    ) -> int:
        """
        Clean up metrics older than specified days.

        Args:
            older_than_days: Delete metrics older than this

        Returns:
            Number of keys deleted
        """
        try:
            cutoff_timestamp = time.time() - (older_than_days * 86400)
            deleted_count = 0

            # Find all metric keys
            pattern = "metrics:*"
            cursor = 0
            keys_to_check = []

            # Scan for metric keys
            while True:
                cursor, keys = await self.redis.scan(
                    cursor=cursor,
                    match=pattern,
                    count=100,
                )
                keys_to_check.extend(keys)

                if cursor == 0:
                    break

            # Clean up old data from each key
            for key in keys_to_check:
                # Remove old entries from sorted set
                removed = await self.redis.zremrangebyscore(
                    key,
                    min=0,
                    max=cutoff_timestamp,
                )
                deleted_count += removed

            logger.info(
                f"Cleaned up {deleted_count} old metric points "
                f"(older than {older_than_days} days)"
            )

            return deleted_count

        except Exception as e:
            logger.error(f"Failed to cleanup old metrics: {e}")
            return 0

    def _generate_metric_key(
        self,
        metric_name: str,
        tags: Dict[str, str],
    ) -> str:
        """
        Generate Redis key for metric with tag hash.

        Args:
            metric_name: Metric name
            tags: Tags dict

        Returns:
            Redis key string
        """
        if not tags:
            return metric_name

        # Generate stable hash from sorted tags
        tag_str = json.dumps(tags, sort_keys=True)
        tag_hash = hashlib.sha256(tag_str.encode()).hexdigest()[:8]

        return f"{metric_name}:{tag_hash}"

    @staticmethod
    def _percentile(values: List[float], percentile: int) -> float:
        """
        Calculate percentile of values.

        Args:
            values: List of numeric values
            percentile: Percentile to calculate (0-100)

        Returns:
            Percentile value
        """
        if not values:
            return 0.0

        sorted_values = sorted(values)
        index = int((percentile / 100) * len(sorted_values))

        # Clamp index
        index = max(0, min(index, len(sorted_values) - 1))

        return sorted_values[index]


# Global metrics collector instance (initialized by app startup)
_metrics_collector: Optional[MetricsCollector] = None


def init_metrics_collector(redis_client: redis.Redis):
    """Initialize global metrics collector."""
    global _metrics_collector
    _metrics_collector = MetricsCollector(redis_client)
    logger.info("Global MetricsCollector initialized")


def get_metrics_collector() -> Optional[MetricsCollector]:
    """Get global metrics collector instance."""
    return _metrics_collector
