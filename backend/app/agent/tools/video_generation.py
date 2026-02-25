"""
Video Generation Tool for Zmead AI Agent.
Uses Luma Ray v2 model for generating videos via Bedrock async API.
"""

import logging
import uuid
import base64
import json
import time
from typing import Dict, Any, Optional
from strands import tool
import boto3

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class VideoGenerationTool:
    """
    Tool for generating videos using Luma Ray v2 model.
    
    Uses Bedrock's async invocation API for video generation
    since video models don't support synchronous invoke_model.
    """
    
    def __init__(
        self,
        model_id: str = "luma.ray-v2:0",
        region: str = "us-west-2",
        user_id: str = "",
        conversation_id: str = "",
    ):
        """
        Initialize the Video Generation tool.
        
        Args:
            model_id: Bedrock model ID for video generation
            region: AWS region for Bedrock
            user_id: User identifier for file storage
            conversation_id: Conversation identifier for file storage
        """
        self.model_id = model_id
        self.region = region
        self.user_id = user_id
        self.conversation_id = conversation_id
        self._bedrock_client = None
        self._s3_client = None
    
    @property
    def bedrock_client(self):
        """Lazy initialization of Bedrock runtime client."""
        if self._bedrock_client is None:
            self._bedrock_client = boto3.client(
                "bedrock-runtime",
                region_name=self.region,
            )
        return self._bedrock_client
    
    @property
    def s3_client(self):
        """Lazy initialization of S3 client."""
        if self._s3_client is None:
            self._s3_client = boto3.client("s3", region_name=self.region)
        return self._s3_client
    
    @tool(name="generate_video")
    def generate(
        self,
        prompt: str,
        duration_seconds: int = 5,
        aspect_ratio: str = "16:9",
        seed: Optional[int] = None,
    ) -> str:
        """
        Generate a video based on a text description using AI.
        
        Use this tool when the user asks you to create, generate, or make a video.
        Videos are typically 5 or 9 seconds long.
        
        Args:
            prompt: Description of the video to generate (be detailed and specific)
            duration_seconds: Video duration in seconds (default 5, options: 5 or 9)
            aspect_ratio: Video aspect ratio (currently not supported by Luma Ray v2)
            seed: Random seed for reproducibility (optional)
        
        Returns:
            A string describing the generated video with its URL.
        """
        try:
            # Validate duration - Luma Ray v2 only supports "5s" or "9s"
            if duration_seconds >= 7:
                duration_str = "9s"
            else:
                duration_str = "5s"
            
            # Enhance the prompt for better video generation
            enhanced_prompt = self._enhance_prompt(prompt)
            
            # Prepare the request body for Luma Ray v2
            # Note: Luma Ray v2 has a minimal API - only prompt and duration are supported
            request_body = {
                "prompt": enhanced_prompt,
                "duration": duration_str,
            }
            
            logger.info(f"Starting async video generation with prompt: {enhanced_prompt[:100]}...")
            logger.info(f"Request body: {json.dumps(request_body)}")
            
            # Check if we have S3 bucket configured
            video_bucket = settings.s3_bucket_name
            if not video_bucket:
                logger.error("No S3 bucket configured for video generation")
                return (
                    "Error: S3 bucket not configured. "
                    "Please set S3_BUCKET_NAME in your .env file.\n"
                    f"Prompt: {prompt}"
                )
            
            # Use async invocation for video generation
            # Video models require start_async_invoke instead of invoke_model
            output_prefix = f"{self.user_id}/{self.conversation_id}/video-outputs/"
            
            response = self.bedrock_client.start_async_invoke(
                modelId=self.model_id,
                modelInput=request_body,
                outputDataConfig={
                    "s3OutputDataConfig": {
                        "s3Uri": f"s3://{video_bucket}/{output_prefix}"
                    }
                }
            )
            
            invocation_arn = response.get("invocationArn")
            if not invocation_arn:
                raise ValueError("No invocation ARN returned from async invoke")
            
            logger.info(f"Video generation started, invocation ARN: {invocation_arn}")
            
            # Poll for completion - returns the output directory URI
            output_dir_uri = self._poll_for_completion(invocation_arn)
            
            # Extract S3 key from URI
            # Format: s3://bucket/prefix/invocation-id
            s3_parts = output_dir_uri.replace("s3://", "").split("/", 1)
            bucket_name = s3_parts[0]
            output_dir_key = s3_parts[1] if len(s3_parts) > 1 else ""
            
            # Bedrock async invoke outputs to a directory with output.mp4 inside
            # The actual video file is at: {output_dir_key}/output.mp4
            video_s3_key = f"{output_dir_key}/output.mp4"
            
            # Verify the video file exists
            try:
                self.s3_client.head_object(Bucket=bucket_name, Key=video_s3_key)
            except Exception as e:
                logger.warning(f"output.mp4 not found, listing directory contents...")
                # List the directory to find the actual video file
                response = self.s3_client.list_objects_v2(
                    Bucket=bucket_name,
                    Prefix=output_dir_key + "/"
                )
                video_files = [
                    obj['Key'] for obj in response.get('Contents', [])
                    if obj['Key'].endswith(('.mp4', '.webm', '.mov'))
                ]
                if video_files:
                    video_s3_key = video_files[0]
                    logger.info(f"Found video file: {video_s3_key}")
                else:
                    raise ValueError(f"No video file found in {output_dir_key}")
            
            video_id = str(uuid.uuid4())[:8]
            
            # Generate URL with correct region
            video_url = f"https://{bucket_name}.s3.{self.region}.amazonaws.com/{video_s3_key}"
            
            logger.info(f"Generated video: {video_s3_key}")
            
            return (
                f"Video generated successfully!\n"
                f"URL: {video_url}\n"
                f"Video ID: {video_id}\n"
                f"Filename: {video_s3_key.split('/')[-1] if video_s3_key else f'video_{video_id}.mp4'}\n"
                f"Duration: {duration_str}\n"
                f"Prompt: {prompt}"
            )
            
        except self.bedrock_client.exceptions.ValidationException as e:
            error_msg = str(e)
            if "Invalid S3 credentials" in error_msg or "S3" in error_msg:
                logger.error(f"S3 cross-region access error: {e}")
                return (
                    "Error: Video generation requires an S3 bucket in the us-west-2 region. "
                    "The current S3 bucket is in a different region. "
                    "Please configure a VIDEO_OUTPUT_BUCKET environment variable "
                    f"pointing to an S3 bucket in us-west-2.\nPrompt: {prompt}"
                )
            raise
            
        except Exception as e:
            logger.error(f"Video generation error: {e}", exc_info=True)
            return f"Error generating video: {str(e)}\nPrompt: {prompt}"
    
    def _enhance_prompt(self, prompt: str) -> str:
        """Enhance the prompt for better video generation."""
        # Add quality modifiers
        quality_modifiers = [
            "high quality",
            "smooth motion",
            "cinematic",
        ]
        
        # Check if prompt already has quality terms
        prompt_lower = prompt.lower()
        modifiers_to_add = [
            m for m in quality_modifiers
            if m not in prompt_lower
        ]
        
        if modifiers_to_add:
            return f"{prompt}, {', '.join(modifiers_to_add)}"
        
        return prompt
    
    def _poll_for_completion(
        self,
        invocation_arn: str,
        max_wait_seconds: int = 600,
        poll_interval: int = 10,
    ) -> str:
        """
        Poll for async video generation completion.
        
        Args:
            invocation_arn: The async invocation ARN
            max_wait_seconds: Maximum time to wait (default 10 minutes)
            poll_interval: Seconds between polls
            
        Returns:
            S3 URI of the generated video
        """
        start_time = time.time()
        
        while time.time() - start_time < max_wait_seconds:
            try:
                # Check generation status
                response = self.bedrock_client.get_async_invoke(
                    invocationArn=invocation_arn
                )
                
                status = response.get("status", "")
                
                if status == "Completed":
                    # Get the output location
                    output_config = response.get("outputDataConfig", {})
                    s3_config = output_config.get("s3OutputDataConfig", {})
                    s3_uri = s3_config.get("s3Uri", "")
                    
                    if s3_uri:
                        return s3_uri
                    raise ValueError("No S3 URI in completed response")
                
                elif status == "Failed":
                    failure_message = response.get("failureMessage", "Unknown error")
                    raise ValueError(f"Video generation failed: {failure_message}")
                
                elif status == "InProgress":
                    logger.info(f"Video generation in progress, waiting {poll_interval}s...")
                    time.sleep(poll_interval)  # nosemgrep: arbitrary-sleep — polling for async video generation status
                
                else:
                    logger.warning(f"Unknown status: {status}, waiting...")
                    time.sleep(poll_interval)  # nosemgrep: arbitrary-sleep — polling for async video generation status
                
            except Exception as e:
                if "failed" in str(e).lower():
                    raise
                logger.warning(f"Poll error: {e}, retrying...")
                time.sleep(poll_interval)  # nosemgrep: arbitrary-sleep — retry backoff for transient errors
        
        raise TimeoutError(
            f"Video generation timed out after {max_wait_seconds} seconds"
        )
