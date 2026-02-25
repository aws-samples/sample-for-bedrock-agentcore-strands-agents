"""
Image Generation Tool for Zmead AI Agent.
Uses Stability AI SD3.5 model for generating images.
"""

import logging
import uuid
import base64
import json
from typing import Dict, Any, Optional
from strands import tool
import boto3

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class ImageGenerationTool:
    """
    Tool for generating images using Stability AI SD3.5 model.
    
    Supports prompt-based image generation with various style options.
    """
    
    def __init__(
        self,
        model_id: str = "stability.sd3-5-large-v1:0",
        region: str = "us-west-2",
        user_id: str = "",
        conversation_id: str = "",
    ):
        """
        Initialize the Image Generation tool.
        
        Args:
            model_id: Bedrock model ID for image generation
            region: AWS region for Bedrock (default us-west-2)
            user_id: User identifier for file storage
            conversation_id: Conversation identifier for file storage
        """
        self.model_id = model_id
        self.region = region
        self.user_id = user_id
        self.conversation_id = conversation_id
        self._bedrock_client = None
        self._s3_client = None
        logger.info(f"ImageGenerationTool initialized with model={model_id}, region={region}")
    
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
    
    @tool(name="generate_image")
    def generate(
        self,
        prompt: str,
        negative_prompt: Optional[str] = None,
        width: int = 1024,
        height: int = 1024,
        style: Optional[str] = None,
        seed: Optional[int] = None,
    ) -> str:
        """
        Generate an image based on a text description using AI.
        
        Use this tool when the user asks you to create, generate, or make an image.
        You can specify the image dimensions, style, and what to avoid in the image.
        
        Args:
            prompt: Description of the image to generate (be detailed and specific)
            negative_prompt: What to avoid in the image (optional)
            width: Image width in pixels (default 1024, options: 512, 768, 1024)
            height: Image height in pixels (default 1024, options: 512, 768, 1024)
            style: Style preset (e.g., "photographic", "digital-art", "anime", "cinematic")
            seed: Random seed for reproducibility (optional)
        
        Returns:
            A string describing the generated image with its URL.
        """
        try:
            # Validate dimensions
            valid_sizes = [512, 768, 1024]
            width = min(valid_sizes, key=lambda x: abs(x - width))
            height = min(valid_sizes, key=lambda x: abs(x - height))
            
            # Build the enhanced prompt with style
            enhanced_prompt = self._enhance_prompt(prompt, style)
            
            # Prepare the request body for Stability AI
            request_body = {
                "prompt": enhanced_prompt,
                "mode": "text-to-image",
                "output_format": "png",
            }
            
            if negative_prompt:
                request_body["negative_prompt"] = negative_prompt
            
            if seed is not None:
                request_body["seed"] = seed
            
            logger.info(f"Generating image with prompt: {enhanced_prompt[:100]}...")
            
            # Invoke the model
            response = self.bedrock_client.invoke_model(
                modelId=self.model_id,
                contentType="application/json",
                accept="application/json",
                body=json.dumps(request_body),
            )
            
            # Parse response
            response_body = json.loads(response["body"].read())
            
            # Extract image data
            if "images" in response_body and response_body["images"]:
                image_base64 = response_body["images"][0]
            elif "image" in response_body:
                image_base64 = response_body["image"]
            else:
                raise ValueError("No image data in response")
            
            # Decode the image
            image_bytes = base64.b64decode(image_base64)
            image_id = str(uuid.uuid4())[:8]
            filename = f"generated_image_{image_id}.png"
            
            # Upload to S3 synchronously
            s3_key = f"{self.user_id}/{self.conversation_id}/outputs/{filename}"
            bucket_name = settings.s3_bucket_name
            
            self.s3_client.put_object(
                Bucket=bucket_name,
                Key=s3_key,
                Body=image_bytes,
                ContentType="image/png",
            )
            
            # Generate URL
            image_url = f"https://{bucket_name}.s3.{self.region}.amazonaws.com/{s3_key}"
            
            logger.info(f"Generated image: {filename}")
            
            return (
                f"Image generated successfully!\n"
                f"URL: {image_url}\n"
                f"Image ID: {image_id}\n"
                f"Filename: {filename}\n"
                f"Dimensions: {width}x{height}\n"
                f"Prompt: {prompt}\n"
                f"Style: {style or 'default'}"
            )
            
        except Exception as e:
            logger.error(f"Image generation error: {e}", exc_info=True)
            return f"Error generating image: {str(e)}\nPrompt: {prompt}"
    
    def _enhance_prompt(self, prompt: str, style: Optional[str]) -> str:
        """Enhance the prompt with style modifiers."""
        style_modifiers = {
            "photographic": "professional photograph, high resolution, realistic, detailed",
            "digital-art": "digital art, vibrant colors, detailed illustration",
            "anime": "anime style, manga art, Japanese animation aesthetic",
            "cinematic": "cinematic lighting, movie scene, dramatic composition",
            "3d-render": "3D render, octane render, highly detailed, photorealistic",
            "watercolor": "watercolor painting, artistic, soft colors, traditional art",
            "oil-painting": "oil painting, classical art style, rich textures",
            "sketch": "pencil sketch, hand-drawn, artistic illustration",
            "minimalist": "minimalist design, clean, simple, modern",
            "fantasy": "fantasy art, magical, ethereal, imaginative",
        }
        
        if style and style.lower() in style_modifiers:
            modifier = style_modifiers[style.lower()]
            return f"{prompt}, {modifier}"
        elif style:
            return f"{prompt}, {style} style"
        
        return prompt
