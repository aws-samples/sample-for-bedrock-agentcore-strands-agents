"""
Code Generation Tool for Zmead AI Agent.
Uses Claude Sonnet model for generating code with automatic continuation
when output exceeds max_tokens.
"""

import logging
import re
from typing import Optional, Literal

import boto3
from strands import tool

logger = logging.getLogger(__name__)

MAX_CONTINUATION_ROUNDS = 5
MAX_TOKENS_PER_ROUND = 16384


class CodeGenerationTool:
    """
    Tool for generating code using Claude Sonnet model.
    Supports automatic continuation when code is too long for a single response.
    """

    def __init__(
        self,
        model_id: str = "global.anthropic.claude-sonnet-4-5-20250929-v1:0",
        region: str = "us-west-2",
    ):
        self.model_id = model_id
        self.region = region
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = boto3.client("bedrock-runtime", region_name=self.region)
        return self._client

    @tool(name="generate_code")
    def generate(
        self,
        prompt: str,
        language: Literal["html", "css", "javascript", "python"],
        context: Optional[str] = None,
        style: Optional[str] = None,
    ) -> str:
        """
        Generate code based on a natural language description.
        Automatically continues generation if the output is truncated.

        Args:
            prompt: Description of what code to generate
            language: Target programming language
            context: Optional existing code to build upon
            style: Optional style preferences

        Returns:
            Generated code with explanation.
        """
        try:
            system_prompt = self._build_system_prompt(language, style)
            user_prompt = self._build_user_prompt(prompt, context, language)

            # Use Bedrock converse API directly for continuation support
            messages = [{"role": "user", "content": [{"text": user_prompt}]}]
            full_text = ""

            for round_num in range(MAX_CONTINUATION_ROUNDS):
                response = self.client.converse(
                    modelId=self.model_id,
                    system=[{"text": system_prompt}],
                    messages=messages,
                    inferenceConfig={
                        "maxTokens": MAX_TOKENS_PER_ROUND,
                        "temperature": 0.2,
                    },
                )

                # Extract assistant text
                assistant_content = response["output"]["message"]["content"]
                chunk_text = ""
                for block in assistant_content:
                    if "text" in block:
                        chunk_text += block["text"]

                full_text += chunk_text
                stop_reason = response.get("stopReason", "end_turn")

                if stop_reason != "max_tokens":
                    # Generation complete
                    break

                # Truncated — ask model to continue
                logger.info(
                    f"Code generation truncated at round {round_num + 1}, "
                    f"accumulated {len(full_text)} chars, continuing..."
                )
                messages = [
                    {"role": "user", "content": [{"text": user_prompt}]},
                    {"role": "assistant", "content": [{"text": full_text}]},
                    {
                        "role": "user",
                        "content": [
                            {
                                "text": (
                                    "Your response was truncated. Continue EXACTLY "
                                    "where you left off. Do NOT repeat any code "
                                    "already written. Do NOT add any preamble."
                                )
                            }
                        ],
                    },
                ]
            else:
                logger.warning(
                    f"Code generation reached max continuation rounds "
                    f"({MAX_CONTINUATION_ROUNDS}), returning partial result"
                )

            code, explanation = self._parse_response(full_text, language)

            return (
                f"Generated {language.upper()} code:\n\n"
                f"```{language}\n{code}\n```\n\n"
                f"Explanation: {explanation}"
            )

        except Exception as e:
            logger.error(f"Code generation error: {e}", exc_info=True)
            return f"Error generating {language} code: {str(e)}"

    def _build_system_prompt(self, language: str, style: Optional[str]) -> str:
        language_specifics = {
            "html": "Generate clean, semantic HTML5 code. Use proper structure with doctype, head, and body. Include appropriate meta tags for responsiveness.",
            "css": "Generate modern CSS with flexbox/grid layouts. Use CSS custom properties for theming. Ensure responsive design with media queries.",
            "javascript": "Generate clean, modern JavaScript (ES6+). Use const/let, arrow functions, and async/await where appropriate. Include error handling.",
            "python": "Generate clean, PEP 8 compliant Python code. Use type hints where appropriate. Include docstrings for functions and classes.",
        }

        style_guidance = f"\nStyle preference: {style}" if style else ""

        return f"""You are an expert code generator. Your task is to generate high-quality {language.upper()} code based on user requirements.

{language_specifics.get(language, "")}
{style_guidance}

Guidelines:
1. Generate complete, working code
2. Include helpful comments
3. Follow best practices and conventions
4. Make the code readable and maintainable
5. Handle edge cases appropriately

Format your response as:
```{language}
[Your generated code here]
```

Followed by a brief explanation of what the code does."""

    def _build_user_prompt(
        self, prompt: str, context: Optional[str], language: str
    ) -> str:
        user_prompt = f"Generate {language.upper()} code for the following:\n\n{prompt}"
        if context:
            user_prompt += f"\n\nExisting code/context to build upon:\n```{language}\n{context}\n```"
        return user_prompt

    def _parse_response(self, response: str, language: str) -> tuple[str, str]:
        code = ""
        explanation = ""

        code_pattern = rf"```{language}\s*([\s\S]*?)```"
        code_match = re.search(code_pattern, response, re.IGNORECASE)

        if code_match:
            code = code_match.group(1).strip()
            explanation = response[code_match.end():].strip()
        else:
            generic_match = re.search(r"```\s*([\s\S]*?)```", response)
            if generic_match:
                code = generic_match.group(1).strip()
                explanation = response[generic_match.end():].strip()
            else:
                code = response.strip()
                explanation = "Code generated based on your requirements."

        if explanation:
            explanation = re.sub(r"```[\s\S]*?```", "", explanation).strip()
            if len(explanation) > 500:
                explanation = explanation[:500] + "..."

        return code, explanation
