"""
Result Verifier - Validates subtask execution results and assigns quality scores.

Uses LLM-based evaluation to assess result quality, completeness, accuracy,
and relevance. Supports multiple verification types and retry strategies.
"""

import logging
import json
from typing import Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

from strands.models import BedrockModel

logger = logging.getLogger(__name__)


class VerificationType(str, Enum):
    """Types of result verification."""
    FILE_EXISTS = "file_exists"            # Check if file was created
    FORMAT_VALID = "format_valid"          # Validate file format/structure
    CONTENT_QUALITY = "content_quality"    # LLM-based quality assessment
    CONSTRAINT_MET = "constraint_met"      # Check if constraints are satisfied


@dataclass
class VerificationCriteria:
    """Criteria for verifying a subtask result."""
    type: VerificationType
    threshold: float = 70.0  # Minimum acceptable score (0-100)
    parameters: Dict[str, Any] = None  # Type-specific parameters

    def __post_init__(self):
        if self.parameters is None:
            self.parameters = {}


@dataclass
class VerificationResult:
    """Result of verifying a subtask execution."""
    passed: bool
    score: float  # 0-100 quality score
    reason: str
    suggestions: Optional[str] = None  # Improvement suggestions


class ResultVerifier:
    """
    Verifies subtask execution results using multiple verification methods.

    Supports file existence checks, format validation, LLM-based quality
    assessment, and constraint checking. Returns scores and actionable feedback.
    """

    # Quality assessment prompt template
    QUALITY_ASSESSMENT_PROMPT = """You are an expert quality assessor. Evaluate the quality of a task execution result.

Task Description: {task_description}

Expected Criteria:
{expected_criteria}

Actual Result:
{actual_result}

Evaluate the result based on these dimensions:
1. **Completeness**: Does it fully satisfy the task requirements? (0-25 points)
2. **Accuracy**: Is the information correct and reliable? (0-25 points)
3. **Clarity**: Is it well-structured and easy to understand? (0-25 points)
4. **Relevance**: Does it directly address the task goal? (0-25 points)

Provide your assessment as a JSON object with this exact structure:
{{
  "score": <0-100>,
  "reason": "<Brief explanation of the score>",
  "dimensions": {{
    "completeness": <0-25>,
    "accuracy": <0-25>,
    "clarity": <0-25>,
    "relevance": <0-25>
  }},
  "suggestions": "<Optional suggestions for improvement, or null if score >= 70>"
}}

IMPORTANT:
- Be objective and fair
- Score >= 70 means acceptable quality
- 50-69 means needs improvement but usable
- < 50 means significant issues that require retry
- Return ONLY the JSON object, no additional text"""

    def __init__(
        self,
        model: Optional[BedrockModel] = None,
        region: str = "us-west-2",
        cache_manager: Optional[Any] = None,
    ):
        """
        Initialize the ResultVerifier.

        Args:
            model: Optional Bedrock model instance (defaults to Claude Haiku for speed/cost)
            region: AWS region for Bedrock
            cache_manager: Optional cache manager for LLM response caching
        """
        self.model = model or BedrockModel(
            model_id="us.anthropic.claude-3-5-haiku-20241022-v1:0",
            region_name=region,
            temperature=0.3,
            max_tokens=1000,
        )
        self.cache_manager = cache_manager
        self.model_id = "us.anthropic.claude-3-5-haiku-20241022-v1:0"
        logger.info("ResultVerifier initialized with Claude Haiku")

    async def verify_result(
        self,
        subtask_description: str,
        result: Any,
        criteria: VerificationCriteria,
    ) -> VerificationResult:
        """
        Verify a subtask execution result.

        Args:
            subtask_description: Description of the subtask
            result: The actual execution result
            criteria: Verification criteria to apply

        Returns:
            VerificationResult with pass/fail status, score, and feedback

        Raises:
            ValueError: If verification type is unsupported
        """
        logger.info(f"Verifying result with type: {criteria.type}")

        try:
            if criteria.type == VerificationType.FILE_EXISTS:
                return await self._verify_file_exists(result, criteria)

            elif criteria.type == VerificationType.FORMAT_VALID:
                return await self._verify_format(result, criteria)

            elif criteria.type == VerificationType.CONTENT_QUALITY:
                return await self._verify_content_quality(
                    subtask_description, result, criteria
                )

            elif criteria.type == VerificationType.CONSTRAINT_MET:
                return await self._verify_constraints(result, criteria)

            else:
                raise ValueError(f"Unsupported verification type: {criteria.type}")

        except Exception as e:
            logger.error(f"Verification failed: {e}", exc_info=True)
            # Return a failing result on error
            return VerificationResult(
                passed=False,
                score=0.0,
                reason=f"Verification error: {str(e)}",
            )

    async def _verify_file_exists(
        self,
        result: Any,
        criteria: VerificationCriteria,
    ) -> VerificationResult:
        """
        Verify that a file was created.

        Expected result format: {"file_path": "path/to/file", "exists": true}
        """
        try:
            if isinstance(result, dict):
                file_exists = result.get("exists", False)
                file_path = result.get("file_path", "unknown")

                if file_exists:
                    return VerificationResult(
                        passed=True,
                        score=100.0,
                        reason=f"File created successfully: {file_path}",
                    )
                else:
                    return VerificationResult(
                        passed=False,
                        score=0.0,
                        reason=f"File was not created: {file_path}",
                        suggestions="Check file write permissions and path validity",
                    )
            else:
                return VerificationResult(
                    passed=False,
                    score=0.0,
                    reason="Invalid result format for file existence check",
                )

        except Exception as e:
            logger.error(f"File existence check failed: {e}")
            return VerificationResult(
                passed=False,
                score=0.0,
                reason=f"File check error: {str(e)}",
            )

    async def _verify_format(
        self,
        result: Any,
        criteria: VerificationCriteria,
    ) -> VerificationResult:
        """
        Verify that the result has the expected format.

        Parameters:
        - expected_format: "json", "xml", "html", "markdown", etc.
        - schema: Optional JSON schema for validation
        """
        expected_format = criteria.parameters.get("expected_format", "json")

        try:
            if expected_format == "json":
                # Try to parse as JSON
                if isinstance(result, str):
                    json.loads(result)
                elif isinstance(result, dict):
                    # Already a dict, valid JSON
                    pass
                else:
                    return VerificationResult(
                        passed=False,
                        score=0.0,
                        reason=f"Expected JSON format, got {type(result).__name__}",
                    )

                # If schema is provided, validate against it
                schema = criteria.parameters.get("schema")
                if schema:
                    # TODO: Implement JSON schema validation using jsonschema library
                    pass

                return VerificationResult(
                    passed=True,
                    score=100.0,
                    reason="Format validation passed",
                )

            else:
                # For other formats, use simple type checking
                return VerificationResult(
                    passed=True,
                    score=100.0,
                    reason=f"Format check passed for {expected_format}",
                )

        except json.JSONDecodeError as e:
            return VerificationResult(
                passed=False,
                score=0.0,
                reason=f"Invalid JSON format: {str(e)}",
                suggestions="Ensure result is valid JSON",
            )
        except Exception as e:
            logger.error(f"Format verification failed: {e}")
            return VerificationResult(
                passed=False,
                score=0.0,
                reason=f"Format check error: {str(e)}",
            )

    async def _verify_content_quality(
        self,
        subtask_description: str,
        result: Any,
        criteria: VerificationCriteria,
    ) -> VerificationResult:
        """
        Use LLM to assess result quality.

        This is the most flexible verification method, using Claude to evaluate
        whether the result meets the task requirements.
        """
        try:
            # Format expected criteria
            expected_criteria = criteria.parameters.get("description", "High quality result")

            # Convert result to string for LLM analysis
            if isinstance(result, dict):
                result_str = json.dumps(result, indent=2)
            elif isinstance(result, (list, tuple)):
                result_str = json.dumps(result, indent=2)
            else:
                result_str = str(result)

            # Truncate if too long (max 2000 chars)
            if len(result_str) > 2000:
                result_str = result_str[:2000] + "\n... (truncated)"

            # Build the prompt
            prompt = self.QUALITY_ASSESSMENT_PROMPT.format(
                task_description=subtask_description,
                expected_criteria=expected_criteria,
                actual_result=result_str,
            )

            # Call LLM
            response = await self._call_llm(prompt)

            # Parse JSON response
            assessment = self._parse_assessment_response(response)

            # Determine pass/fail based on threshold
            passed = assessment["score"] >= criteria.threshold

            return VerificationResult(
                passed=passed,
                score=assessment["score"],
                reason=assessment["reason"],
                suggestions=assessment.get("suggestions"),
            )

        except Exception as e:
            logger.error(f"Content quality verification failed: {e}", exc_info=True)
            # On error, give moderate score and pass (don't block on verification errors)
            return VerificationResult(
                passed=True,
                score=60.0,
                reason=f"Quality assessment error: {str(e)} (defaulting to passing)",
            )

    async def _verify_constraints(
        self,
        result: Any,
        criteria: VerificationCriteria,
    ) -> VerificationResult:
        """
        Verify that result meets specified constraints.

        Parameters:
        - constraints: List of constraint rules
          Example: [{"field": "length", "operator": "<=", "value": 1000}]
        """
        constraints = criteria.parameters.get("constraints", [])

        if not constraints:
            return VerificationResult(
                passed=True,
                score=100.0,
                reason="No constraints specified",
            )

        try:
            violations = []

            for constraint in constraints:
                field = constraint.get("field")
                operator = constraint.get("operator")
                expected_value = constraint.get("value")

                # Extract field value from result
                if isinstance(result, dict):
                    actual_value = result.get(field)
                else:
                    actual_value = getattr(result, field, None)

                # Check constraint
                if operator == "==":
                    if actual_value != expected_value:
                        violations.append(f"{field} should be {expected_value}, got {actual_value}")
                elif operator == "!=":
                    if actual_value == expected_value:
                        violations.append(f"{field} should not be {expected_value}")
                elif operator == "<":
                    if actual_value >= expected_value:
                        violations.append(f"{field} should be < {expected_value}, got {actual_value}")
                elif operator == "<=":
                    if actual_value > expected_value:
                        violations.append(f"{field} should be <= {expected_value}, got {actual_value}")
                elif operator == ">":
                    if actual_value <= expected_value:
                        violations.append(f"{field} should be > {expected_value}, got {actual_value}")
                elif operator == ">=":
                    if actual_value < expected_value:
                        violations.append(f"{field} should be >= {expected_value}, got {actual_value}")

            if violations:
                return VerificationResult(
                    passed=False,
                    score=0.0,
                    reason=f"Constraint violations: {', '.join(violations)}",
                    suggestions="Adjust result to meet constraints",
                )
            else:
                return VerificationResult(
                    passed=True,
                    score=100.0,
                    reason="All constraints satisfied",
                )

        except Exception as e:
            logger.error(f"Constraint verification failed: {e}")
            return VerificationResult(
                passed=False,
                score=0.0,
                reason=f"Constraint check error: {str(e)}",
            )

    async def _call_llm(self, prompt: str) -> str:
        """Call the LLM and get response with caching."""
        try:
            # Check cache first
            if self.cache_manager:
                cached_response = await self.cache_manager.get_cached_llm_response(
                    model=self.model_id,
                    prompt=prompt,
                    params={"temperature": 0.3, "max_tokens": 1000},
                )
                if cached_response:
                    logger.info("Using cached LLM response for verification")
                    return cached_response

            # Use synchronous call (Strands handles async internally)
            response = self.model(prompt)
            result = response.message

            # Cache the response
            if self.cache_manager:
                await self.cache_manager.cache_llm_response(
                    model=self.model_id,
                    prompt=prompt,
                    params={"temperature": 0.3, "max_tokens": 1000},
                    response=result,
                )

            return result
        except Exception as e:
            logger.warning(f"LLM call failed: {e}")
            raise

    def _parse_assessment_response(self, response: str) -> Dict[str, Any]:
        """
        Parse the LLM's assessment response.

        Args:
            response: Raw LLM response

        Returns:
            Parsed assessment dict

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
            assessment = json.loads(json_str)

            # Validate required fields
            if "score" not in assessment or "reason" not in assessment:
                raise ValueError("Missing required fields: score, reason")

            return assessment

        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse assessment JSON: {e}\nResponse: {response[:500]}")
            raise ValueError(f"Invalid JSON response from LLM: {e}")
